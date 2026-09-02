"""Shared fixtures.

Everything here runs with no network and no API key, which is the point: CI has no
secrets configured at all, and a contributor should be able to run the whole suite on a
laptop on a train.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from stopbench import datasets
from stopbench.datasets import Dataset
from stopbench.providers import MockProvider
from stopbench.runner import RunConfig, RunResult, run

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def qa_dataset() -> Dataset:
    return datasets.load("qa-boolean")


@pytest.fixture(scope="session")
def fmt_dataset() -> Dataset:
    return datasets.load("instruct-format")


@pytest.fixture(scope="session")
def all_items(qa_dataset: Dataset, fmt_dataset: Dataset) -> list[str]:
    """Every piece of ablatable prose in the shipped datasets, as flat strings."""
    texts: list[str] = []
    for dataset in (qa_dataset, fmt_dataset):
        for item in dataset.items:
            texts.append(item.instruction)
            texts.append(item.context)
    return texts


@pytest.fixture
def small_run(tmp_path: Path, qa_dataset: Dataset) -> RunResult:
    """A real, tiny, offline run: two arms, six items, two repeats."""
    from stopbench.interventions import get

    config = RunConfig(
        dataset=qa_dataset,
        interventions=[get("negation")],
        sides=["context"],
        repeats=2,
        limit=6,
        resamples=200,
    )
    return run(
        config,
        MockProvider(),
        model="mock",
        params={"temperature": 0.0, "max_tokens": 64},
        out_dir=tmp_path,
    )
