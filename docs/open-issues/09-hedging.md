---
title: "Implement the `hedging` intervention"
labels: good-first-issue, intervention, unclaimed
---

# Implement the `hedging` intervention

**Prior art: none found** for hedges as an isolated prompt-ablation class. Hedging and
epistemic markers are studied in the calibration and uncertainty-expression literature -
usually in model *output*, occasionally in prompts as a style variable. Deleting them from
the input and measuring task accuracy is not something we could find.

## Why it is interesting

Two directions, and both are worth a run:

1. **Hedges in the context.** *The train is probably late* versus *the train is late*.
   A reader that ignores the hedge answers the same question differently from one that
   respects it. Our `qa-boolean` task is exactly the shape that would expose this.
2. **Hedges in the instruction.** *You should probably return JSON* versus *return JSON*.
   Whether a hedged instruction is followed less reliably is a question agent authors ask
   constantly and nobody has measured cleanly.

The instruction-side and context-side split that StopBench already does makes this the
category where that split most obviously earns its keep.

## The rule

Delete hedges and epistemic markers.

Adverbial: `probably`, `possibly`, `perhaps`, `maybe`, `likely`, `unlikely`, `apparently`,
`arguably`, `presumably`, `roughly`, `approximately`, `about` (as an approximator),
`around` (as an approximator), `somewhat`, `fairly`, `rather`, `quite`, `generally`,
`typically`, `usually`, `often`, `sometimes`, `mostly`.

Phrasal: `it seems`, `it appears`, `i think`, `i believe`, `as far as we know`, `to the
best of my knowledge`, `more or less`, `or so`, `in general`, `for the most part`.

## Decisions the contributor has to make, and document

- **`about` and `around`.** Approximators here, prepositions in issue 05. You cannot have
  both without declaring the overlap, and without a tagger you cannot tell *about 40
  crates* from *walked about the yard*. Suggested treatment: include them **only** when
  immediately followed by a number, which is a narrow, checkable rule that
  `LexicalIntervention` cannot currently express - so this issue needs a small extension to
  the matcher, or a new class. Say which you did.
- **`usually` / `often` / `sometimes`.** Frequency adverbs shade into quantifiers (issue
  07) and into temporal language. Triple overlap; declare it.
- **`quite` / `rather`.** British English uses both as intensifiers *and* as diminishers,
  sometimes in the same register. Document the ambiguity; the shipped datasets are written
  in British English, so this is a live problem rather than a theoretical one.
- **`i think` / `i believe`.** Also touched by `pronouns`. Declare it.

## Adversarial cases the tests must cover

| Input | Note |
|---|---|
| `The depot logged about 40 crates.` | approximator before a number - **must** be removed |
| `He walked about the yard.` | preposition - **must not** be removed |
| `It is probably late, and quite likely wrong.` | multiple hedges, one sentence |
| `I think the file is late.` | overlap with `pronouns` |
| `The train usually runs on time.` | frequency adverb |
| Code fences, URLs, tables | as for every intervention |

## The data question

The shipped `instruct-format` notes contain a few approximators (*about twenty pounds*,
*about four hundred metres*) but the `qa-boolean` passages are written flatly and contain
almost none. A hedged variant of the `qa-boolean` items - same facts, hedged phrasing -
would make this category measurable and would be a genuinely valuable dataset contribution
in its own right, because it enables the paired comparison directly.

## Done when

- The approximator-before-a-number rule works and is tested both ways.
- Overlaps with `prepositions`, `quantifiers`, `temporal` and `pronouns` are declared.
- `uv run pytest -m "not live"` green, `ruff` and `mypy --strict` clean.
