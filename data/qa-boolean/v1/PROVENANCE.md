# Provenance: `qa-boolean/v1`

## What this is

150 self-authored yes/no reading-comprehension items. Each item is a two-or-three
sentence passage about an invented place or organisation, a question about it, and the
one-word answer.

## Who wrote it, when, and how

- **Written for this repository** in September 2026, by the StopBench maintainer, with an
  AI coding assistant used as a drafting tool under human direction.
- **Nothing was copied.** No item, passage, question or answer is taken from MMLU,
  BoolQ, BABILong, LongBench, C-BOD, PromptBench, or any other benchmark, corpus or
  licensed dataset. Reusing an existing benchmark would import both a licence question
  and a contamination question, and this benchmark can afford neither.
- **Every place, organisation and person named is invented.** Any resemblance to a real
  library, ferry, quarry or brass band is accidental.
- The passages were written in British English in a deliberately flat, factual register,
  because the measurement is about function words and not about style.

## Contamination statement, honestly

We can state when these items were written. We **cannot** prove they are absent from any
model's training data, and we do not claim to.

Two things are true and both matter:

1. The items did not exist publicly before September 2026, so a model trained before then
   cannot have seen them.
2. Once this repository is public, these items are on the internet, and every model
   trained afterwards may have them. A benchmark's freshness has a half-life. When the
   numbers on `v1` start looking implausibly good, the honest response is a `v2` with new
   items, not a louder claim about `v1`.

There is a third caveat that is easy to skip and should not be: the items were drafted
with AI assistance. That means their phrasing may sit closer to model-typical English than
human-written prose would, which could make them slightly *easier* than a human-authored
set. We have not measured that, and it is a real limitation of this dataset rather than a
hypothetical one.

## Design, and what it is designed to expose

| Property | Count | Why |
|---|---|---|
| Items | 150 | Small. See the MDE in any report before reading an effect. |
| `negation_bearing: true` | 75 | The passage contains a marker the `negation` intervention deletes. |
| `negation_bearing: false` | 75 | Control mass: the `negation` arm is a no-op on these. |
| Expected `yes` | 75 | Balanced, so a constant answer scores 50%. |
| Expected `no` | 75 | |
| `exception_bearing: true` | 11 | Passages whose answer turns on `except`, `unless`, `other than`, `apart from`. |

The cross-tabulation is deliberate:

|  | expected `no` | expected `yes` |
|---|---|---|
| negation-bearing | 55 | 20 |
| not negation-bearing | 20 | 55 |

A system that simply answers `no` whenever it sees a negation marker scores 73.3%, not
100%. That 20/20 off-diagonal is there so the dataset cannot be solved by marker-spotting,
and so that removing negation does not merely flip a label but genuinely destroys
information for some items and not others.

Instructions are drawn from a pool of **five** variants held in `instructions.json`, each
of which deliberately contains material for all six shipped interventions: articles, a
negation marker, a pronoun, a temporal word, an exception phrase, and one sentence that
restates another. Without that, the instruction-side arm would be vacuous for some
categories. The pool being only five is a real limitation and is listed in the README:
instruction-side variance is measured across items, but over a small set of distinct
instruction texts.

## Labels

- `negation_bearing` - the **context** contains at least one marker that
  `stopbench.interventions.negation` deletes. Asserted by `tests/test_datasets.py`, not
  taken on trust.
- `exception_bearing` - the context or the question contains an exception marker.
- `domain` - coarse topic label, for slicing. Not used by any scorer.

## Licence

`CC0-1.0` (see `LICENSE` in this directory). The code in this repository is Apache-2.0;
the data is public domain so that anyone can copy items into a derivative benchmark
without a licence conversation.
