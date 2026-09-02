---
title: "Implement the `prepositions` intervention"
labels: good-first-issue, intervention, unclaimed
---

# Implement the `prepositions` intervention

**Prior art: none found.** Prepositions are swallowed by every classical stopword list and
have never, as far as we could find, been ablated as an isolated class. This is one of the
genuinely unclaimed categories, and a result here would be a real contribution rather than
a replication.

## Why it is interesting

Prepositions carry relational structure that a bag of content words cannot recover. *The
key under the mat* and *the mat under the key* differ only in word order once the
preposition is gone; *send the invoice to the customer from the supplier* becomes
ambiguous the moment `to` and `from` disappear. If a model is doing anything relational,
this is where it should show.

## The rule

Delete simple prepositions and multi-word prepositional phrases.

Words to start from:

    about, above, across, after, against, along, among, around, at, before, behind,
    below, beneath, beside, between, beyond, by, down, during, for, from, in, inside,
    into, near, of, off, on, onto, opposite, out, outside, over, past, through,
    throughout, to, toward, towards, under, underneath, until, up, upon, with, within,
    without

Phrases to start from:

    according to, ahead of, because of, close to, due to, in front of, instead of,
    next to, on top of, out of, prior to, regardless of, thanks to

## Decisions the contributor has to make, and document

- **Overlap with `temporal`.** `after`, `before`, `during`, `until` are in both lists.
  Overlapping arms are not independent and a run reporting both must say so. Decide
  whether `prepositions` excludes them and document the choice either way.
- **Overlap with `negation`.** `without` is in both. Same decision.
- **Phrasal verbs.** *Look up the number*, *turn off the light*, *give up*. The particle
  is not a preposition, and deleting it changes the verb's meaning entirely. A
  part-of-speech tagger would fix this and would also be the repository's first heavy
  dependency. Our suggestion: do not add a tagger; ship a `keep_phrases` list of common
  phrasal verbs and state the residual false-positive rate honestly. The word list is data
  and anyone can extend it.
- **`to` before an infinitive.** *Return to the desk* versus *asked to return*. Same
  problem, same suggested treatment: a documented false positive rather than a tagger.

That last pair of decisions is the substance of this issue. Getting them written down
clearly matters more than getting them perfect.

## Adversarial cases the tests must cover

| Input | Note |
|---|---|
| `Look up the number and turn off the light.` | phrasal verbs |
| `He asked to return to the desk.` | infinitival `to` vs prepositional `to` |
| `Delete it without a backup.` | overlap with `negation` |
| `Prior to lunch, before the meeting.` | overlap with `temporal` |
| `The key under the mat.` | the motivating case |
| Code fences, URLs, tables, contractions | as for every intervention |

## Done when

- The intervention exists, with its overlaps declared in `docs/interventions.md`.
- A test asserts the phrasal-verb `keep_phrases` list actually protects the cases it names.
- `uv run pytest -m "not live"` green, `ruff` and `mypy --strict` clean.
