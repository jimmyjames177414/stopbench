# Provenance: `instruct-format/v1`

## What this is

100 self-authored structured-output items. Each item gives a required JSON shape, a short
note containing the data, and a JSON Schema the response must satisfy. Scoring is
deterministic: the response either is a JSON object matching the schema, or it is not.

This is the task family `NOVELTY.md` argues is unclaimed: every published function-word
deletion result is on knowledge QA (MMLU, BABILong, LongBench) or classification. Nobody
has published one for structured output, which is the one task family with an unambiguous
machine verifier.

## Who wrote it, when, and how

- **Written for this repository** in September 2026, by the StopBench maintainer, with an
  AI coding assistant used as a drafting tool under human direction.
- **Nothing was copied** from any existing benchmark or licensed dataset.
- Every organisation, place and number is invented.

## Contamination statement, honestly

Identical in substance to `qa-boolean/v1`: we can state when the items were written, and
we cannot prove they are absent from any training set. Once this repository is public the
items are public, and a `v2` with fresh items is the honest response to that, not a
stronger claim about `v1`. The AI-assisted drafting caveat applies here too.

## Design

| Property | Count |
|---|---|
| Items | 100 |
| 2-key objects | 45 |
| 3-key objects | 48 |
| 4-key objects | 7 |
| Items containing an array field | 19 |
| Items using camelCase keys | 12 |

Every item has **exactly one integer field constrained by `const`**, and that constant is
the first integer appearing in the note. This is the one content check in an otherwise
purely structural task: without it, a model could satisfy the schema while ignoring the
note entirely, and the context-side arm would be measuring nothing at all. It is still a
weak content check, and the README says so.

Instructions are composed from a per-item key specification plus one of **four** shared
frames in `instructions.json`. Each frame contains, on purpose:

- articles (`the`, `a`),
- a negation marker attached to the code-fence rule (`Do not wrap...`, `Never surround...`),
- a pronoun (`your`, `you`),
- a temporal word (`before`, `then`),
- an exception phrase (`other than`, `apart from`),
- and one sentence that restates an earlier one closely enough for the
  `semantic-redundancy` intervention to remove it.

The frame pool being only four is a limitation, listed in the README.

## What this task does and does not measure

It measures **format-instruction compliance plus one content fact**. It does not measure
open-ended generation quality, reasoning, or factual accuracy beyond that single integer.

The scorer is strict about the code fence: a response that returns perfect JSON inside
```` ```json ```` scores zero, because every instruction says not to fence it. That is a
scorer choice, made so that following the format instruction is measurable rather than
silently repaired, and it is stated in `docs/interventions.md`, in the README's
limitations, and in the scorer's own docstring.

## Labels

- `n_keys` - number of required keys.
- `shape` - `flat-object`, `with-array`, or `camel-keys`. For slicing only.

## Licence

`CC0-1.0` (see `LICENSE` in this directory).
