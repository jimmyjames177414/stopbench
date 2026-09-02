---
title: "Implement the `case-and-whitespace` intervention"
labels: good-first-issue, intervention
---

# Implement the `case-and-whitespace` intervention

**Prior art: partly.** FormatSpread and the prompt-format-sensitivity literature cover
separators, casing and layout as *format* variables. Treating them as a deletion arm
alongside lexical categories, with the same statistics and the same instruction/context
split, is what is new here - and it is a modest kind of new. Say so.

## Why it belongs in this repository

Every other intervention removes *words*. This one removes *presentation*: the capital
letters, the line breaks, the indentation, the blank lines between sections. It is the
control that answers "is the model reading the text, or the shape of the text?", and
without it a reader can reasonably ask whether the lexical effects are really layout
effects in disguise.

It is also the cheapest arm in the roadmap to implement, which is why it is here rather
than in the "bigger pieces" list.

## The rule

Three sub-modes. Ship them as three separate ids rather than one, because collapsing them
makes any effect unattributable:

1. **`lowercase`** - lowercase every character outside a protected span.
2. **`whitespace-flatten`** - collapse every run of whitespace, including newlines, to a
   single space. Bullets, numbered lists and paragraph breaks all disappear.
3. **`case-and-whitespace`** - both.

## The hard part: protection matters more here than anywhere else

Lowercasing a fenced code block breaks the code. Flattening whitespace inside one destroys
it entirely. The shared protection layer already masks fences, inline code, URLs and email
addresses, and the parametrised test suite checks it - but this is the intervention where a
protection failure produces a catastrophically wrong number rather than a slightly odd
sentence, so add explicit assertions of your own:

- a fenced block survives byte-for-byte through `whitespace-flatten`,
- a URL's case survives `lowercase` (many are case-sensitive),
- a Markdown table survives `lowercase` and is *expected to be destroyed* by
  `whitespace-flatten` - assert the destruction deliberately rather than letting it
  surprise someone.

## Interaction with the repair layer

`textops.repair` promotes a capital onto the next surviving word when a sentence-initial
word is deleted. Under `lowercase` that behaviour is wrong: there is nothing to promote,
and running the repair would partially undo the intervention. Check what happens and, if
needed, add a flag to skip capitalisation repair. This is the one place in the codebase
where the shared repair is not obviously correct, and finding out is part of the issue.

## Idempotency

All three sub-modes are naturally idempotent, which makes them a good first contribution.
The parametrised suite will check it anyway.

## Adversarial cases the tests must cover

| Input | Note |
|---|---|
| ` ```py\nIf X:\n    return "The"\n``` ` | fence untouched by all three modes |
| `See https://Example.com/A/B` | URL case preserved under `lowercase` |
| `\| The cat \| An owl \|` | table survives `lowercase`, destroyed by flatten (assert both) |
| `The Hague and the IT department` | proper nouns and acronyms are lowercased - that is the point, document it |
| `- one\n- two\n\n- three` | list structure gone under flatten |

## Done when

- Three ids exist, registered, each with its own docs section.
- The capitalisation-repair interaction is investigated and the finding written down, even
  if the answer is "no change needed".
- `uv run pytest -m "not live"` green, `ruff` and `mypy --strict` clean.
