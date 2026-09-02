# CXS v0.1 schemas (vendored)

These are a **vendored copy** of the Context Experiment Interchange Spec v0.1. StopBench
does not `pip install` a shared types package, and neither should you.

## Why vendored and not a dependency

A family of repositories that install each other rise and fall together and cannot be
cloned in isolation. A duplicated 200-line schema file is cheaper than a five-way version
knot. Interoperability is therefore a claim about **files**, testable by a conformance
fixture, not a claim about imports.

## Files

| File | What it describes |
|---|---|
| `run-manifest.schema.json` | The reproducibility envelope written once per run |
| `model-descriptor.schema.json` | What was asked, precisely enough to re-run |
| `intervention.schema.json` | A named, reproducible transformation. `kind: noop` is the mandatory control arm |
| `trial.schema.json` | One raw execution, never aggregated in place |
| `outcome.schema.json` | The scored result of a trial, kept separate so a run can be re-scored without re-calling the model |
| `dataset-item.schema.json` | StopBench's own item format (not part of CXS) |

## Conformance

A project is CXS v0.1 conformant if it writes `manifest.json` with `cxs_version: "0.1"`
and all required fields, its `trials.jsonl` and `outcomes.jsonl` validate against these
schemas, and it ships a test asserting both on a real run of its own demo.

StopBench's is `tests/test_cxs_conformance.py`. Conformance is a claim about files, and no
project may claim it without that test.

## StopBench extensions

Three fields are StopBench's own and are marked as extensions in the schemas:

- `RunManifest.sides` and `Trial.side` - which half of the prompt an arm ablated.
- `RunManifest.mode` - `delete` or `mask`.
- `RunManifest.word_lists` - sha256 of each intervention's word list, so a result names
  the vocabulary it was produced with. Change a word list and the digest changes, which
  is how an old number stays interpretable after the list is edited.
- `Trial.token_delta` - the length change the intervention caused. Length is a confound we
  report but cannot remove.

- `Intervention.replication_target` and `replication_target_source` - the published effect
  an arm exists to reproduce. Declaring it is what lets a run report **`UNDERPOWERED`**
  rather than a misleading `null` when the target sits below the MDE.

All of them sit under `additionalProperties: true`, so a reader that only knows base CXS
can ignore them.

## Adopted: `Outcome.verdict` (CXS 0.1.1)

CXS 0.1.1 adds the three-valued `Outcome.verdict` - `true` / `false` / `inconclusive` /
`error` - because `passed` is a boolean and cannot carry a third outcome. **StopBench
emits it**, because a producer that can generate `error` must, and StopBench can: a
provider call may fail.

What that looks like on disk:

```json
{"trial_id": "...", "scorer": "exact_match:v1", "score": 0.0, "verdict": "error",
 "detail": {"reason": "provider error", "error": "..."}}
```

- `passed` is **omitted**, not set to `false`. A reader that understands only `passed`
  then skips the record instead of silently misreading an unresolved trial as a failure,
  which is the desired failure mode.
- `score` remains, because this schema requires it. On an unresolved record it is a
  placeholder rather than a measurement, and StopBench's own aggregation never reads it -
  `verdict` is what everything branches on. If a future amendment makes `score` optional
  too, StopBench should omit it here for the same reason it omits `passed`; that is a
  central decision, not one to take locally.
- Unresolved trials are excluded from **every** denominator. See
  [`../docs/statistics.md`](../docs/statistics.md) § 0 for what that changed about the
  numbers between 0.1 and 0.1.1, and why an old accuracy from an errored run is not
  comparable to a new one.

`manifest.cxs_version` is now `0.1.1`. `stopbench submit` accepts **both** `0.1` and
`0.1.1`: the amendment is additive, so results submitted before it must not stop
validating.

The `passed`-not-required change in `outcome.schema.json` landed centrally rather than
here; it was found by the `stopless` agent hitting the same trap, and without it the schema
would reject exactly the records the field exists for.
