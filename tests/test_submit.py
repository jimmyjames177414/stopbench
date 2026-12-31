"""Submission validation.

The four rejections below are the ones the design brief calls out, and each has a
committed fixture in ``tests/fixtures/submissions/`` so CI exercises exactly what a
contributor's pull request would hit.

What these tests do **not** prove, and neither does CI: that the submitted numbers came
from the model the manifest names. We cannot re-run somebody else's model. Submitted
results are self-reported and schema-validated, not independently verified.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from stopbench import submit
from stopbench.runner import RunResult

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "submissions"


def test_a_good_submission_passes() -> None:
    result = submit.validate(FIXTURES / "good")
    assert result.ok, result.summary()
    assert "items" in result.summary()


def test_reject_missing_manifest() -> None:
    result = submit.validate(FIXTURES / "missing-manifest")
    assert not result.ok
    assert {p.code for p in result.problems} == {"missing-manifest"}
    assert "not reproducible" in result.summary()


def test_reject_missing_intervals() -> None:
    result = submit.validate(FIXTURES / "missing-intervals")
    assert not result.ok
    assert "missing-interval" in {p.code for p in result.problems}
    assert "needs its N, repeats and interval" in result.summary()


def test_reject_wrong_schema_version() -> None:
    result = submit.validate(FIXTURES / "wrong-version")
    assert not result.ok
    assert {p.code for p in result.problems} == {"schema-version"}
    assert "0.9" in result.summary()


def test_reject_unknown_intervention_id() -> None:
    result = submit.validate(FIXTURES / "unknown-intervention")
    assert not result.ok
    assert "unknown-intervention" in {p.code for p in result.problems}
    assert "subjunctive-mood" in result.summary()


def test_reject_a_directory_that_does_not_exist(tmp_path: Path) -> None:
    result = submit.validate(tmp_path / "nothing-here")
    assert not result.ok
    assert result.problems[0].code == "missing-manifest"


def test_reject_a_run_that_mostly_errored(tmp_path: Path) -> None:
    """A run where every call failed produces a tidy-looking table of zeros. It is not a
    measurement, and it must not become a leaderboard row."""
    target = tmp_path / "errored"
    target.mkdir()
    manifest = json.loads((FIXTURES / "good" / "manifest.json").read_text(encoding="utf-8"))
    manifest["totals"] = {
        "model_calls": 100,
        "errors": 100,
        "prompt_tokens": 0,
        "completion_tokens": 0,
    }
    (target / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (target / "report.json").write_text(
        (FIXTURES / "good" / "report.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    result = submit.validate(target)
    assert not result.ok
    assert "error-rate" in {p.code for p in result.problems}


def test_reject_the_toys_answers_under_a_real_models_name(tmp_path: Path) -> None:
    """Runs made before `run` refused this are still on people's disks."""
    target = tmp_path / "toy"
    shutil.copytree(FIXTURES / "good", target)
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    manifest["models"][0]["model"] = "qwen3:8b"
    (target / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert {p.code for p in submit.validate(target).problems} == {"toy-under-another-name"}
    with pytest.raises(ValueError, match="built-in toy"):
        submit.package(target, tmp_path / "results")


def test_reject_a_run_over_part_of_the_dataset(tmp_path: Path, small_run: RunResult) -> None:
    """Six of 150 questions are a try-out, not a row for the dataset they came from."""
    problems = submit.validate(small_run.directory).problems
    assert [p.code for p in problems] == ["partial-run"], "one line, not one for each arm"
    assert "noop, " in str(problems[0])
    assert "only 12 of the 300 trials" in str(problems[0])
    assert "(150 items x 2 repeats)" in str(problems[0])


def test_failed_calls_do_not_make_a_complete_run_partial(tmp_path: Path) -> None:
    """Those are counted by the error rate, which allows a few."""
    target = tmp_path / "few-errors"
    shutil.copytree(FIXTURES / "good", target)
    report = json.loads((target / "report.json").read_text(encoding="utf-8"))
    report["control"] |= {"n_items": 149, "n_trials_resolved": 298, "n_trials_excluded": 2}
    (target / "report.json").write_text(json.dumps(report), encoding="utf-8")
    assert submit.validate(target).ok


def test_reject_a_report_without_a_control_arm(tmp_path: Path) -> None:
    target = tmp_path / "no-control"
    target.mkdir()
    (target / "manifest.json").write_text(
        (FIXTURES / "good" / "manifest.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    report = json.loads((FIXTURES / "good" / "report.json").read_text(encoding="utf-8"))
    report["control"] = {"arm": "articles@context", "mean": 0.9, "n_items": 20}
    (target / "report.json").write_text(json.dumps(report), encoding="utf-8")
    result = submit.validate(target)
    assert "missing-control" in {p.code for p in result.problems}


def test_packaging_a_good_submission_writes_model_and_date_directories(tmp_path: Path) -> None:
    target = submit.package(FIXTURES / "good", tmp_path)
    assert target.parent.name == "mock"
    assert target.name.count("-") == 2  # YYYY-MM-DD
    for name in ("manifest.json", "report.json", "report.md", "SUBMISSION.md"):
        assert (target / name).is_file(), name


def test_the_submission_note_says_self_reported_not_verified(tmp_path: Path) -> None:
    target = submit.package(FIXTURES / "good", tmp_path)
    note = (target / "SUBMISSION.md").read_text(encoding="utf-8")
    assert "self-reported and schema-validated, not independently verified" in note
    assert "cannot re-run the model" in note


def test_packaging_a_bad_submission_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="cxs_version"):
        submit.package(FIXTURES / "wrong-version", tmp_path)


def test_raw_trials_are_excluded_unless_asked_for(tmp_path: Path) -> None:
    target = submit.package(FIXTURES / "good", tmp_path)
    assert not (target / "trials.jsonl").exists()
    note = (target / "SUBMISSION.md").read_text(encoding="utf-8")
    assert "Raw trials included: no" in note


def test_slug_is_filesystem_safe() -> None:
    assert submit.slug("Qwen3:8B-Instruct") == "qwen3-8b-instruct"
    assert submit.slug("///") == "unknown"


def test_every_committed_result_directory_validates() -> None:
    """Whatever ends up under results/ must survive the same gate a PR does."""
    results = Path(__file__).resolve().parents[1] / "results"
    for manifest in results.rglob("manifest.json"):
        if "_scratch" in manifest.parts:
            continue
        outcome = submit.validate(manifest.parent)
        assert outcome.ok, f"{manifest.parent}: {outcome.summary()}"
