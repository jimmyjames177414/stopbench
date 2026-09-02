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

Nothing yet.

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
