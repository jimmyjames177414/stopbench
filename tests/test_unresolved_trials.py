"""A trial nobody resolved is not a failure.

CXS 0.1.1 adds the three-valued ``Outcome.verdict`` because ``passed`` is a boolean and
cannot carry a third outcome. StopBench can produce a provider error, so it must emit
``verdict`` and must omit ``passed`` for it.

The stakes are the whole reason this file exists: folding an unresolved trial into the
failure rate computes a number over a denominator that silently contains trials nobody
resolved, which is exactly the error this benchmark exists to expose in other people's
evaluations. Shipping it here would be self-refuting.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from stopbench.datasets import Dataset
from stopbench.interventions import get
from stopbench.providers import (
    CompletionRequest,
    CompletionResponse,
    MockProvider,
    ProviderError,
)
from stopbench.report import _outcome_from_dict, build_report, load_run
from stopbench.runner import RunConfig, RunResult, run
from stopbench.types import CXS_VERSION, SUPPORTED_CXS_VERSIONS


class FlakyProvider:
    """Fails every ``fail_every``-th call, so a run has real unresolved trials."""

    name = "flaky"
    base_url = None

    def __init__(self, fail_every: int = 3) -> None:
        self.inner = MockProvider(noise=0.0)
        self.fail_every = fail_every
        self.calls = 0

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        self.calls += 1
        if self.calls % self.fail_every == 0:
            raise ProviderError("simulated endpoint failure")
        return self.inner.complete(request)


@pytest.fixture
def flaky_run(tmp_path: Path, qa_dataset: Dataset) -> RunResult:
    return run(
        RunConfig(
            dataset=qa_dataset,
            interventions=[get("negation")],
            sides=["context"],
            repeats=2,
            limit=12,
            resamples=300,
        ),
        FlakyProvider(),
        model="flaky",
        params={"temperature": 0.0},
        out_dir=tmp_path,
    )


def _outcomes(result: RunResult) -> list[dict[str, object]]:
    return [
        json.loads(line)
        for line in (result.directory / "outcomes.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


# --------------------------------------------------------------------------------------
# The record on disk
# --------------------------------------------------------------------------------------


def test_an_errored_trial_gets_verdict_error(flaky_run: RunResult) -> None:
    errored = [o for o in _outcomes(flaky_run) if o["verdict"] == "error"]
    assert errored, "the flaky provider should have produced failures"
    assert len(errored) == flaky_run.manifest.totals["errors"]


def test_an_errored_trial_omits_passed_entirely(flaky_run: RunResult) -> None:
    """Not ``passed: false``. Absent, so a 0.1-only reader skips the record rather than
    silently misreading an unresolved trial as a failure - the desired failure mode."""
    for outcome in _outcomes(flaky_run):
        if outcome["verdict"] == "error":
            assert "passed" not in outcome, outcome


def test_a_resolved_trial_still_carries_both_and_they_agree(flaky_run: RunResult) -> None:
    resolved = [o for o in _outcomes(flaky_run) if o["verdict"] in ("true", "false")]
    assert resolved
    for outcome in resolved:
        assert "passed" in outcome
        assert outcome["passed"] is (outcome["verdict"] == "true")


def test_the_errored_record_says_why(flaky_run: RunResult) -> None:
    errored = next(o for o in _outcomes(flaky_run) if o["verdict"] == "error")
    detail = errored["detail"]
    assert isinstance(detail, dict)
    assert "simulated endpoint failure" in str(detail.get("error"))


# --------------------------------------------------------------------------------------
# The denominator
# --------------------------------------------------------------------------------------


def test_unresolved_trials_are_excluded_from_every_denominator(flaky_run: RunResult) -> None:
    outcomes = _outcomes(flaky_run)
    resolved = [o for o in outcomes if o["verdict"] in ("true", "false")]
    excluded = [o for o in outcomes if o["verdict"] == "error"]
    assert excluded, "this test is meaningless without exclusions"

    resolution = flaky_run.report["resolution"]
    assert resolution["resolved_trials"] == len(resolved)
    assert resolution["excluded_trials"] == len(excluded)
    assert sum(resolution["excluded_by_arm"].values()) == len(excluded)


def test_the_accuracy_is_over_resolved_trials_only(flaky_run: RunResult) -> None:
    """Reconstruct the reported mean independently from the raw records.

    Note the reported figure is a mean of per-item means, not a flat mean over trials:
    items are the independent unit, and dropping errors leaves items with unequal numbers
    of resolved repeats. Both are computed here so the difference is deliberate rather
    than a coincidence of this fixture.
    """
    outcomes = {o["trial_id"]: o for o in _outcomes(flaky_run)}
    trials = [
        json.loads(line)
        for line in (flaky_run.directory / "trials.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    per_item: dict[str, dict[str, list[float]]] = {}
    for trial in trials:
        outcome = outcomes[trial["trial_id"]]
        if outcome["verdict"] not in ("true", "false"):
            continue
        arm = per_item.setdefault(trial["intervention_id"], {})
        arm.setdefault(trial["item_id"], []).append(float(outcome["score"]))

    for arm, items in per_item.items():
        expected = sum(sum(v) / len(v) for v in items.values()) / len(items)
        assert flaky_run.report["arm_means"][arm] == pytest.approx(expected)

    # And the number the old code would have printed is genuinely different.
    every_score = [float(o["score"]) for o in outcomes.values()]
    poisoned = sum(every_score) / len(every_score)
    reported = flaky_run.report["control"]["mean"]
    assert poisoned < reported, "errors scored zero would have dragged the rate down"


def test_every_effect_carries_its_resolved_and_excluded_counts(flaky_run: RunResult) -> None:
    for effect in flaky_run.report["effects"]:
        assert effect["n_trials_resolved"] > 0
        assert effect["n_trials_excluded"] >= 0
        assert (
            effect["n_trials_resolved"] + effect["n_trials_excluded"]
            == flaky_run.report["n_items"] * flaky_run.report["repeats"]
        )


def test_the_report_states_the_exclusions_beside_the_numbers(flaky_run: RunResult) -> None:
    """Next to the affected numbers, not in a footnote."""
    rendered = (flaky_run.directory / "report.md").read_text(encoding="utf-8")
    assert "did not resolve and are excluded from every denominator" in rendered
    assert "not scored zero" in rendered
    assert "left out of every number" in rendered
    assert "scores zero" not in rendered
    assert "resolved trials" in rendered
    assert "| Excluded |" in rendered


def test_a_run_nobody_answered_names_the_failure(tmp_path: Path, qa_dataset: Dataset) -> None:
    """A wrong --base-url must say so, not complain about a missing control arm."""
    config = RunConfig(dataset=qa_dataset, interventions=[], sides=["context"], limit=2)
    with pytest.raises(ValueError, match="simulated endpoint failure"):
        run(config, FlakyProvider(fail_every=1), model="flaky", params={}, out_dir=tmp_path)


def test_a_clean_run_does_not_grow_a_permanently_zero_column(small_run: RunResult) -> None:
    rendered = (small_run.directory / "report.md").read_text(encoding="utf-8")
    assert "| Excluded |" not in rendered
    assert small_run.report["resolution"]["excluded_trials"] == 0


def test_a_rebuilt_report_reaches_the_same_denominator(flaky_run: RunResult) -> None:
    """`stopbench report` re-derives everything from raw records, so the exclusion must
    survive a round trip through disk rather than living only in memory."""
    from stopbench.report import token_deltas_from_trials

    manifest, trials, outcomes = load_run(flaky_run.directory)
    rebuilt = build_report(
        manifest, trials, outcomes, token_deltas_from_trials(trials), resamples=300
    )
    assert rebuilt["resolution"] == flaky_run.report["resolution"]
    assert rebuilt["control"]["mean"] == pytest.approx(flaky_run.report["control"]["mean"])


# --------------------------------------------------------------------------------------
# Version handling
# --------------------------------------------------------------------------------------


def test_runs_are_written_as_0_1_1(flaky_run: RunResult) -> None:
    assert CXS_VERSION == "0.1.1"
    assert flaky_run.manifest.cxs_version == "0.1.1"


def test_a_pre_0_1_1_outcome_still_reads(flaky_run: RunResult) -> None:
    """0.1.1 is additive, so a 0.1 record carrying only `passed` must keep working."""
    legacy = _outcome_from_dict(
        {"trial_id": "t1", "scorer": "exact_match:v1", "score": 1.0, "passed": True}
    )
    assert legacy.verdict == "true"
    assert legacy.resolved is True

    legacy_fail = _outcome_from_dict(
        {"trial_id": "t2", "scorer": "exact_match:v1", "score": 0.0, "passed": False}
    )
    assert legacy_fail.verdict == "false"
    assert legacy_fail.resolved is True


def test_an_unknown_verdict_is_refused_rather_than_guessed_at() -> None:
    with pytest.raises(ValueError, match="not one of"):
        _outcome_from_dict({"trial_id": "t3", "scorer": "s", "score": 0.0, "verdict": "probably"})


def test_both_interchange_versions_are_accepted_by_submit(tmp_path: Path) -> None:
    """Rejecting 0.1 would defeat the point of an additive amendment: results submitted
    before it must not stop validating."""
    from stopbench import submit

    fixtures = Path(__file__).resolve().parent / "fixtures" / "submissions" / "good"
    assert set(SUPPORTED_CXS_VERSIONS) == {"0.1", "0.1.1"}
    for version in SUPPORTED_CXS_VERSIONS:
        target = tmp_path / version
        target.mkdir()
        manifest = json.loads((fixtures / "manifest.json").read_text(encoding="utf-8"))
        manifest["cxs_version"] = version
        (target / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (target / "report.json").write_text(
            (fixtures / "report.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        outcome = submit.validate(target)
        assert outcome.ok, f"{version}: {outcome.summary()}"
