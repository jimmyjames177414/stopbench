---
title: "Implement the `stopwords-classical` intervention"
labels: good-first-issue, intervention
---

# Implement the `stopwords-classical` intervention

**Prior art: yes.** LLM-Microscope ([arXiv:2502.15007](https://arxiv.org/abs/2502.15007))
removed stopwords. This arm is here because it is the **baseline the whole project argues
against**, not because it is new.

## Why it matters anyway

The classical stopword list - NLTK's English list, or one of its descendants - contains
`not`, `no`, `nor`, `against`, `until`, `while`, `own`, `same`. A pipeline that "removes
stopwords" therefore deletes negation, exception and temporal semantics in one pass,
without saying so.

Having `stopwords-classical` as its own arm makes that concrete: a run can show the
classical list's effect next to the effect of `negation` alone, on the same items, with an
interval on both. That comparison is the single clearest way to make the project's point,
and it needs this arm to exist.

## The rule

Delete every word in the shipped classical list, wherever it appears as a word, subject to
the four binding rules in `docs/interventions.md`.

## The word list

Ship the NLTK English stopword list **verbatim**, in
`src/stopbench/interventions/data/stopwords-classical.yaml`, and do not curate it. The
point is to measure what people actually do, not an improved version.

Two practical notes:

- NLTK's list is Apache-2.0 licensed as part of NLTK; record its provenance in a comment
  at the top of the YAML file, including which version you took it from and when.
- The list contains `no`, `on`, `off` and `t`. YAML 1.1 reads the first three as booleans.
  Quote them. The loader raises a readable error if you forget, but quoting is the fix.
- The list contains `t` and `s` as fragments of tokenised contractions. Decide whether to
  keep them and say why in the docs section. Our suggestion: keep them, because a faithful
  reproduction is the point, and note the consequence.

## Adversarial cases the tests must cover

| Input | Note |
|---|---|
| `Delete every file except the manifest.` | `except` **is** in some classical lists - show what survives |
| `You must not go without a pass.` | should be gutted; that is the finding |
| `The IT department is not the US office.` | acronyms must survive |
| Contractions, code fences, URLs, tables | as for every intervention |

## Done when

- The arm exists and its docs section explicitly frames it as a baseline, with the
  overlap-with-`negation` point spelled out.
- A test asserts that the classical list contains at least one negation marker, so the
  claim in the README is checked rather than asserted.
- `uv run pytest -m "not live"` green, `ruff` and `mypy --strict` clean.
