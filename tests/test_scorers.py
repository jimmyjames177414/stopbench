"""Scorer behaviour, including the awkward cases a real model actually produces."""

from __future__ import annotations

import pytest

from stopbench import scorers
from stopbench.datasets import DatasetItem


def _item(expected: object, scorer: str = "exact_match") -> DatasetItem:
    return DatasetItem(
        id="t.0001",
        task="test",
        instruction="Answer.",
        context="Some context.",
        question="A question?",
        scorer=scorer,
        expected=expected,
        labels={},
    )


@pytest.mark.parametrize(
    "response",
    ["no", "No", " no ", "no.", '"no"', "NO!", "`no`"],
)
def test_exact_match_normalises_case_quotes_and_a_trailing_stop(response: str) -> None:
    assert scorers.get("exact_match").score(response, _item("no")).passed


@pytest.mark.parametrize(
    "response",
    ["yes", "no, because the passage says so", "The answer is no", "n o", ""],
)
def test_exact_match_rejects_anything_else(response: str) -> None:
    """Following the "reply with one word" instruction is part of the task."""
    assert not scorers.get("exact_match").score(response, _item("no")).passed


def test_exact_match_detail_names_both_sides() -> None:
    detail = scorers.get("exact_match").score("yes", _item("no")).detail
    assert detail["expected"] == "no"
    assert detail["got"] == "yes"


SCHEMA = {
    "type": "object",
    "required": ["name", "count"],
    "properties": {"name": {"type": "string"}, "count": {"type": "integer", "const": 14}},
    "additionalProperties": False,
}


def test_json_schema_valid_accepts_a_bare_object() -> None:
    result = scorers.get("json_schema_valid").score(
        '{"name": "depot", "count": 14}', _item(SCHEMA, "json_schema_valid")
    )
    assert result.passed
    assert result.score == 1.0


def test_json_schema_valid_rejects_a_code_fence_even_when_the_json_is_perfect() -> None:
    """Every instruct-format instruction forbids the fence, so fencing fails the task.

    This is a deliberate scorer choice and it is stated in the README limitations.
    """
    result = scorers.get("json_schema_valid").score(
        '```json\n{"name": "depot", "count": 14}\n```', _item(SCHEMA, "json_schema_valid")
    )
    assert not result.passed
    assert "code fence" in result.detail["reason"]


@pytest.mark.parametrize(
    ("response", "reason_fragment"),
    [
        ("", "empty"),
        ("Sorry, I need more detail.", "not JSON"),
        ('{"name": "depot", "count": 14', "not JSON"),
        ('{"name": "depot"}', "schema"),
        ('{"name": "depot", "count": 15}', "schema"),
        ('{"name": "depot", "count": 14, "extra": 1}', "schema"),
        ('{"name": 3, "count": 14}', "schema"),
    ],
)
def test_json_schema_valid_rejects_and_explains(response: str, reason_fragment: str) -> None:
    result = scorers.get("json_schema_valid").score(response, _item(SCHEMA, "json_schema_valid"))
    assert not result.passed
    assert reason_fragment in result.detail["reason"]


def test_regex_scorer_searches_anywhere_in_the_response() -> None:
    scorer = scorers.get("regex")
    assert scorer.score("the answer is 42", _item(r"\b42\b", "regex")).passed
    assert not scorer.score("the answer is 41", _item(r"\b42\b", "regex")).passed


def test_unknown_scorer_names_the_alternatives() -> None:
    with pytest.raises(KeyError, match="exact_match"):
        scorers.get("llm_judge")


def test_available_lists_the_three_deterministic_scorers() -> None:
    assert scorers.available() == ["exact_match", "json_schema_valid", "regex"]
