<div align="center">

<img src="https://raw.githubusercontent.com/jimmyjames177414/stopbench/main/docs/banner.jpg" alt="jimmyjames177414" width="100%">

# stopbench

**How much language does an LLM actually need? Delete one linguistic category at a time, and measure what it costs.**

[![CI](https://github.com/jimmyjames177414/stopbench/actions/workflows/ci.yml/badge.svg)](https://github.com/jimmyjames177414/stopbench/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue.svg)](pyproject.toml)
[![Licence](https://img.shields.io/badge/licence-Apache--2.0-blue.svg)](LICENSE)

</div>

https://github.com/user-attachments/assets/d0aaa1fe-36bc-40d5-8bee-7978f0b7e07f

<p align="center"><sub>83 seconds: take one word off a pool sign and the AI's answer turns round, then stopbench counts what each kind of word is worth. The numbers come from one small real run (Claude Haiku 5.5, 31 December 2026, the first 22 of 150 questions, once each), too small to be a leaderboard entry. The voices are computer-made.</sub></p>

When a run cannot resolve the effect it is testing for, StopBench prints `UNDERPOWERED`
rather than a null. Right now that includes its own replication control. The `articles` arm
exists to reproduce LLM-Microscope's published effect of roughly one accuracy point on MMLU at
8B scale ([arXiv:2502.15007](https://arxiv.org/abs/2502.15007)). Against that, 250 items resolve
roughly 3 to 12 points. **So StopBench v0.1 is unvalidated against any known external effect.**
Rather than bury that, every run flags the arm and computes what it would take: 3,600 to 4,000
items on the shipped fixture, against the 150 it ships. A benchmark that will not tell you when
it cannot see is worse than one that has not run.

## Show me it working

No API key, no network. No model either: the demo replays a committed synthetic fixture of
recorded responses from a deterministic toy provider, on a self-authored dataset. **Nothing in
this section is a measurement of any language model, and none of it is a leaderboard.**

```bash
git clone https://github.com/jimmyjames177414/stopbench && cd stopbench

uv run stopbench run --dataset qa-boolean --interventions all \
    --sides instruction,context --repeats 3 \
    --provider cassette --cassette examples/cassettes/qa-boolean.jsonl \
    --model mock --no-cache --quiet --out results/_scratch/qa
```

<img src="https://raw.githubusercontent.com/jimmyjames177414/stopbench/main/docs/demo.png" alt="stopbench measuring category deletion on a synthetic dataset with recorded responses" width="100%">

<sub><b>Recorded output from the offline demo.</b> Synthetic dataset, replayed responses,
no model involved. See <a href="docs/demo.md">docs/demo.md</a> for the toy's full decision
rule and what each number is a property of.</sub>

> [!IMPORTANT]
> **The two tables below are not a language-model result.** They are the output of a
> deterministic toy provider whose entire decision rule is a dozen lines of string
> matching, documented in [`docs/demo.md`](docs/demo.md). Every effect below is a property
> of that fixture. They are here to show that the machinery works (control arm, paired
> intervals, Holm correction, MDE) and for no other reason. The
> [leaderboard is empty](#leaderboard), and it stays empty until somebody runs a real model.

### `qa-boolean` - 150 items, 3 repeats, synthetic fixture

<!-- DEMO:qa-boolean:START -->
- **Control (noop) accuracy**: 71.78%

| Intervention | Side | Accuracy | Effect (pp) | 95% CI (pp) | Verdict | p | p (Holm) | MDE (pp) | Mean token delta |
|---|---|---|---|---|---|---|---|---|---|
| `articles` | context | 74.00% | +2.22 | [-1.11, +5.56] | **UNDERPOWERED** | 0.2457 | 1.0000 | 4.89 | -2.5 |
| `articles` | instruction | 72.22% | +0.44 | [-3.11, +4.00] | **UNDERPOWERED** | 0.8638 | 1.0000 | 5.15 | -2.8 |
| `exception-language` | context | 71.56% | -0.22 | [-1.56, +0.89] | `null` | 0.7512 | 1.0000 | 1.65 | -0.1 |
| `exception-language` | instruction | 73.78% | +2.00 | [-1.11, +5.33] | `null` | 0.3026 | 1.0000 | 4.78 | -1.8 |
| `negation` | context | 48.00% | -23.78 | [-32.00, -15.78] | `effect` | 0.0001 | 0.0012 | 11.80 | -0.5 |
| `negation` | instruction | 71.33% | -0.44 | [-3.78, +2.89] | `null` | 0.7532 | 1.0000 | 5.00 | -3.4 |
| `pronouns` | context | 60.67% | -11.11 | [-16.44, -6.22] | `effect` | 0.0002 | 0.0022 | 7.32 | -0.7 |
| `pronouns` | instruction | 73.11% | +1.33 | [-2.00, +4.67] | `null` | 0.5241 | 1.0000 | 4.83 | -2.6 |
| `semantic-redundancy` | context | 71.78% | +0.00 | [+0.00, +0.00] | `null` | 1.0000 | 1.0000 | n/a | +0.0 |
| `semantic-redundancy` | instruction | 73.78% | +2.00 | [-1.56, +5.33] | `null` | 0.3245 | 1.0000 | 5.02 | -10.8 |
| `temporal` | context | 72.00% | +0.22 | [-2.00, +2.44] | `null` | 0.9243 | 1.0000 | 3.12 | -0.2 |
| `temporal` | instruction | 71.33% | -0.44 | [-4.00, +3.11] | `null` | 0.7673 | 1.0000 | 5.23 | -1.0 |

Effect is the paired per-item difference against the `noop` control over 150 items and 3 repeats. Intervals are 95% bootstrap percentile CIs over items. MDE is the smallest effect this run could have detected at 80% power.

**Verdict** is `effect` when the interval excludes zero; **`UNDERPOWERED`** when it does not and the arm's declared replication target is smaller than the MDE, which is not evidence of absence; and `null` otherwise. An arm with no declared target reports `null` meaning only *nothing larger than this run's MDE*, which is a weaker claim than *no effect*.

**MDE `n/a`**: every item gave the same difference, so there is no spread to compute an MDE from. It does not mean that a small effect would have been seen.

> **`articles@context` is UNDERPOWERED, not null.** It carries a replication target of 1.00 pp (LLM-Microscope, arXiv:2502.15007: article removal costs roughly one accuracy point on MMLU at 8B scale), and this run's MDE is 4.89 pp. The target is below what this run can resolve, so a flat result here is **not** agreement with the published effect and the pipeline is **unvalidated** against it. Detecting 1.00 pp at the variability observed in this run would need about **3,590 items** (this run used 150).

> **`articles@instruction` is UNDERPOWERED, not null.** It carries a replication target of 1.00 pp (LLM-Microscope, arXiv:2502.15007: article removal costs roughly one accuracy point on MMLU at 8B scale), and this run's MDE is 5.15 pp. The target is below what this run can resolve, so a flat result here is **not** agreement with the published effect and the pipeline is **unvalidated** against it. Detecting 1.00 pp at the variability observed in this run would need about **3,979 items** (this run used 150).
<!-- DEMO:qa-boolean:END -->

### `instruct-format` - 100 items, 3 repeats, synthetic fixture

<!-- DEMO:instruct-format:START -->
- **Control (noop) accuracy**: 92.33%

| Intervention | Side | Accuracy | Effect (pp) | 95% CI (pp) | Verdict | p | p (Holm) | MDE (pp) | Mean token delta |
|---|---|---|---|---|---|---|---|---|---|
| `articles` | context | 92.33% | +0.00 | [-4.67, +4.33] | **UNDERPOWERED** | 1.0000 | 1.0000 | 6.50 | -2.1 |
| `articles` | instruction | 88.33% | -4.00 | [-8.67, +0.33] | **UNDERPOWERED** | 0.0827 | 0.9096 | 6.54 | -16.1 |
| `exception-language` | context | 92.33% | +0.00 | [+0.00, +0.00] | `null` | 1.0000 | 1.0000 | n/a | -0.0 |
| `exception-language` | instruction | 92.00% | -0.33 | [-4.67, +4.00] | `null` | 1.0000 | 1.0000 | 6.30 | -2.5 |
| `negation` | context | 91.67% | -0.67 | [-2.00, +0.67] | `null` | 0.6249 | 1.0000 | 1.87 | -0.2 |
| `negation` | instruction | 0.00% | -92.33 | [-95.33, -89.33] | `effect` | 0.0001 | 0.0012 | 4.17 | -2.0 |
| `pronouns` | context | 91.33% | -1.00 | [-3.67, +1.33] | `null` | 0.6209 | 1.0000 | 3.62 | -0.5 |
| `pronouns` | instruction | 92.33% | +0.00 | [-4.00, +4.33] | `null` | 1.0000 | 1.0000 | 5.94 | -3.8 |
| `semantic-redundancy` | context | 92.33% | +0.00 | [+0.00, +0.00] | `null` | 1.0000 | 1.0000 | n/a | +0.0 |
| `semantic-redundancy` | instruction | 93.33% | +1.00 | [-3.33, +5.00] | `null` | 0.7708 | 1.0000 | 6.15 | -13.5 |
| `temporal` | context | 91.67% | -0.67 | [-2.33, +1.00] | `null` | 0.6869 | 1.0000 | 2.29 | -0.1 |
| `temporal` | instruction | 90.33% | -2.00 | [-6.67, +2.67] | `null` | 0.4894 | 1.0000 | 6.74 | -1.0 |

Effect is the paired per-item difference against the `noop` control over 100 items and 3 repeats. Intervals are 95% bootstrap percentile CIs over items. MDE is the smallest effect this run could have detected at 80% power.

**Verdict** is `effect` when the interval excludes zero; **`UNDERPOWERED`** when it does not and the arm's declared replication target is smaller than the MDE, which is not evidence of absence; and `null` otherwise. An arm with no declared target reports `null` meaning only *nothing larger than this run's MDE*, which is a weaker claim than *no effect*.

**MDE `n/a`**: every item gave the same difference, so there is no spread to compute an MDE from. It does not mean that a small effect would have been seen.

> **`articles@context` is UNDERPOWERED, not null.** It carries a replication target of 1.00 pp (LLM-Microscope, arXiv:2502.15007: article removal costs roughly one accuracy point on MMLU at 8B scale), and this run's MDE is 6.50 pp. The target is below what this run can resolve, so a flat result here is **not** agreement with the published effect and the pipeline is **unvalidated** against it. Detecting 1.00 pp at the variability observed in this run would need about **4,229 items** (this run used 100).

> **`articles@instruction` is UNDERPOWERED, not null.** It carries a replication target of 1.00 pp (LLM-Microscope, arXiv:2502.15007: article removal costs roughly one accuracy point on MMLU at 8B scale), and this run's MDE is 6.54 pp. The target is below what this run can resolve, so a flat result here is **not** agreement with the published effect and the pipeline is **unvalidated** against it. Detecting 1.00 pp at the variability observed in this run would need about **4,278 items** (this run used 100).
<!-- DEMO:instruct-format:END -->

Those blocks are generated by `python examples/check_readme_table.py --write` and CI fails
if they drift from what the demo actually prints. A hand-edited table cannot survive a pull
request.

What the fixture happens to show: on `qa-boolean` the only large effect is on the
**context** side; on `instruct-format` it is on the **instruction** side. That crossover is
the instruction-vs-context comparison working end to end. `docs/demo.md` explains the
mechanism behind every cell, including why `semantic-redundancy@context` is exactly zero
with a zero-width interval.

## Why it exists

Classical NLP stopword lists delete `not`, `no`, `nor`, `without`, `unless` and `except`.
Those are the words that decide whether *delete every file except the manifest* means what you
hoped. Prompt-compression tools throw function words away. So do RAG preprocessors, and so do
hand-tuned system prompts. Almost nobody measures which ones were load-bearing.

Research has asked pieces of this question and published the answers as figures in PDFs.
There is no maintained, contributable benchmark you can point at your own model, on your
own task, and get a per-category number with an interval. That is the gap StopBench fills:
**infrastructure and breadth, not a new idea.** See [prior art](#prior-art-and-what-is-actually-new).

## Install

Nothing here is published to a package index. Run it straight from the repository:

```bash
uvx --from git+https://github.com/jimmyjames177414/stopbench stopbench list
```

Python 3.10+. The datasets and schemas are bundled into the build, so a `uvx --from git+…` run
needs no clone; the offline demo above does, because it reads a cassette from `examples/`.

Everywhere below, `stopbench …` means either of two things that work: the
`uvx --from git+https://github.com/jimmyjames177414/stopbench stopbench …` form above, or
`uv run stopbench …` inside a clone.

## Run it against a real model

Any OpenAI-compatible endpoint: Ollama, vLLM, LM Studio, llama.cpp, OpenRouter, Together,
Groq, DeepSeek, OpenAI.

```bash
# See the cost before spending anything.
stopbench run --dataset qa-boolean --interventions all \
    --model qwen3:8b --base-url http://localhost:11434/v1 --dry-run

# Then run it: up to 9,750 calls and 780,000 prompt tokens (150 items x 13 arms x 5 repeats).
# --max-calls N is a hard stop; responses are cached on disk.
export STOPBENCH_API_KEY=...        # not needed for a local endpoint
stopbench run --dataset qa-boolean --interventions all \
    --sides instruction,context --repeats 5 \
    --model qwen3:8b --base-url http://localhost:11434/v1 --out results/
```

## Leaderboard

**No submissions yet. Be the first.**

That is deliberate. **No row appears for a model nobody ran.** The maintainer has not run a
frontier model, so there is no maintainer row either, and the demo above is a synthetic
fixture rather than an entry. An empty leaderboard is worth more than a plausible-looking
invented one.

Submitting takes four commands and needs nothing from us. See
[`results/README.md`](results/README.md):

```bash
# up to 9,750 calls with these defaults
stopbench run --dataset qa-boolean --interventions all --model <yours> --base-url <yours> --out results/
stopbench submit results/<experiment-id>/ --out results/
# open a PR adding results/<model>/<date>/
```

> **Submitted results are self-reported and schema-validated, not independently verified.**
> CI checks that a submission has a manifest, pins the dataset by hash, includes a `noop`
> control arm and reports N, repeats and an interval on every number. CI cannot re-run your
> model. Read every row as "this is what the submitter says they measured".

## What is in v0.1

**Six interventions**, chosen to maximise *unclaimed* coverage rather than count:

| Intervention | Status in the literature | Why it is here |
|---|---|---|
| `exception-language` (`except`, `unless`, `other than`, `apart from`) | unstudied | The anti-stopword spine: *delete every file except the manifest* |
| `pronouns` | unstudied as an isolated class | Usually swallowed by "stopwords" |
| `temporal` (`before`, `after`, `until`, `then`, `already`) | unstudied | Ordering semantics |
| `semantic-redundancy` (restated instructions) | unstudied | Directly relevant to bloated agent rules files |
| `negation` | partly covered | The spine of the question |
| `articles` | **covered** by LLM-Microscope | Kept as a **replication target**, which v0.1 cannot yet resolve (see below) |

> [!WARNING]
> **The replication control does not work yet, and that is the most important thing to
> know about this benchmark.**
>
> `articles` exists to reproduce LLM-Microscope's published effect of about 1 accuracy
> point. With 250 items the minimum detectable effect is roughly 3 to 12 points. The target
> is below the floor, so `articles` reports **`UNDERPOWERED`** in every run, never `null`.
> A flat result there is not agreement with the literature, it is a result this benchmark
> could not have resolved either way.
>
> The consequence, stated plainly: **StopBench v0.1 is unvalidated against any known
> external effect.** It has a calibration arm and that arm cannot calibrate anything at
> this N.
>
> Every run computes what it would take. On the offline demo above that is roughly 3,600
> items on the context side and 4,000 on the instruction side, against the 150 shipped.
> Since required N scales with the *square* of the ratio, adding a few hundred does not
> move it. Growing the dataset is
> [open issue 11](docs/open-issues/11-grow-qa-boolean.md), the single highest-value
> contribution anyone could make here. (Those two figures come from the synthetic demo, so
> they describe the fixture's variance; a real model will need its own number, which its
> own run prints.)

The verdict is machine-enforced, not editorial: `stopbench.stats.classify` returns
`underpowered` whenever an arm's declared target is smaller than the run's MDE, and the
rendered report prints it in bold beside the required item count.
[`docs/interventions.md`](docs/interventions.md) states every rule in plain English so you
can check the implementation against the claim.

**Instruction-side vs context-side, compared.** Every run applies each intervention
separately to the instruction and to the context and reports both. We could not find prior
work that ablates the same category on both sides of the same prompt and compares. The
question is never ablated on either side, so the two halves stay comparable.

**Two task families, 250 self-authored items:**

- `qa-boolean`: 150 yes/no items, exactly half negation-bearing, balanced 75/75 on the
  answer. Answering `no` whenever a negation marker appears scores 73.3%, not 100%, so the
  set is not solvable by marker-spotting. Asserted by a test.
- `instruct-format`: 100 "return exactly this JSON shape" items scored by deterministic
  structural validity, with one `const`-constrained integer per item so the context is not
  ignorable.

Both were written for this repository in September 2026 and copied from nothing. Each ships
a `PROVENANCE.md` recording who wrote them, when, how, and an honest contamination
statement: we can say when they were written, and we **cannot** prove they are absent from
any training set.

**Statistics on every number**: control arm, paired bootstrap CI over items, Holm-adjusted
p-values alongside raw ones, and a minimum detectable effect so a null result is
interpretable. [`docs/statistics.md`](docs/statistics.md) has the formulas.

**A submission path** and `stopbench submit`, which rejects a submission with no manifest,
no interval, no control arm, an unreadable schema version, an unknown intervention id, only
part of the dataset, or an error rate above 5%. It also rejects the built-in toy's answers
under another model's name.

**CXS v0.1.1 conformance**: results are written in the shared interchange format,
`schemas/` is vendored rather than installed, and `tests/test_cxs_conformance.py` asserts a
real run validates against it. Submissions declaring either `0.1` or `0.1.1` are accepted;
the amendment is additive.

**A trial that never resolved is not a failure.** When a provider call errors, the scorer
never ran, so the outcome carries `verdict: "error"`, omits `passed`, and is excluded
from every denominator rather than scored zero. Counting it as a failure would compute a
rate over a denominator silently containing trials nobody resolved: the exact error this
benchmark exists to expose elsewhere. The excluded count travels beside every number it
affected. This changed what the numbers mean between `0.1` and `0.1.1`;
[`docs/statistics.md`](docs/statistics.md) § 0 has the before/after and the migration note.

## Not built yet

Admitted gaps, not stubs. A stub that looks implemented is worse than a gap you can see.

- **Ten more interventions**: punctuation, the classical stopword list as its own arm,
  politeness, modals, prepositions, conjunctions, quantifiers, discourse markers, hedging,
  case-and-whitespace. Each has a pre-written issue in
  [`docs/open-issues/`](docs/open-issues/) with the full prose rule, the word list to start
  from, the adversarial cases its tests must cover, and the prior art to cite. Most need no
  new Python.
- **Other task families**: reasoning, coding, RAG, summarisation, planning, tool selection.
- **Non-English datasets.** The question changes shape in a language without articles.
- **A leaderboard site.**
- **LLM-judge scoring**, deliberately: a judge's own sensitivity to deleted function words
  is unmeasured, which is exactly the variable we are trying to isolate.

## Prior art, and what is actually new

**StopBench is not the first to ask this question.** Anyone who tells you otherwise has not
read the literature, and this section is here so nobody has to.

- **LLM-Microscope** ([arXiv:2502.15007](https://arxiv.org/abs/2502.15007)): *Uncovering
  the Hidden Role of Punctuation in Context Memory of Transformers.* Selectively removes
  punctuation, stopwords and articles, evaluated on MMLU and BABILong-4k. This is the
  closest prior art and it directly covers part of what StopBench does. Its article effect
  is roughly one point at 8B scale.
- **C-BOD** ([arXiv:2502.07445](https://arxiv.org/abs/2502.07445)): systematically
  distorts benchmark prompts, reporting ~2.15% mean degradation across 26 LLMs on MMLU.
  The goal there is overfit detection rather than category ablation.
- **PromptBench / PromptRobust** ([arXiv:2306.04528](https://arxiv.org/abs/2306.04528)):
  adversarial attacks at character, word, sentence and semantic level, ~33% average drop
  from word-level attacks. A **different question**: worst-case robustness, not systematic
  category ablation. Cited so you can tell them apart.
- **FormatSpread** and the prompt-format-sensitivity literature cover separators, casing and
  ordering.
- **HELM**, **lm-evaluation-harness** and **Inspect AI** are the benchmark-infrastructure
  incumbents, and all three are better than this at running evals. None of them accepts
  third-party-submitted model results, which is the gap the submission path aims at.
- Statistics follow Miller, *Adding Error Bars to Evals*
  ([arXiv:2411.00640](https://arxiv.org/abs/2411.00640)). The methods are published; we are
  applying them, not inventing them.

**What is left over, honestly:** four categories nobody seems to have isolated, a
both-sides comparison nobody seems to have run, structured output as a task family for
this question, statistics on every number, a versioned hash-pinned dataset, and a working
result-submission path. That last one is arguably more novel than the measurement.

Full sourcing, including the claims this project may not make, is in
[`NOVELTY.md`](NOVELTY.md).

## Honest limitations

- **The pipeline is unvalidated against any known external effect.** The `articles`
  replication target is 1 point; the MDE is 3-12 points; the arm can only report
  `UNDERPOWERED`. Nothing StopBench currently measures is corroborated by an independent
  published number. This is the headline limitation and it is
  [issue 11](docs/open-issues/11-grow-qa-boolean.md).
- 250 items is small, which is why the above is true. Read the `Verdict` and `MDE`
  columns before believing any flat result, and treat a `null` on an arm with no declared
  target as "nothing bigger than the MDE" rather than "no effect".
- **Submitted results are self-reported.** We validate structure, not honesty.
- **Two tasks, English only, deterministic scorers.** So this measures format-and-fact
  tasks, not open-ended generation.
- The instruction pool is tiny: five frames on one dataset, four on the other. The
  instruction-side arm varies across items but over very few distinct instruction texts.
- **Deleting a category shortens the prompt.** Length is a confound. We report the token
  delta beside every effect; we cannot remove it, and no deletion experiment can.
- We cannot prove our items are absent from any training set, only state when they were
  written. Once this repository is public they are on the internet, and the honest response
  to that is a `v2`, not a louder claim about `v1`.
- The items were drafted with AI assistance, which may make their phrasing closer to
  model-typical English than human prose would be, and possibly slightly easier. We have
  not measured that.
- `json_schema_valid:v1` is strict about code fences. Perfect JSON inside
  ```` ```json ```` scores zero, because the instruction says not to fence it. That is a
  deliberate choice and it inflates the `negation@instruction` effect on `instruct-format`.
- **Word lists are judgement calls.** `since` is in `temporal`; `while`, `now`, `still`,
  `yet` and `once` are not. `No.` meaning *number* is deleted as a negation marker. Every
  such call is written down in `docs/interventions.md` so you can disagree with it
  precisely, and each is one line of YAML to change.
- **Overlapping categories are not independent.** `without` is negation and a preposition;
  `while` is temporal and a conjunction. Runs reporting several arms should be read with
  that in mind.

## Develop

```bash
git clone https://github.com/jimmyjames177414/stopbench && cd stopbench
uv venv && uv pip install -e ".[dev]"
uv run pytest -m "not live"        # entire suite, offline, no keys
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict src/
```

CI runs Python 3.10 through 3.13 on Linux, plus macOS and Windows on 3.12, with no secrets
configured at all.

## Contributing

Three useful things, in order of how much the project needs them:

1. **Submit a result for a model we cannot afford to run.** Four commands, no permission
   needed: [`results/README.md`](results/README.md).
2. **Implement one of the ten specified interventions.** Unambiguous targets waiting in
   [`docs/open-issues/`](docs/open-issues/).
3. **Add dataset items**, self-authored, with provenance.

[`CONTRIBUTING.md`](CONTRIBUTING.md) has the details, including the four rules every
intervention obeys and the house rule that no number appears anywhere unless a command in
the same document reproduces it.

## Read next

- [`NOVELTY.md`](NOVELTY.md): what is and is not new here, sourced, including the claims
  this project may not make.
- [`docs/demo.md`](docs/demo.md): the toy provider's decision rule, cell by cell.
- [`docs/interventions.md`](docs/interventions.md): every deletion rule in plain English.
- [`docs/statistics.md`](docs/statistics.md): bootstrap, Holm, MDE, and the `error` verdict.
- [`docs/open-issues/`](docs/open-issues/): eleven pre-written, fully specified issues.

## Licence

Code: [Apache-2.0](LICENSE). Datasets: [CC0-1.0](data/qa-boolean/v1/LICENSE), so you can
lift items into a derivative benchmark without a licence conversation.

---

<div align="center">
<img src="https://raw.githubusercontent.com/jimmyjames177414/stopbench/main/docs/avatar.png" width="80" alt="jimmyjames177414">

**[@jimmyjames177414](https://github.com/jimmyjames177414)** · Apache-2.0

<sub>One of nine open-source tools for measuring what context and tools
actually do to AI systems:<br>
<a href="https://github.com/jimmyjames177414/stopless">stopless</a> · <a href="https://github.com/jimmyjames177414/stopbench"><b>stopbench</b></a> · <a href="https://github.com/jimmyjames177414/mincontext">mincontext</a> · <a href="https://github.com/jimmyjames177414/validwhile">validwhile</a> · <a href="https://github.com/jimmyjames177414/errorbars">errorbars</a><br>
<a href="https://github.com/jimmyjames177414/assumptionledger">assumptionledger</a> · <a href="https://github.com/jimmyjames177414/toolsweep">toolsweep</a> · <a href="https://github.com/jimmyjames177414/knowwhen">knowwhen</a> · <a href="https://github.com/jimmyjames177414/inconclusive">inconclusive</a></sub>
</div>
