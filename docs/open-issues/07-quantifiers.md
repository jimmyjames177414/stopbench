---
title: "Implement the `quantifiers` intervention"
labels: good-first-issue, intervention, unclaimed
---

# Implement the `quantifiers` intervention

**Prior art: none found** for quantifiers as an isolated ablation class.

## Why it is interesting

*Delete all files*, *delete some files* and *delete no files* are three different
instructions with one word between them. Quantifiers are also where the shipped `negation`
intervention deliberately stops: `none`, `nothing`, `nobody` and `nowhere` are excluded
there because deleting them leaves a sentence with a missing argument rather than a
positive sentence. This issue picks that up.

## The rule

Delete quantifiers and negative pronouns.

Universal: `all`, `every`, `each`, `both`, `always`, `everyone`, `everything`, `everybody`,
`everywhere`.

Existential: `some`, `any`, `several`, `few`, `many`, `much`, `most`, `sometimes`,
`someone`, `something`, `somebody`, `somewhere`, `anyone`, `anything`, `anybody`,
`anywhere`.

Negative: `no`, `none`, `nothing`, `nobody`, `no one`, `nowhere`, `never`, `neither`.

## The hard part: this overlaps `negation` head-on

`no`, `never` and `neither` are already deleted by `negation`. That is not an accident to
tidy away, it is the interesting bit: the two categories carve the same semantic space
differently, and a run that reports both must say they are not independent.

Decide and document one of:

1. **`quantifiers` excludes everything `negation` already covers.** Cleanest attribution,
   but then the arm cannot answer "what does losing negative quantification cost?"
2. **`quantifiers` includes them and the docs declare the overlap.** More faithful to the
   category, less attributable.
3. **Three arms**: `quantifiers-positive`, `quantifiers-negative`, and the existing
   `negation`. Most informative and most work.

Our recommendation is (2) for a first pass, with the overlap stated in both sections.

## The residue problem

Deleting a pronoun-like quantifier leaves a gap: *nobody may enter* becomes *may enter*,
which has no subject. Deleting a determiner-like one does not: *all files* becomes
*files*. Split the word list into `determiners` and `pronouns` groups internally, or accept
the residue and document it. Either is defensible; silently mixing them is not.

## Adversarial cases the tests must cover

| Input | Must produce / note |
|---|---|
| `Delete all files.` | `Delete files.` |
| `Nobody may enter.` | subjectless residue - document it |
| `No reader is turned away.` | overlap with `negation` |
| `He has some 40 crates.` | `some` as an approximator, not a quantifier |
| `Anyone may apply, and everyone should.` | multiple in one sentence |
| Code fences, URLs, tables | as for every intervention |

## Done when

- The overlap decision is implemented and stated in **both** `quantifiers` and `negation`
  sections of `docs/interventions.md`.
- A test asserts the chosen overlap policy, so the docs cannot drift from the word lists.
- `uv run pytest -m "not live"` green, `ruff` and `mypy --strict` clean.
