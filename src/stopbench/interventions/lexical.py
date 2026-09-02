"""Word- and phrase-level interventions, driven by editable YAML word lists.

The word lists live in ``data/*.yaml`` next to this module *on purpose*: adding a
missing preposition should be a data change a linguist can make, not a code change.

Matching order at each word position, longest match first:

1. ``keep_phrases`` - a phrase that must survive (``the Hague``).
2. ``phrases``      - a multi-word marker to delete (``other than``).
3. ``replacements`` - a token rewritten rather than deleted (``don't`` -> ``do``).
4. ``words``        - a single word to delete.

Phrase matching only crosses whitespace, so ``other. Than`` is never treated as
``other than``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

import yaml

from stopbench.interventions.base import Intervention
from stopbench.textops import (
    EditPlan,
    Mode,
    Token,
    apply_plan,
    is_acronym,
    normalize_word,
    tokenize,
)

_DATA_PACKAGE = "stopbench.interventions.data"


@dataclass(frozen=True)
class LexicalRule:
    """The data half of a lexical intervention."""

    words: frozenset[str] = frozenset()
    phrases: tuple[tuple[str, ...], ...] = ()
    replacements: dict[str, str] = field(default_factory=dict)
    keep_phrases: tuple[tuple[str, ...], ...] = ()
    skip_acronyms: bool = False


class LexicalIntervention(Intervention):
    """An intervention defined entirely by a :class:`LexicalRule`."""

    def __init__(
        self,
        *,
        id: str,
        description: str,
        selector: dict[str, Any],
        rule: LexicalRule,
        kind: str = "remove",
        replication_target: float | None = None,
        replication_target_source: str | None = None,
    ) -> None:
        self.id = id
        self.description = description
        self.selector = selector
        self.rule = rule
        self.kind = kind
        self.supports_mask = True
        self.replication_target = replication_target
        self.replication_target_source = replication_target_source

    def _transform(self, text: str, mode: Mode) -> str:
        tokens = tokenize(text)
        plan = self._plan(tokens)
        if not plan.drop and not plan.replace:
            return text
        return apply_plan(tokens, plan, mode=mode)

    def _plan(self, tokens: list[Token]) -> EditPlan:
        positions = [index for index, token in enumerate(tokens) if token.is_word]
        words = [normalize_word(tokens[index].text) for index in positions]
        drop: set[int] = set()
        replace: dict[int, str] = {}

        cursor = 0
        while cursor < len(words):
            kept = self._match(self.rule.keep_phrases, words, positions, tokens, cursor)
            if kept:
                cursor += kept
                continue

            dropped = self._match(self.rule.phrases, words, positions, tokens, cursor)
            if dropped:
                drop.update(range(cursor, cursor + dropped))
                cursor += dropped
                continue

            word = words[cursor]
            if self.rule.skip_acronyms and is_acronym(tokens[positions[cursor]].text):
                cursor += 1
                continue
            if word in self.rule.replacements:
                replace[cursor] = self.rule.replacements[word]
            elif word in self.rule.words:
                drop.add(cursor)
            cursor += 1

        return EditPlan(drop=drop, replace=replace)

    @staticmethod
    def _match(
        phrases: tuple[tuple[str, ...], ...],
        words: list[str],
        positions: list[int],
        tokens: list[Token],
        cursor: int,
    ) -> int:
        """Length in words of the longest phrase matching at ``cursor``, else 0."""
        best = 0
        for phrase in phrases:
            span = len(phrase)
            if span <= best or cursor + span > len(words):
                continue
            if tuple(words[cursor : cursor + span]) != phrase:
                continue
            if all(
                _gap_is_whitespace(
                    tokens, positions[cursor + offset], positions[cursor + offset + 1]
                )
                for offset in range(span - 1)
            ):
                best = span
        return best


def _gap_is_whitespace(tokens: list[Token], left: int, right: int) -> bool:
    """True when only whitespace separates two word tokens."""
    return all(not tokens[index].text.strip() for index in range(left + 1, right))


def _check_strings(values: list[Any] | None, *, field_name: str, source: str) -> list[str]:
    """Fail loudly on the YAML 1.1 boolean trap.

    An unquoted ``no``, ``yes``, ``on`` or ``off`` in a word list is parsed as a boolean,
    which would otherwise silently drop that word from the vocabulary. Silently losing a
    negation marker from the negation list is exactly the kind of bug that makes a
    benchmark report a wrong number, so this raises instead.
    """
    if not values:
        return []
    for value in values:
        if not isinstance(value, str):
            raise ValueError(
                f"{source}: {field_name} contains a non-string entry {value!r}. "
                "YAML reads bare no/yes/on/off/true/false as booleans - quote the word."
            )
    return [str(value) for value in values]


def _phrase_tuples(raw: list[str]) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(normalize_word(word) for word in phrase.split()) for phrase in raw)


def load_lexical(name: str) -> LexicalIntervention:
    """Build a lexical intervention from ``data/<name>.yaml``."""
    text = resources.files(_DATA_PACKAGE).joinpath(f"{name}.yaml").read_text(encoding="utf-8")
    spec: dict[str, Any] = yaml.safe_load(text)
    source = f"{name}.yaml"
    replacements = spec.get("replacements") or {}
    _check_strings(list(replacements), field_name="replacements", source=source)
    _check_strings(list(replacements.values()), field_name="replacements", source=source)
    rule = LexicalRule(
        words=frozenset(
            normalize_word(word)
            for word in _check_strings(spec.get("words"), field_name="words", source=source)
        ),
        phrases=_phrase_tuples(
            _check_strings(spec.get("phrases"), field_name="phrases", source=source)
        ),
        replacements={normalize_word(key): value for key, value in replacements.items()},
        keep_phrases=_phrase_tuples(
            _check_strings(spec.get("keep_phrases"), field_name="keep_phrases", source=source)
        ),
        skip_acronyms=bool(spec.get("skip_acronyms", False)),
    )
    return LexicalIntervention(
        id=str(spec["id"]),
        description=str(spec["description"]).strip(),
        selector=dict(spec["selector"]),
        rule=rule,
        kind=str(spec.get("kind", "remove")),
        # Declared in accuracy points in the YAML; carried in score units internally.
        replication_target=(
            float(spec["replication_target_pp"]) / 100.0
            if spec.get("replication_target_pp") is not None
            else None
        ),
        replication_target_source=(
            str(spec["replication_target_source"]).strip()
            if spec.get("replication_target_source")
            else None
        ),
    )


def word_list_digest(name: str) -> str:
    """Stable digest of a word list, so a run can prove which vocabulary it used."""
    text = resources.files(_DATA_PACKAGE).joinpath(f"{name}.yaml").read_text(encoding="utf-8")
    spec = yaml.safe_load(text)
    canonical = json.dumps(spec, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
