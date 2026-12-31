# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Two things in this project are versioned separately from the package and matter more:

- **Dataset versions** (`data/<name>/v1/`). Editing items changes the pinned sha256, which
  means old results no longer describe the same data. Anything beyond a typo fix gets a new
  `v2` directory rather than an edit to `v1`.
- **Word lists.** Every run records the sha256 of each intervention's word list in its
  manifest, so a result stays interpretable after a list is edited. A change to a word list
  is a change to the measurement and is called out here.

## [Unreleased]

### Added

- **Power verdicts.** Every arm now reports `power_verdict`: `effect` when the interval
  excludes zero, **`UNDERPOWERED`** when it does not and the arm's declared replication
  target is smaller than the run's MDE, and `null` otherwise. The rendered report shouts
  the middle one in bold and explains that an arm with no declared target reports `null`
  meaning only "nothing larger than this run's MDE".
- **Declared replication targets.** An intervention may name the published effect it exists
  to reproduce (`replication_target_pp` plus its source) in its YAML. Only `articles` has
  one: 1 accuracy point, from LLM-Microscope (arXiv:2502.15007). It travels in the CXS
  intervention spec, so a report rebuilt from raw trials still knows what each arm was
  trying to detect.
- **Required-N estimation.** `stats.items_needed_for` inverts the MDE formula and every
  targeted arm prints the item count that would resolve its target at the variability that
  run observed. Reported in `report.json`, `report.md`, and the README.
- Open issue 11: grow `qa-boolean` until the replication control can resolve 1 pp.

### Changed

- **`articles` is reframed from a replication *control* to a replication *target* that
  v0.1 cannot meet.** The published effect is ~1 pp; the MDE on 250 items is 3-12 pp, so
  the arm can only ever report `UNDERPOWERED`. The consequence is now stated in the README,
  in `docs/interventions.md` and in every rendered report: **the pipeline is unvalidated
  against any known external effect.** This corrects a v0.1 design error - asking for a
  calibration arm without checking whether the dataset could resolve one - rather than
  leaving a small flat number to be misread as agreement with the literature.
- `report.md` gains a `Verdict` column and a per-arm replication note.

### Fixed

- **A command that names a real model now asks that model.** `stopbench run --model X
  --base-url Y` without `--provider` was answered by the built-in toy, under the name X.
  `--base-url` now means the real endpoint. The toy refuses to run under any other name or
  with a `--base-url`, `stopbench submit` rejects a run in which it did, and `--resume`
  refuses trials that another model answered. **If you ran the README's old command without
  `--provider`, those numbers are the toy's: run it again.**
- **A run in which every item gave the same difference no longer claims a perfect MDE.**
  It printed MDE `0.00` and called the `articles` target "resolvable", even from 22
  questions. The MDE is now `n/a` (`null` in `report.json`) and `articles` reports
  `UNDERPOWERED`, as the README promises. An `effect` whose MDE lies above the target is no
  longer called a replication either.
- **`stopbench submit` rejects a run over part of the dataset.** A `--limit 22` run of the
  150 questions was "OK" and would have stood on the leaderboard as `qa-boolean`.
- **`articles` no longer takes the `A` out of `A1`.** A digit that touches a letter now
  belongs to the word. One shipped prompt changes: `qa.0018` said "up to1 size" with its
  articles deleted and now says "up to A1 size". The cassette and the README table are
  re-recorded. A real-model run from before this has one damaged prompt in
  `articles@context`. **Results name the rule that made them:** the `implementation` of every
  intervention goes from `:v1` to `:v2`. Only `articles` changed; the mark is one for all.
  `--resume` refuses a run whose saved prompts are not the ones this version makes.

- `stopbench submit` names the arms of a partial run in one line, not one line for each arm.
- "1 repeats" is "1 repeat".
- The message of a cassette miss, which is written into `trials.jsonl`, names the file and no
  longer the folder it lies in.
- The warnings about failed calls said they "score zero". Since CXS 0.1.1 they are left out
  of every number, and the warnings now say so.
- The commands for a real model state their cost, up to 9,750 calls, and `results/README.md` and
  `CONTRIBUTING.md` no longer say `pip install stopbench`, which is not on PyPI.

### Changed - CXS 0.1.1, and it changed what the numbers mean

**A provider error is no longer counted as a failure.** This is a break in comparability,
not a cosmetic edit, and `docs/statistics.md` § 0 carries the before/after table.

- Runs are written as `cxs_version: "0.1.1"`. `stopbench submit` accepts **both** `0.1` and
  `0.1.1`, because the amendment is additive and results submitted before it must not stop
  validating.
- An errored trial's outcome now carries `verdict: "error"` and **omits `passed`** rather
  than setting `passed: false`. A reader that understands only `passed` skips the record
  instead of misreading an unresolved trial as a failure.
