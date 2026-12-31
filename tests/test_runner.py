"""Runner behaviour: the control arm, the cost controls, and the on-disk layout."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from stopbench import textops
from stopbench.datasets import Dataset
from stopbench.interventions import NOOP_ID, get
from stopbench.prompt import arm_id, build
from stopbench.providers import CompletionRequest, CompletionResponse, MockProvider
from stopbench.report import render_markdown
from stopbench.runner import MaxCallsExceeded, RunConfig, RunResult, dry_run, run


def _config(dataset: Dataset, **kwargs: object) -> RunConfig:
    defaults: dict[str, object] = {
        "interventions": [get("negation")],
        "sides": ["instruction", "context"],
        "repeats": 2,
        "limit": 5,
        "resamples": 200,
    }
    defaults.update(kwargs)
    return RunConfig(dataset=dataset, **defaults)  # type: ignore[arg-type]


def test_the_control_arm_is_added_even_when_not_requested(qa_dataset: Dataset) -> None:
    arms = _config(qa_dataset).arms()
    assert arms[0].id == NOOP_ID
    assert [arm.id for arm in arms] == [NOOP_ID, "negation@instruction", "negation@context"]


def test_asking_for_noop_does_not_duplicate_the_control(qa_dataset: Dataset) -> None:
    arms = _config(qa_dataset, interventions=[get(NOOP_ID), get("negation")]).arms()
    assert [arm.id for arm in arms].count(NOOP_ID) == 1


def test_dry_run_counts_calls_without_calling_anything(qa_dataset: Dataset) -> None:
    estimate = dry_run(_config(qa_dataset))
    assert estimate.model_calls == 3 * 5 * 2
    assert estimate.n_items == 5
    assert estimate.estimated_prompt_tokens > 0


def test_max_calls_stops_the_run(qa_dataset: Dataset, tmp_path: Path) -> None:
    with pytest.raises(MaxCallsExceeded, match="--max-calls"):
        run(
            _config(qa_dataset, max_calls=4),
            MockProvider(),
            model="mock",
            params={"temperature": 0.0},
            out_dir=tmp_path,
        )
    # The raw trials that did complete are still on disk: trials.jsonl is append-only.
    trials = next(tmp_path.glob("*/trials.jsonl"))
    assert len(trials.read_text(encoding="utf-8").splitlines()) == 4


def test_run_writes_the_cxs_directory_layout(small_run: RunResult) -> None:
    for name in (
        "manifest.json",
        "interventions.json",
        "trials.jsonl",
        "outcomes.jsonl",
        "report.json",
        "report.md",
    ):
        assert (small_run.directory / name).is_file(), name


def test_run_records_one_trial_and_one_outcome_per_call(small_run: RunResult) -> None:
    assert len(small_run.trials) == 2 * 6 * 2
    assert len(small_run.outcomes) == len(small_run.trials)
    assert {t.trial_id for t in small_run.trials} == {o.trial_id for o in small_run.outcomes}


def test_run_reports_no_errors_on_the_offline_path(small_run: RunResult) -> None:
    assert small_run.manifest.totals["errors"] == 0


def test_determinism_is_only_claimed_when_repeats_actually_agreed(small_run: RunResult) -> None:
    """The mock adds seeded noise keyed on the repeat index, so repeats disagree."""
    assert small_run.manifest.determinism == "stochastic"


def test_a_run_whose_repeats_agree_at_temperature_zero_is_called_deterministic(
    qa_dataset: Dataset, tmp_path: Path
) -> None:
    result = run(
        _config(qa_dataset, interventions=[get("negation")]),
        MockProvider(noise=0.0),
        model="mock",
        params={"temperature": 0.0},
        out_dir=tmp_path,
    )
    assert result.manifest.determinism == "deterministic"


def test_manifest_pins_the_dataset_and_the_word_lists(small_run: RunResult) -> None:
    assert len(small_run.manifest.dataset["sha256"]) == 64
    assert len(small_run.manifest.word_lists["negation"]) == 64


def test_resume_skips_trials_already_on_disk(qa_dataset: Dataset, tmp_path: Path) -> None:
    config = _config(qa_dataset, limit=3, repeats=1)
    first = run(
        config,
        MockProvider(),
        model="mock",
        params={"temperature": 0.0},
        out_dir=tmp_path,
        experiment_id="RESUMEME",
    )
    written = len(first.trials)
    second = run(
        config,
        MockProvider(),
        model="mock",
        params={"temperature": 0.0},
        out_dir=tmp_path,
        experiment_id="RESUMEME",
        resume=True,
    )
    assert written == 3 * 3
    # No new calls were made, but the report still covers the whole experiment: the raw
    # records on disk are read back in, so a resumed run is not a partial one.
    assert len(second.trials) == written
    assert second.report["control"]["arm"] == NOOP_ID
    lines = (tmp_path / "RESUMEME" / "trials.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == written


def test_report_effects_cover_every_non_control_arm(small_run: RunResult) -> None:
    arms = {effect["arm"] for effect in small_run.report["effects"]}
    assert arms == {"negation@context"}
    assert small_run.report["control"]["arm"] == NOOP_ID


def test_every_reported_effect_carries_n_repeats_and_an_interval(small_run: RunResult) -> None:
    for effect in small_run.report["effects"]:
        for field in ("n_items", "repeats", "ci_low", "ci_high", "mde", "p_value", "p_holm"):
            assert effect[field] is not None, field


def test_the_articles_control_is_reported_as_underpowered_not_null(
    qa_dataset: Dataset, tmp_path: Path
) -> None:
    """v0.1 cannot resolve the 1pp target this arm exists to reproduce, so it must never
    render as a null. The report has to say so in words a reader cannot skim past."""
    result = run(
        _config(qa_dataset, interventions=[get("articles")], sides=["context"], limit=30),
        MockProvider(),
        model="mock",
        params={"temperature": 0.0},
        out_dir=tmp_path,
    )
    effect = next(e for e in result.report["effects"] if e["arm"] == "articles@context")
    assert effect["replication_target"] == pytest.approx(0.01)
    assert effect["mde"] > effect["replication_target"]
    assert effect["power_verdict"] == "underpowered"
    assert effect["n_for_target"] > effect["n_items"]

    rendered = (result.directory / "report.md").read_text(encoding="utf-8")
    assert "**UNDERPOWERED**" in rendered
    assert "is UNDERPOWERED, not null" in rendered
    assert "unvalidated" in rendered
    assert f"{int(effect['n_for_target']):,} items" in rendered


def test_an_arm_without_a_target_renders_a_plain_null(small_run: RunResult) -> None:
    effect = next(e for e in small_run.report["effects"] if e["intervention_id"] == "negation")
    assert effect["replication_target"] is None
    assert effect["n_for_target"] is None
    assert effect["power_verdict"] in {"effect", "null"}


def test_the_verdict_legend_explains_what_a_bare_null_means(small_run: RunResult) -> None:
    rendered = (small_run.directory / "report.md").read_text(encoding="utf-8")
    assert "nothing larger than this run's MDE" in rendered


def test_rendered_markdown_states_n_and_the_interval(small_run: RunResult) -> None:
    text = (small_run.directory / "report.md").read_text(encoding="utf-8")
    assert "N items" in text
    assert "Repeats" in text
    assert "95% CI" in text
    assert "MDE" in text


def test_trials_are_valid_json_lines_and_append_only(small_run: RunResult) -> None:
    lines = (small_run.directory / "trials.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(small_run.trials)
    for line in lines:
        json.loads(line)


# --------------------------------------------------------------------------------------
# prompt assembly
# --------------------------------------------------------------------------------------


def test_the_question_is_never_ablated(qa_dataset: Dataset) -> None:
    """It is the CXS removable:false unit; holding it constant is what makes the
    instruction side and the context side comparable to each other."""
    item = next(i for i in qa_dataset.items if i.labels["negation_bearing"])
    for side in ("instruction", "context", "both"):
        prompt = build(item, get("negation"), side)  # type: ignore[arg-type]
        assert prompt.messages[1]["content"].endswith(item.question)


def test_instruction_side_leaves_the_context_alone(qa_dataset: Dataset) -> None:
    item = next(i for i in qa_dataset.items if i.labels["negation_bearing"])
    prompt = build(item, get("negation"), "instruction")
    assert prompt.context == item.context
    assert prompt.instruction != item.instruction


def test_context_side_leaves_the_instruction_alone(qa_dataset: Dataset) -> None:
    item = next(i for i in qa_dataset.items if i.labels["negation_bearing"])
    prompt = build(item, get("negation"), "context")
    assert prompt.instruction == item.instruction
    assert prompt.context != item.context


def test_both_sides_changes_more_than_either_alone(qa_dataset: Dataset) -> None:
    item = next(i for i in qa_dataset.items if i.labels["negation_bearing"])
    deltas = {
        side: build(item, get("negation"), side).token_delta  # type: ignore[arg-type]
        for side in ("instruction", "context", "both")
    }
    assert deltas["both"] == deltas["instruction"] + deltas["context"]


def test_noop_prompt_is_byte_identical_to_the_item(qa_dataset: Dataset) -> None:
    item = qa_dataset.items[0]
    prompt = build(item, get(NOOP_ID), "context")
    assert prompt.instruction == item.instruction
    assert prompt.context == item.context
    assert prompt.token_delta == 0


def test_arm_id_naming() -> None:
    assert arm_id("negation", "context") == "negation@context"
    assert arm_id(NOOP_ID, "context") == NOOP_ID
    assert arm_id("negation", None) == "negation"


def test_resume_refuses_trials_that_another_model_answered(
    qa_dataset: Dataset, tmp_path: Path
) -> None:
    """Otherwise the toy's first half would be reported under the second model's name."""
    config = _config(qa_dataset, sides=["context"], repeats=1, limit=2)
    first = run(config, MockProvider(), model="mock", params={}, out_dir=tmp_path)
    with pytest.raises(ValueError, match="One run is one model"):
        run(
            config,
            MockProvider(),
            model="qwen3:8b",
            params={},
            out_dir=tmp_path,
            resume=True,
            experiment_id=first.experiment_id,
        )


def test_resume_refuses_trials_whose_prompt_another_rule_made(
    qa_dataset: Dataset, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stopped before the articles rule changed, a run would mix two rules in one arm."""
    config = _config(
        qa_dataset, interventions=[get("articles")], sides=["context"], repeats=1, limit=18
    )
    with monkeypatch.context() as before:
        before.setattr(textops, "_WORD_RE", re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*"))
        run(config, MockProvider(), model="mock", params={}, out_dir=tmp_path, experiment_id="OLD")
    path = tmp_path / "OLD" / "trials.jsonl"
    saved = path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match=r"articles@context now makes another prompt of qa\.0018"):
        run(
            config,
            MockProvider(),
            model="mock",
            params={},
            out_dir=tmp_path,
            resume=True,
            experiment_id="OLD",
        )
    assert path.read_text(encoding="utf-8") == saved


