"""Sentence-level intervention: delete restated instructions.

Motivation: agent instruction files and system prompts accumulate the same rule stated
three ways ("Return only JSON." / "Do not add prose." / "Output nothing but the JSON
object."). Nobody has measured what that repetition is worth. This intervention deletes
the restatements and keeps the first statement of each idea.

"Restatement" is defined mechanically, with no model in the loop: two units are
considered the same idea when the Jaccard overlap of their content words (everything
except a small closed-class stoplist) reaches ``threshold``, and both units have at
least ``min_content_words`` content words. Short units such as "Yes." are never
compared, because overlap is meaningless for them.

Comparison is always against units already *kept*, never against deleted ones, which is
what makes the operation idempotent: a second pass finds no new near-duplicates.
"""

from __future__ import annotations

import re
from importlib import resources
from typing import Any

import yaml

from stopbench.interventions.base import Intervention
from stopbench.textops import Mode, normalize_word, split_sentences

_DATA_PACKAGE = "stopbench.interventions.data"
_WORD_RE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
_BULLET_RE = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)")


class SemanticRedundancy(Intervention):
    """Delete later restatements of an idea already stated earlier in the same text."""

    id = "semantic-redundancy"
    kind = "remove"
    description = (
        "Delete a sentence when an earlier surviving sentence in the same text already "
        "says the same thing, measured by content-word overlap."
    )
    supports_mask = False

    def __init__(
        self,
        *,
        threshold: float,
        min_content_words: int,
        stopwords: frozenset[str],
    ) -> None:
        self.threshold = threshold
        self.min_content_words = min_content_words
        self.stopwords = stopwords
        self.selector = {
            "type": "sentence_similarity",
            "value": f"jaccard>={threshold:g}",
        }

    def content_words(self, unit: str) -> frozenset[str]:
        """Lowercased non-stopword words of a unit."""
        return frozenset(
            word
            for word in (normalize_word(match.group(0)) for match in _WORD_RE.finditer(unit))
            if word not in self.stopwords
        )

    def _transform(self, text: str, mode: Mode) -> str:
        kept_signatures: list[frozenset[str]] = []
        output_lines: list[str] = []

        for line in text.split("\n"):
            bullet = _BULLET_RE.match(line)
            prefix = bullet.group(1) if bullet else ""
            body = line[len(prefix) :]
            units = split_sentences(body)
            surviving: list[str] = []

            for unit in units:
                signature = self.content_words(unit)
                if len(signature) < self.min_content_words:
                    surviving.append(unit)
                    continue
                if any(
                    _jaccard(signature, seen) >= self.threshold
                    for seen in kept_signatures
                    if len(seen) >= self.min_content_words
                ):
                    continue
                kept_signatures.append(signature)
                surviving.append(unit)

            if not surviving and body.strip():
                # Every sentence on this line was a restatement: drop the whole line
                # rather than leaving an orphan bullet marker behind.
                continue
            rebuilt_line = prefix + "".join(surviving)
            output_lines.append(
                rebuilt_line.rstrip() if len(surviving) != len(units) else rebuilt_line
            )

        rebuilt = "\n".join(output_lines)
        return re.sub(r"\n{3,}", "\n\n", rebuilt)


def _jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def load_redundancy() -> SemanticRedundancy:
    """Build the intervention from ``data/semantic-redundancy.yaml``."""
    text = (
        resources.files(_DATA_PACKAGE)
        .joinpath("semantic-redundancy.yaml")
        .read_text(encoding="utf-8")
    )
    spec: dict[str, Any] = yaml.safe_load(text)
    intervention = SemanticRedundancy(
        threshold=float(spec["threshold"]),
        min_content_words=int(spec["min_content_words"]),
        stopwords=frozenset(normalize_word(word) for word in spec["stopwords"]),
    )
    intervention.description = str(spec["description"]).strip()
    return intervention
