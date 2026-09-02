"""Aggregation and rendering.

Kept separate from the runner so a results directory can be re-analysed without
re-calling any model: ``stopbench report results/<run>/`` reads ``trials.jsonl`` and
``outcomes.jsonl`` back off disk and rebuilds everything.

Every table this module renders carries its N, its repeats and its interval. There is no
code path that prints an effect without them.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from stopbench import stats
from stopbench.interventions import NOOP_ID
from stopbench.types import ModelDescriptor, Outcome, RunManifest, Trial


def build_report(
    manifest: RunManifest,
    trials: list[Trial],
    outcomes: list[Outcome],
    token_deltas: dict[str, list[int]],
    *,
    resamples: int = 10_000,
    seed: int = 7,
) -> dict[str, Any]:
    """Aggregate raw trials into per-arm effects against the control."""
    score_by_trial = {outcome.trial_id: outcome.score for outcome in outcomes}

    # arm -> item -> [score per repeat]
    grouped: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for trial in trials:
        if trial.trial_id not in score_by_trial:
            continue
        grouped[trial.intervention_id][trial.item_id].append(score_by_trial[trial.trial_id])

    arm_item_means: dict[str, dict[str, float]] = {
        arm: {item: stats.mean(scores) for item, scores in items.items()}
        for arm, items in grouped.items()
    }

    control = arm_item_means.get(NOOP_ID)
    if control is None:
        raise ValueError(
            "no control arm in this run: an effect size without a control arm is not "
            "reportable, and StopBench will not print one"
        )

    # Replication targets travel in the manifest's intervention specs, so a report
    # rebuilt from raw trials months later still knows what each arm was trying to detect.
    targets = {
        str(spec["id"]): (spec.get("replication_target"), spec.get("replication_target_source"))
        for spec in manifest.interventions
        if spec.get("replication_target") is not None
    }

    effects: list[stats.Effect] = []
    for arm, item_means in sorted(arm_item_means.items()):
        if arm == NOOP_ID:
            continue
        intervention_id, _, side = arm.partition("@")
        target, target_source = targets.get(intervention_id, (None, None))
        effects.append(
            stats.estimate(
                arm=arm,
                intervention_id=intervention_id,
                side=side or None,
                control=control,
                treatment=item_means,
                repeats=manifest.repeats,
                token_deltas=token_deltas.get(arm, []),
                resamples=resamples,
                seed=seed,
                replication_target=target,
                replication_target_source=target_source,
            )
        )
    effects = stats.apply_holm(effects)

    return {
        "cxs_version": manifest.cxs_version,
        "experiment_id": manifest.experiment_id,
        "tool": dict(manifest.tool),
        "created_at": manifest.created_at,
        "model": manifest.models[0] if manifest.models else {},
        "dataset": dict(manifest.dataset),
        "scorer": manifest.scorer,
        "repeats": manifest.repeats,
        "n_items": len(control),
        "sides": list(manifest.sides),
        "mode": manifest.mode,
        "seed": manifest.seed,
        "determinism": manifest.determinism,
        "word_lists": dict(manifest.word_lists),
        "control": {
            "arm": NOOP_ID,
            "mean": stats.mean(list(control.values())),
            "n_items": len(control),
        },
        "arm_means": {
            arm: stats.mean(list(item_means.values()))
            for arm, item_means in sorted(arm_item_means.items())
        },
        "effects": [effect.to_dict() for effect in effects],
        "totals": dict(manifest.totals),
        "cache": dict(manifest.cache),
        "notes": manifest.notes,
    }


def read_trials(path: str | Path) -> list[Trial]:
    """Read ``trials.jsonl``. Returns an empty list when the file does not exist yet."""
    target = Path(path)
    if not target.is_file():
        return []
    return [
        _trial_from_dict(json.loads(line))
        for line in target.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def read_outcomes(path: str | Path) -> list[Outcome]:
    """Read ``outcomes.jsonl``. Returns an empty list when the file does not exist yet."""
    target = Path(path)
    if not target.is_file():
        return []
    return [
        _outcome_from_dict(json.loads(line))
        for line in target.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_run(directory: str | Path) -> tuple[RunManifest, list[Trial], list[Outcome]]:
    """Read a results directory back into memory.

    Returns the manifest as-loaded plus the raw records; used by ``stopbench report`` and
    by ``stopbench submit`` so that neither has to trust a pre-computed ``report.json``.
    """
    path = Path(directory)
    manifest_data = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    return (
        _manifest_from_dict(manifest_data),
        read_trials(path / "trials.jsonl"),
        read_outcomes(path / "outcomes.jsonl"),
    )


def _manifest_from_dict(data: dict[str, Any]) -> RunManifest:
    return RunManifest(
        experiment_id=str(data.get("experiment_id", "")),
        tool=dict(data.get("tool", {})),
        models=list(data.get("models", [])),
        interventions=list(data.get("interventions", [])),
        dataset=dict(data.get("dataset", {})),
        scorer=str(data.get("scorer", "")),
        repeats=int(data.get("repeats", 1)),
        seed=data.get("seed"),
        determinism=data.get("determinism", "stochastic"),
        cache=dict(data.get("cache", {})),
        totals=dict(data.get("totals", {})),
        environment=dict(data.get("environment", {})),
        sides=list(data.get("sides", [])),
        mode=str(data.get("mode", "delete")),
        word_lists=dict(data.get("word_lists", {})),
        notes=str(data.get("notes", "")),
        cxs_version=str(data.get("cxs_version", "0.1")),
        created_at=str(data.get("created_at", "")),
    )


def _trial_from_dict(record: dict[str, Any]) -> Trial:
    model = record.get("model", {})
    return Trial(
        trial_id=str(record["trial_id"]),
        experiment_id=str(record.get("experiment_id", "")),
        intervention_id=str(record["intervention_id"]),
        item_id=str(record["item_id"]),
        repeat_index=int(record.get("repeat_index", 0)),
        model=ModelDescriptor(
            provider=str(model.get("provider", "")),
            model=str(model.get("model", "")),
            params=dict(model.get("params", {})),
            base_url=model.get("base_url"),
            observed_at=str(model.get("observed_at", "")),
        ),
        prompt_sha256=str(record.get("prompt_sha256", "")),
        response_text=str(record.get("response_text", "")),
        cached=bool(record.get("cached", False)),
        latency_ms=int(record.get("latency_ms", 0)),
        usage=dict(record.get("usage", {})),
        side=record.get("side"),
        token_delta=record.get("token_delta"),
        error=record.get("error"),
        observed_at=str(record.get("observed_at", "")),
    )


def _outcome_from_dict(record: dict[str, Any]) -> Outcome:
    return Outcome(
        trial_id=str(record["trial_id"]),
        scorer=str(record.get("scorer", "")),
        score=float(record.get("score", 0.0)),
        passed=bool(record.get("passed", False)),
        detail=dict(record.get("detail", {})),
    )


def token_deltas_from_trials(trials: list[Trial]) -> dict[str, list[int]]:
    """Rebuild per-arm token deltas from raw trials (one entry per item, not per repeat)."""
    seen: dict[str, set[str]] = defaultdict(set)
    deltas: dict[str, list[int]] = defaultdict(list)
    for trial in trials:
        if trial.item_id in seen[trial.intervention_id]:
            continue
        seen[trial.intervention_id].add(trial.item_id)
        deltas[trial.intervention_id].append(int(trial.token_delta or 0))
    return deltas


def _pp(value: float) -> str:
    """Percentage points, always signed, always two decimals. Never rounded away."""
    return f"{value * 100:+.2f}"


def _verdict_label(verdict: str) -> str:
    """Shout the one that matters. An unresolvable arm should not read like a null."""
    return "**UNDERPOWERED**" if verdict == "underpowered" else f"`{verdict}`"


def _source_text(effect: dict[str, Any]) -> str:
    source = str(effect.get("replication_target_source") or "source not recorded")
    return source.rstrip().rstrip(".")


def _replication_notes(report: dict[str, Any]) -> list[str]:
    """Per-arm prose for any arm carrying a declared replication target.

    This is where the benchmark states, in words, whether it actually validated itself
    against a known external effect - and if not, how many items it would take.
    """
    lines: list[str] = []
    for effect in report.get("effects", []):
        target = effect.get("replication_target")
        if target is None:
            continue
        arm = str(effect.get("arm", "?"))
        mde_pp = float(effect["mde"]) * 100
        target_pp = float(target) * 100
        lines.append("")
        if effect.get("power_verdict") == "underpowered":
            needed = effect.get("n_for_target")
            needed_text = (
                f"Detecting {target_pp:.2f} pp at the variability observed in this run "
                f"would need about **{int(needed):,} items** (this run used "
                f"{effect['n_items']})."
                if needed
                else "This run showed no item-level variance, so a required N cannot be "
                "estimated from it."
            )
            lines.append(
                f"> **`{arm}` is UNDERPOWERED, not null.** It carries a replication target "
                f"of {target_pp:.2f} pp ({_source_text(effect)}), "
                f"and this run's MDE is {mde_pp:.2f} pp. The target is below what this run "
                f"can resolve, so a flat result here is **not** agreement with the published "
                f"effect and the pipeline is **unvalidated** against it. {needed_text}"
            )
        else:
            lines.append(
                f"> `{arm}` carries a replication target of {target_pp:.2f} pp "
                f"({_source_text(effect)}). This "
                f"run's MDE is {mde_pp:.2f} pp, so the target is resolvable and the verdict "
                f"above is interpretable as a replication result."
            )
    return lines


def render_markdown(report: dict[str, Any]) -> str:
    """Human-readable report. Every number carries N, repeats and an interval."""
    model = report.get("model", {})
    dataset = report.get("dataset", {})
    lines: list[str] = []
    lines.append(f"# StopBench run `{report['experiment_id']}`")
    lines.append("")
    lines.append(f"- **Model**: `{model.get('model', '?')}` via `{model.get('provider', '?')}`")
    if model.get("base_url"):
        lines.append(f"- **Endpoint**: `{model['base_url']}`")
    lines.append(f"- **Params**: `{json.dumps(model.get('params', {}), sort_keys=True)}`")
    lines.append(
        f"- **Dataset**: `{dataset.get('name', '?')}` (`sha256:{str(dataset.get('sha256', ''))[:12]}...`)"
    )
    lines.append(f"- **N items**: {report['n_items']}  **Repeats**: {report['repeats']}")
    lines.append(
        f"- **Sides**: {', '.join(report.get('sides', []))}  **Mode**: {report.get('mode')}"
    )
    lines.append(f"- **Scorer**: {report.get('scorer')}")
    lines.append(f"- **Determinism**: {report.get('determinism')}")
    errors = int(report.get("totals", {}).get("errors", 0))
    if errors:
        calls = int(report.get("totals", {}).get("model_calls", 0))
        lines.append(
            f"- **ERRORS: {errors} of {calls} calls failed.** Every failed call scores "
            "zero, so the numbers below are not a measurement of this model."
        )
    lines.append(f"- **Control (noop) accuracy**: {report['control']['mean'] * 100:.2f}%")
    lines.append("")
    lines.append("## Effects versus the control arm")
    lines.append("")
    lines.append(
        "| Intervention | Side | Accuracy | Effect (pp) | 95% CI (pp) | Verdict | p | p (Holm) | MDE (pp) | Mean token delta |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for effect in report.get("effects", []):
        lines.append(
            "| `{intervention}` | {side} | {acc:.2f}% | {eff} | [{low}, {high}] | {verdict} | "
            "{p:.4f} | {holm:.4f} | {mde} | {delta:+.1f} |".format(
                intervention=effect["intervention_id"],
                side=effect.get("side") or "-",
                acc=effect["treatment_mean"] * 100,
                eff=_pp(effect["effect"]),
                low=_pp(effect["ci_low"]),
                high=_pp(effect["ci_high"]),
                verdict=_verdict_label(str(effect.get("power_verdict", "null"))),
                p=effect["p_value"],
                holm=effect["p_holm"],
                mde=f"{effect['mde'] * 100:.2f}",
                delta=effect["mean_token_delta"],
            )
        )
    lines.append("")
    lines.append(
        f"Effect is the paired per-item difference against the `noop` control over "
        f"{report['n_items']} items and {report['repeats']} repeats. Intervals are 95% "
        f"bootstrap percentile CIs over items. MDE is the smallest effect this run could "
        f"have detected at 80% power."
    )
    lines.append("")
    lines.append(
        "**Verdict** is `effect` when the interval excludes zero; **`UNDERPOWERED`** when "
        "it does not and the arm's declared replication target is smaller than the MDE, "
        "which is not evidence of absence; and `null` otherwise. An arm with no declared "
        "target reports `null` meaning only *nothing larger than this run's MDE*, which is "
        "a weaker claim than *no effect*."
    )
    lines.extend(_replication_notes(report))
    if report.get("notes"):
        lines.append("")
        lines.append(f"> {report['notes']}")
    lines.append("")
    return "\n".join(lines)
