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

## Not yet adopted: `Outcome.verdict` (CXS 0.1.1)

CXS 0.1.1 adds an optional `Outcome.verdict` enum - `true` / `false` / `inconclusive` /
`error` - because `passed` is a boolean and cannot carry a third outcome. The amendment is
additive, so StopBench's existing output remains valid 0.1 and the vendored copies here
have deliberately **not** been changed.

It is not adopted yet, and the gap is real rather than cosmetic. StopBench's three scorers
are binary and only ever produce `true` or `false`, so for them `passed` alone is
conformant. But a **provider error** currently becomes `score: 0.0, passed: false`, which
folds an unresolved trial into the failure rate - precisely what the amendment exists to
prevent. The aggregate case is already guarded (the report prints the error count, the
runner refuses to claim determinism and exits non-zero, and `submit` rejects a run above a
5% error rate), but the individual record still misreports.

Adopting it means emitting `verdict: "error"` and omitting `passed` for errored trials, and
excluding them from the accuracy denominator rather than scoring them zero. That changes
what the numbers mean, so it is a deliberate decision for the whole project family rather
than a quiet edit here. Tracked as a known gap; do not read the current output as 0.1.1
conformant.