class _AlwaysRight:
    """A model that no deletion bothers, so every per-item difference is zero."""

    name = "always-right"
    base_url = None

    def __init__(self, dataset: Dataset) -> None:
        self.expected = {item.question: str(item.expected) for item in dataset.items}

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        question = request.messages[-1]["content"].rsplit("\n\n", 1)[1]
        return CompletionResponse(text=self.expected[question])


def test_one_repeat_is_not_one_repeats(small_run: RunResult) -> None:
    rendered = render_markdown({**small_run.report, "n_items": 1, "repeats": 1})
    assert "over 1 item and 1 repeat." in rendered


def test_a_run_without_spread_does_not_claim_a_resolvable_target(
    qa_dataset: Dataset, tmp_path: Path
) -> None:
    config = _config(qa_dataset, interventions=[get("articles")], sides=["context"], limit=22)
    result = run(config, _AlwaysRight(qa_dataset), model="m", params={}, out_dir=tmp_path)
    rendered = (result.directory / "report.md").read_text(encoding="utf-8")
    assert "**UNDERPOWERED** | 1.0000 | 1.0000 | n/a |" in rendered
    assert "the target is resolvable" not in rendered
    assert "**MDE `n/a`**" in rendered
    assert "same difference. That leaves open" in rendered
    assert "Infinity" not in (result.directory / "report.json").read_text(encoding="utf-8")


def test_an_effect_beside_an_mde_above_the_target_is_not_called_a_replication(
    small_run: RunResult,
) -> None:
    report = dict(small_run.report)
    effect = {**report["effects"][0], "power_verdict": "effect", "mde": 0.28}
    effect |= {"replication_target": 0.01, "replication_target_source": "a paper"}
    rendered = render_markdown({**report, "effects": [effect]})
    assert "the target is resolvable" not in rendered
    assert "**not** a replication" in rendered
