"""Dataset integrity.

A benchmark result that does not pin the exact bytes it ran on is not reproducible, so
the digest check is a test and not a convention. The label checks exist because a label
nobody verifies drifts away from the data it describes within two commits.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import jsonschema
import pytest

from stopbench import datasets, interventions
from stopbench.datasets import Dataset, DatasetError
from stopbench.interventions import get
from stopbench.submit import schema_validator

REPO_ROOT = Path(__file__).resolve().parents[1]
DATASETS = ("qa-boolean", "instruct-format")

NEGATION_MARKERS = get("negation")


def _has_negation_marker(text: str) -> bool:
    """True when the negation intervention would actually change this text."""
    return NEGATION_MARKERS.apply(text) != text


@pytest.mark.parametrize("name", DATASETS)
def test_digest_matches_the_committed_manifest(name: str) -> None:
    """Loading verifies by default; this asserts the committed pin is the current one."""
    dataset = datasets.load(name)
    manifest = json.loads(
        (REPO_ROOT / "data" / name / "v1" / "manifest.json").read_text(encoding="utf-8")
    )
    assert dataset.sha256 == manifest["sha256"]
    assert dataset.n_items == manifest["n_items"]


def test_a_tampered_dataset_is_rejected(tmp_path: Path) -> None:
    source = REPO_ROOT / "data" / "qa-boolean" / "v1"
    target = tmp_path / "qa-boolean" / "v1"
    target.mkdir(parents=True)
    for path in source.iterdir():
        (target / path.name).write_bytes(path.read_bytes())
    with (target / "items.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "id": "qa.9999",
                    "task": "qa-boolean",
                    "instruction_id": "qa-i1",
                    "context": "An extra item nobody pinned.",
                    "question": "Is this pinned?",
                    "scorer": "exact_match",
                    "expected": "no",
                    "labels": {},
                }
            )
            + "\n"
        )
    with pytest.raises(DatasetError, match="digest mismatch"):
        datasets.load("qa-boolean", root=tmp_path)


@pytest.mark.parametrize("name", DATASETS)
def test_ids_are_unique_and_well_formed(name: str) -> None:
    dataset = datasets.load(name)
    ids = [item.id for item in dataset.items]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"[a-z]+\.\d{4}", item_id) for item_id in ids)


@pytest.mark.parametrize("name", DATASETS)
def test_every_raw_item_matches_the_item_schema(name: str) -> None:
    validator = schema_validator("dataset-item.schema.json")
    assert validator is not None
    path = REPO_ROOT / "data" / name / "v1" / "items.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            validator.validate(json.loads(line))


@pytest.mark.parametrize("name", DATASETS)
def test_every_item_has_non_empty_ablatable_parts(name: str) -> None:
    """A vacuous instruction or context would make one side of the comparison meaningless."""
    for item in datasets.load(name).items:
        assert item.instruction.strip()
        assert item.context.strip()
        assert item.question.strip()


def test_qa_counts_are_what_provenance_claims(qa_dataset: Dataset) -> None:
    items = qa_dataset.items
    assert len(items) == 150
    assert sum(1 for i in items if i.labels["negation_bearing"]) == 75
    assert sum(1 for i in items if i.expected == "yes") == 75
    assert sum(1 for i in items if i.expected == "no") == 75


def test_qa_negation_labels_are_true_of_the_actual_text(qa_dataset: Dataset) -> None:
    """`negation_bearing` means the negation intervention changes the context. Verified,
    not asserted: a hand-maintained label drifts, a checked one cannot."""
    for item in qa_dataset.items:
        assert _has_negation_marker(item.context) == bool(item.labels["negation_bearing"]), item.id


def test_qa_is_not_solvable_by_spotting_negation_markers(qa_dataset: Dataset) -> None:
    """Answering `no` whenever a marker appears must score well below 100%.

    Without this off-diagonal mass the dataset would measure marker detection rather than
    comprehension, and removing negation would merely flip a label.
    """
    correct = sum(
        1
        for item in qa_dataset.items
        if (item.expected == "no") == bool(item.labels["negation_bearing"])
    )
    assert correct / len(qa_dataset.items) == pytest.approx(110 / 150)


def test_qa_instruction_frames_carry_material_for_every_intervention(qa_dataset: Dataset) -> None:
    """Otherwise the instruction-side arm is a no-op for some categories and the
    instruction-vs-context comparison is not a comparison."""
    frames = {item.instruction for item in qa_dataset.items}
    assert len(frames) == 5
    for frame in frames:
        for name in interventions.available():
            assert interventions.get(name).apply(frame) != frame, (name, frame)


def test_fmt_instructions_carry_material_for_every_intervention(fmt_dataset: Dataset) -> None:
    for item in fmt_dataset.items:
        for name in interventions.available():
            assert interventions.get(name).apply(item.instruction) != item.instruction


def test_fmt_expected_is_a_usable_json_schema(fmt_dataset: Dataset) -> None:
    for item in fmt_dataset.items:
        jsonschema.Draft202012Validator.check_schema(item.expected)
        assert item.expected["additionalProperties"] is False
        assert item.expected["required"]


def test_fmt_const_is_the_first_integer_in_the_context(fmt_dataset: Dataset) -> None:
    """The one content check in an otherwise structural task; the mock relies on it too."""
    for item in fmt_dataset.items:
        consts = [prop["const"] for prop in item.expected["properties"].values() if "const" in prop]
        assert len(consts) == 1, item.id
        numbers = re.findall(r"\d+", item.context)
        assert numbers, item.id
        assert int(numbers[0]) == consts[0], item.id


def test_missing_dataset_raises_a_useful_error(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="no dataset"):
        datasets.load("does-not-exist", root=tmp_path)


def test_available_lists_both_shipped_datasets() -> None:
    assert set(DATASETS) <= set(datasets.available())


@pytest.mark.parametrize("name", DATASETS)
def test_provenance_and_licence_ship_with_the_data(name: str) -> None:
    directory = REPO_ROOT / "data" / name / "v1"
    assert (directory / "PROVENANCE.md").is_file()
    assert (directory / "LICENSE").is_file()
    provenance = (directory / "PROVENANCE.md").read_text(encoding="utf-8").lower()
    assert "cannot" in provenance
    assert "training" in provenance
