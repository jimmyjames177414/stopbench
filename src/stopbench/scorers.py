"""Deterministic scorers. No LLM judge in v0.1, on purpose.

An LLM judge would introduce a second model whose own sensitivity to deleted function
words is unmeasured, which is precisely the variable this benchmark is trying to isolate.
So v0.1 measures only tasks a program can mark: a one-word answer, and a structured
output that either parses and validates or does not.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

import jsonschema

from stopbench.datasets import DatasetItem


@dataclass(frozen=True)
class Score:
    """One scored response."""

    score: float
    passed: bool
    detail: dict[str, Any]


class Scorer(Protocol):
    """Marks one response against one item."""

    id: str

    def score(self, response: str, item: DatasetItem) -> Score:  # pragma: no cover - protocol
        ...


_TRAILING_PUNCTUATION = re.compile(r"[.!]+$")
_SURROUNDING_QUOTES = re.compile(r"^[\"'`]+|[\"'`]+$")


class ExactMatch:
    """Case-insensitive match after a short, documented normalisation.

    Normalisation is limited to: surrounding whitespace, surrounding quotes, and a single
    run of trailing full stops or exclamation marks. Everything else is left alone, so a
    model that answers "no, because the passage says so" scores zero. That is intended:
    the instruction asks for one word, and following it is part of the task.
    """

    id = "exact_match:v1"

    def score(self, response: str, item: DatasetItem) -> Score:
        got = self.normalise(response)
        want = self.normalise(str(item.expected))
        passed = got == want
        return Score(
            score=1.0 if passed else 0.0,
            passed=passed,
            detail={"expected": want, "got": got, "raw_length": len(response)},
        )

    @staticmethod
    def normalise(text: str) -> str:
        stripped = _SURROUNDING_QUOTES.sub("", text.strip())
        return _TRAILING_PUNCTUATION.sub("", stripped).strip().lower()


class JsonSchemaValid:
    """Strict structural validity: the whole response must be the JSON object.

    A response wrapped in a Markdown code fence scores zero even when the JSON inside it
    is perfect, because every ``instruct-format`` instruction explicitly forbids the
    fence. That is a scorer *choice*, and it is what makes format-instruction compliance
    measurable rather than silently repaired. ``docs/interventions.md`` says so, and so
    does the README's limitations section.
    """

    id = "json_schema_valid:v1"

    def score(self, response: str, item: DatasetItem) -> Score:
        text = response.strip()
        if not text:
            return Score(0.0, False, {"reason": "empty response"})
        if text.startswith("```") or text.startswith("~~~"):
            return Score(0.0, False, {"reason": "response was wrapped in a code fence"})
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            return Score(0.0, False, {"reason": "response was not JSON", "error": str(exc)})
        try:
            jsonschema.validate(parsed, item.expected)
        except jsonschema.ValidationError as exc:
            return Score(
                0.0,
                False,
                {
                    "reason": "response did not match the required schema",
                    "error": exc.message,
                    "path": list(exc.absolute_path),
                },
            )
        return Score(1.0, True, {"reason": "valid"})


class RegexMatch:
    """Passes when the item's pattern is found anywhere in the response."""

    id = "regex:v1"

    def score(self, response: str, item: DatasetItem) -> Score:
        pattern = str(item.expected)
        found = re.search(pattern, response) is not None
        return Score(
            score=1.0 if found else 0.0,
            passed=found,
            detail={"pattern": pattern, "found": found},
        )


_REGISTRY: dict[str, Scorer] = {
    "exact_match": ExactMatch(),
    "json_schema_valid": JsonSchemaValid(),
    "regex": RegexMatch(),
}


def get(name: str) -> Scorer:
    """Look up a scorer by its short name (``exact_match``, not ``exact_match:v1``)."""
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(
            f"unknown scorer {name!r}; available: {', '.join(sorted(_REGISTRY))}"
        ) from None


def available() -> list[str]:
    return sorted(_REGISTRY)
