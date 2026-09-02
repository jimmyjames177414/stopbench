---
title: "Implement the `conjunctions` intervention"
labels: good-first-issue, intervention, unclaimed
---

# Implement the `conjunctions` intervention

**Prior art: none found** for conjunctions as an isolated ablation class.

## Why it is interesting

Conjunctions encode the logical shape of an instruction. *Return the JSON and stop* and
*Return the JSON or stop* are different instructions; delete the conjunction and both
become *Return the JSON stop*. Any model doing something like logical composition should
degrade here, and a model that does not degrade is telling you something about how it
reads a rules list.

This category is also the closest thing in the roadmap to a practical result for agent
authors, whose instruction files are almost entirely conjoined clauses.

## The rule

Delete coordinating and subordinating conjunctions.

Coordinating: `and`, `or`, `but`, `nor`, `yet`, `so`, `for` (as a conjunction).

Subordinating: `although`, `though`, `because`, `since`, `whereas`, `while`, `if`,
`whether`, `once`, `as`, `than`, `that` (as a complementiser).

Correlative pairs: `either ... or`, `neither ... nor`, `both ... and`, `not only ... but
also`.

## Decisions the contributor has to make, and document

- **`if`.** Deleting it destroys conditionality, which is arguably the single most
  load-bearing word in an instruction. Strong argument for including it; strong argument
  for splitting it into its own `conditionals` arm so the effect is attributable. Decide
  and say why. Our suggestion: a separate `conditionals` arm, because burying `if` inside
  a twelve-word conjunction list makes the biggest effect in the category unattributable.
- **`for` and `as`.** Overwhelmingly prepositions, occasionally conjunctions. Without a
  tagger you cannot separate them. Suggested treatment: exclude both from this list and
  document the exclusion, since a false positive here is a preposition deletion wearing
  the wrong label.
- **`that`.** Complementiser, relative pronoun, or determiner. The `pronouns` intervention
  already excludes it for exactly this reason. If you include it here, the two exclusions
  must be reconciled in the docs.
- **Overlap with `negation` (`nor`) and `temporal` (`while`, `since`, `once`).** Declare it.
- **Correlative pairs.** Deleting only one half of `neither ... nor` leaves a stranded
  correlative. Handle the pair as a phrase or state that you do not.

## Adversarial cases the tests must cover

| Input | Note |
|---|---|
| `Return the JSON and stop.` | the motivating case |
| `Neither staff nor visitors may enter.` | correlative pair |
| `He waited for an hour, for the train was late.` | `for` both ways in one sentence |
| `She said that the file that he sent was late.` | complementiser vs relative |
| `If the passage is silent, answer no.` | conditionality |
| Code fences, URLs, tables | as for every intervention |

## Done when

- The intervention exists and every decision above is written down in
  `docs/interventions.md`, including the ones you decided *not* to take.
- Overlaps with `negation`, `temporal` and `pronouns` are declared in all the affected
  sections, not just this one.
- `uv run pytest -m "not live"` green, `ruff` and `mypy --strict` clean.
