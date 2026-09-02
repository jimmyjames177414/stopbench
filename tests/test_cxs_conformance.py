"""CXS v0.1 conformance.

Conformance is a claim about **files**, not about imports. A project is conformant if it
writes ``manifest.json`` with ``cxs_version: "0.1"`` and all required fields, its
``trials.jsonl`` and ``outcomes.jsonl`` validate against the vendored schemas, and it
ships a test asserting both on a real run of its own demo.

This is that test. Without it StopBench may not claim conformance, and the README does
not.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from stopbench.runner import RunResult
from stopbench.submit import schema_validator
from stopbench.types import CXS_VERSION

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def test_the_schemas_are_vendored_into_this_repository() -> None:
    """Not a dependency. Five repositories that pip-install each other rise and fall
    together and cannot be cloned in isolation."""
    expected = {
        "run-manifest.schema.json",
        "model-descriptor.schema.json",
        "intervention.schema.json",
        "trial.schema.json",
        "outcome.schema.json",
        "dataset-item.schema.json",
    }
    assert {path.name for path in SCHEMA_DIR.glob("*.schema.json")} == expected


@pytest.mark.parametrize(
    "name",
    [
        "run-manifest.schema.json",
        "model-descriptor.schema.json",
        "intervention.schema.json",
        "trial.schema.json",
        "outcome.schema.json",
        "dataset-item.schema.json",
    ],
)
def test_each_schema_is_itself_valid(name: str) -> None:
    import jsonschema

    jsonschema.Draft202012Validator.check_schema(
        json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
    )


def test_manifest_of_a_real_run_validates(small_run: RunResult) -> None:
    validator = schema_validator("run-manifest.schema.json")
    assert validator is not None
    manifest = json.loads((small_run.directory / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["cxs_version"] == CXS_VERSION
    errors = [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(manifest)]
    assert not errors, errors


def test_every_trial_of_a_real_run_validates(small_run: RunResult) -> None:
    validator = schema_validator("trial.schema.json")
    assert validator is not None
    lines = (small_run.directory / "trials.jsonl").read_text(encoding="utf-8").splitlines()
    assert lines
    for line in lines:
        validator.validate(json.loads(line))


def test_every_outcome_of_a_real_run_validates(small_run: RunResult) -> None:
    validator = schema_validator("outcome.schema.json")
    assert validator is not None
    lines = (small_run.directory / "outcomes.jsonl").read_text(encoding="utf-8").splitlines()
    assert lines
    for line in lines:
        validator.validate(json.loads(line))


def test_every_intervention_spec_of_a_real_run_validates(small_run: RunResult) -> None:
    validator = schema_validator("intervention.schema.json")
    assert validator is not None
    specs = json.loads((small_run.directory / "interventions.json").read_text(encoding="utf-8"))
    assert any(spec["kind"] == "noop" for spec in specs), "the control arm must be recorded"
    for spec in specs:
        validator.validate(spec)


def test_the_on_disk_layout_is_the_one_the_spec_names(small_run: RunResult) -> None:
    assert sorted(path.name for path in small_run.directory.iterdir()) == [
        "interventions.json",
        "manifest.json",
        "outcomes.jsonl",
        "report.json",
        "report.md",
        "trials.jsonl",
    ]
