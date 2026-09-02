---
title: "Implement the `modals` intervention"
labels: good-first-issue, intervention
---

# Implement the `modals` intervention

**Prior art: partly.** Modal strength in instructions (*must* vs *should* vs *may*) is
studied in the prompt-engineering and RLHF-behaviour literature. Deleting the modal
entirely, rather than swapping it for a weaker one, is the version nobody has isolated.

## The rule

Delete modal auxiliaries and their negated contractions, leaving the main verb.

Words to start from:

    must, should, shall, may, might, can, could, would, will, ought

Contractions to rewrite rather than delete:

    mustn't, shouldn't, shan't, mightn't, can't, couldn't, wouldn't, won't, oughtn't

## The hard part: what happens to the verb

English modals are followed by a bare infinitive. Deleting the modal leaves an
untensed verb:

- *You must return the object* becomes *You return the object* - grammatical, meaning
  shifted from obligation to statement. Acceptable.
- *It could be a string* becomes *It be a string* - **ungrammatical**.

You have three options and must pick one explicitly:

1. **Delete only.** Accept the ungrammatical residue and document it. Simplest, most
   faithful to "deletion", and consistent with the rest of the repository.
2. **Delete and repair `be`.** `could be` becomes `is`. Requires agreement handling and
   is no longer purely a deletion.
3. **Two variants**, `modals` and `modals-repaired`, measured separately. Most
   informative, most work, and arguably the most interesting result in this issue: the
   difference between them is the cost of ungrammaticality as distinct from the cost of
   losing modality.

Our recommendation is (1) for a first pass, with (3) noted as a follow-up.

## Overlap to declare

`can't`, `won't`, `couldn't` and friends are also handled by the shipped `negation`
intervention. Two arms that both touch the same tokens are not independent, and a run that
reports both must say so. Add a note to `docs/interventions.md` and consider whether
`modals` should skip the negated forms and leave them to `negation`.

## Adversarial cases the tests must cover

| Input | Note |
|---|---|
| `You must not go.` | interaction with `negation` |
| `The can was open.` | `can` as a noun - a false positive; document it |
| `May the report be filed?` | `May` as a month vs a modal |
| `It could be a string.` | the ungrammatical residue |

## Done when

- The chosen option is implemented, tested, and argued for in `docs/interventions.md`.
- The overlap with `negation` is documented in both categories' sections.
- `uv run pytest -m "not live"` green, `ruff` and `mypy --strict` clean.