- **Unresolved trials are excluded from every denominator** instead of being scored zero.
  Previously they were folded into the failure rate - a number computed over a denominator
  silently containing trials nobody resolved, which is the exact error this benchmark
  exists to expose in other people's evaluations.
- `report.json` gains `resolution` (`resolved_trials`, `excluded_trials`,
  `excluded_by_arm`) and every effect gains `n_trials_resolved` / `n_trials_excluded`, so a
  rate that quietly includes them cannot be reconstructed from the file. `report.md` shows
  the count on the control line and in a per-arm column, which appear only when something
  was actually excluded.

**Migration:** a run *with errors* will report a higher accuracy under 0.1.1 than the same
raw data did under 0.1. The new number is the correct one. `trials.jsonl` is append-only
and nothing was lost, so `stopbench report <dir> --write` restates an old run on the new
basis. Runs with no errors are unaffected.

StopBench's own `power_verdict` field is deliberately named to avoid colliding with
`Outcome.verdict`: one is a statement about statistical power, the other about whether a
trial resolved.

## [0.1.0] - 2026-09-02

First release.

### Added

- **Six interventions**: `negation`, `articles`, `pronouns`, `temporal`,
  `exception-language`, `semantic-redundancy`. Four are unstudied as isolated classes;
  `negation` is partly covered; `articles` is fully covered by prior work and is kept
  deliberately as a **replication control**.
- **Instruction-side vs context-side ablation, compared.** Every run applies each
  intervention separately to the instruction half and the context half and reports both.
  The question is never ablated on either side, so the halves stay comparable.
- **Four rules binding on every intervention**, each enforced by tests: never modify a
  fenced code block, inline code, a URL or an email address; repair whitespace,
  punctuation and sentence-initial capitals after removal; be idempotent; record the token
  delta.
- **`--mode delete | mask`** for the five word-level interventions.
- **Two self-authored datasets**, 250 items total: `qa-boolean/v1` (150 yes/no items,
  75 negation-bearing, balanced 75/75 on the answer) and `instruct-format/v1` (100
  structured-output items scored by deterministic structural validity). Each ships
  `PROVENANCE.md` with an honest contamination statement and a CC0-1.0 licence.
- **Content-addressed dataset pinning.** Loading verifies the directory digest against the
  committed `manifest.json` and fails on a mismatch. `stopbench pin-dataset` recomputes it.
- **Statistics per CXS v0.1**: mandatory control arm, paired bootstrap percentile CI over
  items, two-sided paired permutation p-values with Holm adjustment, and a reported
  minimum detectable effect. Implemented on the standard library alone.
- **Providers**: an OpenAI-compatible HTTP adapter covering Ollama, vLLM, LM Studio,
  llama.cpp, OpenRouter, Together, Groq, DeepSeek and OpenAI; a deterministic `MockProvider`
  toy; and a `CassetteProvider` that replays a recorded file and refuses to generate on a
  miss.
- **Cost controls**: `--dry-run` prints the call count and an estimated token total before
  spending anything, `--max-calls N` is a hard stop, and responses are cached on disk.
  `--resume` picks up an interrupted run from its append-only `trials.jsonl`.
- **`stopbench submit`**, which rejects a submission with no manifest, an effect missing
  its interval, an unreadable `cxs_version`, an unknown intervention id, no control arm, or
  an error rate above 5%. Each of the first four has a committed fixture that CI exercises.
- **CXS v0.1 conformance**: vendored `schemas/`, the spec's on-disk results layout, and
  `tests/test_cxs_conformance.py` asserting a real run validates against them.
- **An offline demo** reproducing the README tables from a committed synthetic cassette,
  with no key and no network. `examples/check_readme_table.py` re-runs it in CI and fails
  the build if the README's tables drift from what the demo actually prints.
- **Ten pre-written issues** in `docs/open-issues/`, one per unimplemented intervention,
  each with its full prose rule, starting word list, adversarial cases and prior art.

### Known limitations at release

Listed in full in the README. The ones that most affect how a number should be read:
250 items give a minimum detectable effect of roughly 3-12 percentage points on
`qa-boolean`, which is **larger than the ~1-point article effect the literature reports**;
submitted results are self-reported and schema-validated rather than independently
verified; deletion shortens the prompt and length is a confound we report but cannot
remove; and the instruction pool is five frames on one dataset and four on the other.

### Not in this release

Ten further interventions, other task families, non-English datasets, a leaderboard site,
and LLM-judge scoring. All are admitted gaps rather than stubs, and each has an issue.

[Unreleased]: https://github.com/jimmyjames177414/stopbench/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/jimmyjames177414/stopbench/releases/tag/v0.1.0
