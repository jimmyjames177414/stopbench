# Contributing

There are three useful things you can do here, in rough order of how much the project
needs them.

## 1. Submit a result for a model we cannot run

This is the point of the repository. The maintainer cannot afford to run every model, and
no major eval framework accepts third-party results, so the submission path *is* the
contribution.

Full instructions in [`results/README.md`](results/README.md). The short version:

```bash
# stopbench = uvx --from git+https://github.com/jimmyjames177414/stopbench stopbench
# up to 9,750 calls with these defaults; --dry-run shows the cost first
stopbench run --dataset qa-boolean --interventions all \
    --model <yours> --base-url <yours> --out results/
stopbench submit results/<experiment-id>/ --out results/
# then open a PR adding results/<model>/<date>/
```

You need nothing from us: no API key of ours, no permission, no account. Any
OpenAI-compatible endpoint works, including a local Ollama.

Your result will be labelled **self-reported and schema-validated, not independently
verified**, because CI cannot re-run your model. That label is on every row, including any
the maintainer adds.

## 2. Implement one of the ten specified interventions

Ten linguistic categories are fully specified and not implemented. Each has a pre-written
issue in [`docs/open-issues/`](docs/open-issues/) containing the prose rule, the word list
to start from, the adversarial cases its tests must cover, and the prior art to cite.

Most of them need **no new Python**: `LexicalIntervention` already handles words, phrases,
replacements and protected phrases, so the work is a YAML file, a docs section and tests.

Read [`docs/interventions.md`](docs/interventions.md) first. The four binding rules apply
to every intervention without exception:

1. never modify a fenced code block, inline code, a URL or an email address,
2. repair whitespace, punctuation and sentence-initial capitals after removal,
3. be idempotent - `apply(apply(x)) == apply(x)`,
4. record the token delta, because length is a confound.

The parametrised test suites pick up a new id automatically, so registering an intervention
immediately subjects it to all four.

**The most valuable part of the contribution is the "decisions worth arguing with" list.**
If you excluded a word, say which and why. A word list without an argument is an
unexamined claim.

## 3. Add dataset items

New items are welcome, with three conditions that are not negotiable:

- **Self-authored.** Do not copy from MMLU, BoolQ, BABILong, or any other benchmark or
  licensed corpus. That imports both a licence question and a contamination question.
- **A `PROVENANCE.md` entry** to the same standard as the shipped ones: who wrote it, when,
  how, and an honest contamination statement. See
  [`data/qa-boolean/v1/PROVENANCE.md`](data/qa-boolean/v1/PROVENANCE.md).
- **Re-pin the digest**: `stopbench pin-dataset <name>`, and commit the updated
  `manifest.json`. `tests/test_datasets.py` fails if you forget.

Adding items changes the dataset hash, which means old results no longer describe the same
data. For anything more than a typo fix, add a `v2` directory rather than editing `v1`.

## Development

```bash
git clone https://github.com/jimmyjames177414/stopbench
cd stopbench
uv venv && uv pip install -e ".[dev]"

uv run pytest -m "not live"     # full suite, no network, no keys
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict src/
```

The whole suite runs offline. CI has **no secrets configured at all**; if a test needs a
real endpoint it must be marked `@pytest.mark.live` and is deselected by default.

## House style

- **Type everything.** `mypy --strict` on `src/` is a gate, not a suggestion.
- **`ruff` is the formatter and the linter.** No black, no isort, no flake8.
- **Comments explain why, not what.** The repository is full of decisions that look
  arbitrary until you know the reason; write the reason down.
- **No invented numbers, anywhere.** Any number in a README or a docs page must be
  reproducible by a command in that same page, or explicitly labelled synthetic. The
  offline demo's numbers describe a fixture and every page that shows them says so.
- **Banned phrases**: "first ever", "the first tool to", "revolutionary", "state of the
  art" without a cited measurement, "solves hallucination".

## Pull requests

- One thing per PR.
- Tests with the change, not after it.
- If you changed an intervention, re-record the cassettes
  (`python examples/record_cassette.py`), re-run the demo, and paste the **real** new
  output into the README. Never hand-edit a table.
- If you changed a dataset, re-pin it.
- CI must be green: `ruff check`, `ruff format --check`, `mypy --strict`,
  `pytest -m "not live"` on Python 3.10 through 3.13, plus a macOS and a Windows job.

## Reporting a bug in an intervention

The most useful bug report here is a string. "`the Hague` becomes `Hague`" is a complete,
actionable report. Open an issue with the input, what you got, and what you expected - and
if the expectation is arguable, say why, because half of these calls are judgement calls
and the argument is the interesting part.
