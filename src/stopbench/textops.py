"""Low-level text surgery shared by every intervention.

Three jobs, all of them boring and all of them the place where prompt-ablation
tooling usually goes wrong:

1. **Protection.** Fenced code blocks, inline code, URLs and email addresses are
   masked out before any rule runs, and restored afterwards. An intervention must
   never rewrite the inside of a code fence.
2. **Word-level edits.** Rules operate on a token stream (word / gap), never on raw
   regex substitution, so a rule can drop ``the`` without also mangling ``there``,
   and so we always know whether the word we dropped started a sentence.
3. **Repair.** After a removal the surrounding whitespace and punctuation are put
   back into a sane state, and a sentence whose capitalised first word was removed
   gets its new first word capitalised.

Nothing here knows what a "negation" or an "article" is; that lives in
``stopbench.interventions``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Mode = Literal["delete", "mask"]

#: What a masked-out word is replaced with under ``--mode mask``. Chosen so that it
#: contains no word characters and therefore can never be matched by a word rule on a
#: second pass (this is load-bearing for idempotency).
MASK_TOKEN = "___"

# Private-use codepoints. They cannot appear in ordinary prompt text and contain no
# word characters, so a protected span is invisible to every word rule.
_SENTINEL_OPEN = ""
_SENTINEL_CLOSE = ""

_PLACEHOLDER_RE = re.compile(f"{_SENTINEL_OPEN}(\\d+){_SENTINEL_CLOSE}")

# Order matters: a terminated fence must win over the unterminated fallback, and both
# must win over inline code (``` would otherwise be read as three empty inline spans).
_PROTECT_RE = re.compile(
    r"(?ms)"
    r"(?P<fenced>^[ \t]*(?P<fence>```+|~~~+)[^\n]*\n.*?^[ \t]*(?P=fence)[ \t]*$)"
    r"|(?P<unterminated>^[ \t]*(?:```+|~~~+)[^\n]*\n.*\Z)"
    r"|(?P<inline>`[^`\n]*`)"
    r"|(?P<angle_url><https?://[^>\s]*>)"
    r"|(?P<url>https?://\S+|www\.[^\s]+)"
    r"|(?P<email>[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})"
)

# A "word" is a run of letters, optionally joined by apostrophes so that ``don't``,
# ``it's`` and ``o'clock`` are single tokens rather than three. Digits touching a letter
# belong to the word, so the ``A`` of ``A1`` is not mistaken for an article.
_WORD_RE = re.compile(r"[0-9]*[A-Za-z][A-Za-z0-9]*(?:['’][A-Za-z]+)*")

_HORIZONTAL_WS_RE = re.compile(r"[ \t]+")

# Rough token estimate. Deliberately NOT a model tokenizer: it is stable across
# providers and versions, which is what a reported token delta needs. Documented as an
# approximation everywhere it is surfaced.
_ESTIMATE_RE = re.compile(r"\w+|[^\w\s]")


def estimate_tokens(text: str) -> int:
    """Provider-independent token estimate (words + punctuation marks).

    This is an approximation, not a tokenizer. It exists so that the token delta of an
    intervention is comparable across runs and providers.
    """
    return len(_ESTIMATE_RE.findall(text))


def protect(text: str) -> tuple[str, list[str]]:
    """Replace never-touch spans with opaque placeholders.

    Returns the masked text and the list of original spans, positionally indexed.
    """
    spans: list[str] = []

    def _swap(match: re.Match[str]) -> str:
        spans.append(match.group(0))
        return f"{_SENTINEL_OPEN}{len(spans) - 1}{_SENTINEL_CLOSE}"

    return _PROTECT_RE.sub(_swap, text), spans


def restore(text: str, spans: list[str]) -> str:
    """Inverse of :func:`protect`."""

    def _swap(match: re.Match[str]) -> str:
        return spans[int(match.group(1))]

    return _PLACEHOLDER_RE.sub(_swap, text)


@dataclass(frozen=True)
class Token:
    """One lexical unit: either a word, or the gap (punctuation/space) between words."""

    text: str
    is_word: bool


def tokenize(text: str) -> list[Token]:
    """Split text into an alternating-ish stream of word and gap tokens.

    Concatenating every ``token.text`` reproduces the input exactly.
    """
    tokens: list[Token] = []
    cursor = 0
    for match in _WORD_RE.finditer(text):
        if match.start() > cursor:
            tokens.append(Token(text[cursor : match.start()], is_word=False))
        tokens.append(Token(match.group(0), is_word=True))
        cursor = match.end()
    if cursor < len(text):
        tokens.append(Token(text[cursor:], is_word=False))
    return tokens


def normalize_word(word: str) -> str:
    """Lowercase and fold the typographic apostrophe, for word-list lookups."""
    return word.lower().replace("’", "'")


def match_case(original: str, replacement: str) -> str:
    """Give ``replacement`` the capitalisation shape of ``original``."""
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def is_acronym(word: str) -> bool:
    """True for multi-character all-caps tokens such as ``IT``, ``US``, ``NASA``.

    Word rules skip these. Without it, removing pronouns would turn "the IT
    department" into "the department", which is a different sentence.
    """
    return len(word) > 1 and word.isupper()


_SENTENCE_END_RE = re.compile(r"[.!?]['\"’”)\]]*$")


def _starts_sentence(tokens: list[Token], index: int) -> bool:
    """Is the word at ``index`` the first word of a sentence?"""
    for j in range(index - 1, -1, -1):
        token = tokens[j]
        if token.is_word:
            return False
        text = token.text
        if "\n" in text:
            # Only what follows the last newline can precede the word on its own line.
            tail = text.rsplit("\n", 1)[1].strip()
            if not tail:
                return True
            return bool(_SENTENCE_END_RE.search(tail)) or tail.endswith((">", "-", "*"))
        stripped = text.strip()
        if not stripped:
            continue
        return bool(_SENTENCE_END_RE.search(stripped)) or stripped.endswith((">", "-", "*"))
    return True


@dataclass
class EditPlan:
    """Per-word decisions produced by a rule, indexed by position in the word list."""

    drop: set[int]
    replace: dict[int, str]


def apply_plan(tokens: list[Token], plan: EditPlan, mode: Mode = "delete") -> str:
    """Render a token stream with the plan applied, repairing the wreckage.

    Dropping a word also consumes one adjacent horizontal-whitespace gap so that
    ``the cat`` becomes ``cat`` and not `` cat``, and a dropped sentence-initial
    capitalised word promotes the capital onto the next surviving word.
    """
    word_index = -1
    parts: list[str] = []
    pending_capital = False
    swallow_gap = False

    for position, token in enumerate(tokens):
        if not token.is_word:
            if swallow_gap and _HORIZONTAL_WS_RE.fullmatch(token.text):
                swallow_gap = False
                continue
            swallow_gap = False
            parts.append(token.text)
            continue

        swallow_gap = False
        word_index += 1

        if word_index in plan.replace:
            text = match_case(token.text, plan.replace[word_index])
            if pending_capital:
                text = text[:1].upper() + text[1:]
            pending_capital = False
            parts.append(text)
            continue

        if word_index not in plan.drop:
            text = token.text
            if pending_capital and text[:1].islower():
                text = text[:1].upper() + text[1:]
            pending_capital = False
            parts.append(text)
            continue

        # Dropped.
        if mode == "mask":
            parts.append(MASK_TOKEN)
            continue

        if token.text[:1].isupper() and _starts_sentence(tokens, position):
            pending_capital = True

        following = tokens[position + 1] if position + 1 < len(tokens) else None
        if (
            following is not None
            and not following.is_word
            and _HORIZONTAL_WS_RE.fullmatch(following.text)
        ):
            swallow_gap = True
        elif parts and _HORIZONTAL_WS_RE.fullmatch(parts[-1]):
            parts.pop()

    return repair("".join(parts))


_REPAIRS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Collapse runs of horizontal whitespace left behind by a removal.
    (re.compile(r"[ \t]{2,}"), " "),
    # No space before closing punctuation.
    (re.compile(r"[ \t]+([,.;:!?%)\]}])"), r"\1"),
    # No space after opening punctuation.
    (re.compile(r"([(\[{])[ \t]+"), r"\1"),
    # Two commas with nothing between them means we removed what was between them.
    (re.compile(r",(?:[ \t]*,)+"), ","),
    # A clause that now starts with a comma: ``, but`` at a sentence start.
    (re.compile(r"(?m)^[ \t]*,[ \t]*"), ""),
    # A clause boundary followed by an orphan comma, left over from a removal.
    (re.compile(r"([.!?;:])[ \t]*,"), r"\1"),
    # Trailing horizontal whitespace on any line.
    (re.compile(r"(?m)[ \t]+$"), ""),
    # Three or more blank lines collapse to one blank line.
    (re.compile(r"\n{3,}"), "\n\n"),
)


def repair(text: str) -> str:
    """Normalise whitespace and punctuation after words have been removed.

    Idempotent by construction: every rule is a normalisation, so running repair on
    already-repaired text is a no-op.
    """
    for pattern, replacement in _REPAIRS:
        text = pattern.sub(replacement, text)
    return text


def split_sentences(line: str) -> list[str]:
    """Split one line into sentence-ish units, keeping the trailing whitespace.

    Used only by the sentence-level interventions. Concatenating the result
    reproduces the input line.
    """
    if not line.strip():
        return [line] if line else []
    units: list[str] = []
    start = 0
    for match in re.finditer(r"[.!?]['\"’”)\]]*(?:[ \t]+|$)", line):
        units.append(line[start : match.end()])
        start = match.end()
    if start < len(line):
        units.append(line[start:])
    return units
