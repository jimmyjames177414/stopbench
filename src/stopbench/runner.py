"""The experiment loop.

Shape of a run: one **control arm** plus one arm per (intervention x side). Every arm
sees the same items, so every comparison is paired. The control is not optional -
:func:`run` adds it whether or not you asked for it, because an effect size without a
control arm is not an effect size.

Output follows the CXS on-disk layout:

    results/<experiment_id>/
      manifest.json      RunManifest
      interventions.json [Intervention]
      trials.jsonl       one Trial per line, append-only, raw
      outcomes.jsonl     one Outcome per line
      report.json        aggregated + statistics
      report.md          human-readable

``trials.jsonl`` is appended to as the run proceeds and never rewritten, so an
interrupted run keeps its raw data and can be resumed with ``--resume``.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stopbench import __version__, scorers
from stopbench.datasets import Dataset, DatasetItem
from stopbench.interventions import NOOP_ID, Intervention, get, word_list_digest
from stopbench.prompt import arm_id, build
from stopbench.providers import (
    CompletionRequest,
    CompletionResponse,
    Provider,
    ProviderError,
)
from stopbench.report import build_report, read_outcomes, read_trials, render_markdown
from stopbench.textops import Mode, estimate_tokens
from stopbench.types import (
    Determinism,
    ModelDescriptor,
    Outcome,
    RunManifest,
    Side,
    Trial,
    environment_fingerprint,
    new_ulid,
    utc_now,
)

ProgressHook = Callable[[str, int, int], None]


class MaxCallsExceeded(RuntimeError):
    """The ``--max-calls`` budget was reached; the run stopped rather than spending more."""


@dataclass(frozen=True)
class Arm:
    """One experimental condition."""

    id: str
    intervention: Intervention
    side: Side | None


@dataclass
class RunConfig:
    """Everything that decides what a run does."""

    dataset: Dataset
    interventions: list[Intervention]
    sides: list[Side]
    repeats: int = 5
    mode: Mode = "delete"
    seed: int = 7
    resamples: int = 10_000
    max_calls: int | None = None
    limit: int | None = None
    notes: str = ""

    def items(self) -> list[DatasetItem]:
        items = list(self.dataset.items)
        return items[: self.limit] if self.limit else items

    def arms(self) -> list[Arm]:
        arms = [Arm(id=NOOP_ID, intervention=get(NOOP_ID), side=None)]
        for intervention in self.interventions:
            if intervention.id == NOOP_ID:
                continue
            for side in self.sides:
                arms.append(
                    Arm(id=arm_id(intervention.id, side), intervention=intervention, side=side)
                )
        return arms

    def planned_calls(self) -> int:
        return len(self.arms()) * len(self.items()) * self.repeats


@dataclass
class DryRunEstimate:
    """What a run would cost, computed without contacting anything."""

    arms: list[str]
    n_items: int
    repeats: int
    model_calls: int
    estimated_prompt_tokens: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "arms": self.arms,
            "n_items": self.n_items,
            "repeats": self.repeats,
            "model_calls": self.model_calls,
            "estimated_prompt_tokens": self.estimated_prompt_tokens,
        }


@dataclass
class RunResult:
    """A finished run, in memory and on disk."""

    experiment_id: str
    directory: Path
    manifest: RunManifest
    trials: list[Trial] = field(default_factory=list)
    outcomes: list[Outcome] = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)


def dry_run(config: RunConfig) -> DryRunEstimate:
    """Count the calls and estimate the prompt tokens, spending nothing."""
    total_tokens = 0
    for arm in config.arms():
        for item in config.items():
            prompt = build(item, arm.intervention, arm.side or "context", mode=config.mode)
            total_tokens += sum(estimate_tokens(m["content"]) for m in prompt.messages)
    return DryRunEstimate(
        arms=[arm.id for arm in config.arms()],
        n_items=len(config.items()),
        repeats=config.repeats,
        model_calls=config.planned_calls(),
        estimated_prompt_tokens=total_tokens * config.repeats,
    )


def run(
    config: RunConfig,
    provider: Provider,
    *,
    model: str,
    params: dict[str, Any],
    out_dir: str | Path,
    cache_hits: Callable[[], tuple[int, int]] | None = None,
    progress: ProgressHook | None = None,
    resume: bool = False,
    experiment_id: str | None = None,
) -> RunResult:
    """Execute every arm over every item, score as we go, and write CXS output."""
    experiment_id = experiment_id or new_ulid()
    directory = Path(out_dir) / experiment_id
    directory.mkdir(parents=True, exist_ok=True)

    descriptor = ModelDescriptor(
        provider=provider.name,
        model=model,
        params=dict(params),
        base_url=provider.base_url,
        observed_at=utc_now(),
    )

    trials_path = directory / "trials.jsonl"
    outcomes_path = directory / "outcomes.jsonl"

    # On resume, the raw records already on disk are part of this experiment: they are
    # read back so the report covers the whole run and not only the trials this process
    # happened to execute.
    trials: list[Trial] = read_trials(trials_path) if resume else []
    outcomes: list[Outcome] = read_outcomes(outcomes_path) if resume else []
    for other in {(t.model.provider, t.model.model) for t in trials} - {(provider.name, model)}:
        raise ValueError(
            f"cannot resume {experiment_id}: its trials came from {other[1]!r} via {other[0]!r}, "
            f"not {model!r} via {provider.name!r}. One run is one model; start a new one."
        )
    already = {(t.intervention_id, t.item_id, t.repeat_index) for t in trials}

    arms = config.arms()
    items = config.items()
    saved = {(t.intervention_id, t.item_id): t.prompt_sha256 for t in trials}
    for arm in arms if saved else []:
        for item in items:
            prompt = build(item, arm.intervention, arm.side or "context", mode=config.mode)
            if saved.get((arm.id, item.id), prompt.sha256) != prompt.sha256:
                raise ValueError(
                    f"cannot resume {experiment_id}: {arm.id} now makes another prompt of "
                    f"{item.id} than the one that was asked. It was begun with another version of "
                    "stopbench, another dataset or another --mode; start a new one."
                )
    scorer_ids: set[str] = set()
    token_deltas: dict[str, list[int]] = defaultdict(list)
    calls_made = 0
    total = len(arms) * len(items) * config.repeats
    done = 0

    with (
        trials_path.open("a", encoding="utf-8") as trials_file,
        outcomes_path.open("a", encoding="utf-8") as outcomes_file,
    ):
        for arm in arms:
            for item in items:
                prompt = build(item, arm.intervention, arm.side or "context", mode=config.mode)
                token_deltas[arm.id].append(prompt.token_delta)
                scorer = scorers.get(item.scorer)
                scorer_ids.add(scorer.id)
                for repeat in range(config.repeats):
                    done += 1
                    if (arm.id, item.id, repeat) in already:
                        continue
                    if config.max_calls is not None and calls_made >= config.max_calls:
                        raise MaxCallsExceeded(
                            f"stopped after {calls_made} model calls (--max-calls {config.max_calls}); "
                            f"raw trials so far are in {trials_path}"
                        )
                    request = CompletionRequest(
                        messages=prompt.messages,
                        model=model,
                        params=dict(params),
                        repeat_index=repeat,
                    )
                    error: str | None = None
                    response: CompletionResponse | None = None
                    try:
                        response = provider.complete(request)
                    except ProviderError as exc:
                        error = str(exc)
                    calls_made += 1

                    trial = Trial(
                        trial_id=new_ulid(),
                        experiment_id=experiment_id,
                        intervention_id=arm.id,
                        item_id=item.id,
                        repeat_index=repeat,
                        model=descriptor,
                        prompt_sha256=prompt.sha256,
                        response_text="" if response is None else response.text,
                        cached=False if response is None else response.cached,
                        latency_ms=0 if response is None else response.latency_ms,
                        usage={} if response is None else dict(response.usage),
                        side=arm.side,
                        token_delta=prompt.token_delta,
                        error=error,
                    )
                    trials.append(trial)
                    trials_file.write(json.dumps(trial.to_dict(), ensure_ascii=False) + "\n")

                    if error is None:
                        marked = scorer.score(trial.response_text, item)
                        outcome = Outcome(
                            trial_id=trial.trial_id,
                            scorer=scorer.id,
                            score=marked.score,
                            verdict="true" if marked.passed else "false",
                            passed=marked.passed,
                            detail=marked.detail,
                        )
                    else:
                        # The scorer never ran. CXS 0.1.1: emit verdict="error" and OMIT
                        # `passed`, so this cannot be counted as a failure by anything.
                        outcome = Outcome(
                            trial_id=trial.trial_id,
                            scorer=scorer.id,
                            score=0.0,
                            verdict="error",
                            passed=None,
                            detail={"reason": "provider error", "error": error},
                        )
                    outcomes.append(outcome)
                    outcomes_file.write(json.dumps(outcome.to_dict(), ensure_ascii=False) + "\n")

                    if progress is not None and done % 50 == 0:
                        progress(arm.id, done, total)

    hits, misses = cache_hits() if cache_hits else (0, calls_made)
    manifest = RunManifest(
        experiment_id=experiment_id,
        tool={"name": "stopbench", "version": __version__},
        models=[descriptor.to_dict()],
        interventions=[arm.intervention.to_spec() for arm in arms],
        dataset=config.dataset.descriptor(),
        scorer=", ".join(sorted(scorer_ids)),
        repeats=config.repeats,
        seed=config.seed,
        determinism=_determinism(trials, params),
        cache={"hits": hits, "misses": misses},
        totals=_totals(trials),
        environment=environment_fingerprint(),
        sides=[str(side) for side in config.sides],
        mode=config.mode,
        word_lists=_word_list_digests(arms),
        notes=config.notes,
    )

    report = build_report(
        manifest, trials, outcomes, token_deltas, resamples=config.resamples, seed=config.seed
    )
    (directory / "manifest.json").write_text(
        json.dumps(manifest.to_dict(), indent=2) + "\n", encoding="utf-8"
    )
    (directory / "interventions.json").write_text(
        json.dumps([arm.intervention.to_spec() for arm in arms], indent=2) + "\n", encoding="utf-8"
    )
    (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (directory / "report.md").write_text(render_markdown(report), encoding="utf-8")

    return RunResult(
        experiment_id=experiment_id,
        directory=directory,
        manifest=manifest,
        trials=trials,
        outcomes=outcomes,
        report=report,
    )


def _determinism(trials: list[Trial], params: dict[str, Any]) -> Determinism:
    """``deterministic`` only when temperature is 0 **and** repeats actually agreed.

    The CXS spec forbids claiming determinism without having observed it, so this looks
    at the responses rather than at the request.
    """
    if any(trial.error for trial in trials):
        # Errored trials all carry an empty response, which would otherwise look like
        # perfect agreement across repeats. Never claim determinism off the back of that.
        return "stochastic"
    if float(params.get("temperature", 1.0)) != 0.0:
        return "stochastic"
    grouped: dict[tuple[str, str], set[str]] = defaultdict(set)
    for trial in trials:
        grouped[(trial.intervention_id, trial.item_id)].add(trial.response_text)
    if any(len(responses) > 1 for responses in grouped.values()):
        return "stochastic"
    return "deterministic"


def _totals(trials: list[Trial]) -> dict[str, int]:
    return {
        "model_calls": len(trials),
        "errors": sum(1 for trial in trials if trial.error),
        "prompt_tokens": sum(int(trial.usage.get("prompt_tokens", 0)) for trial in trials),
        "completion_tokens": sum(int(trial.usage.get("completion_tokens", 0)) for trial in trials),
    }


def _word_list_digests(arms: list[Arm]) -> dict[str, str]:
    """Digest of every word list used, so a result names the vocabulary it ran with."""
    digests: dict[str, str] = {}
    for arm in arms:
        name = arm.intervention.id
        if name == NOOP_ID or name in digests:
            continue
        try:
            digests[name] = word_list_digest(name)
        except (FileNotFoundError, OSError):  # pragma: no cover - defensive
            continue
    return digests
