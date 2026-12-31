# Results

## Leaderboard

**No submissions yet. Be the first.**

That empty table is deliberate and it is not going to be filled with plausible-looking
numbers to make the repository look established. **A leaderboard row appears here only for
a model somebody actually ran**, with the manifest and the intervals to prove it. Nothing
in this repository is a placeholder for a result we hope to get.

The maintainer has not run a frontier model, so there is no maintainer row either. The
offline demo in the README is a synthetic fixture and is labelled as one everywhere it
appears; it is not a leaderboard entry and never will be.

## What a submitted result is, and is not

Submitted results are **self-reported and schema-validated, not independently verified.**

CI checks that a submission has a manifest, names its model and provider, pins the dataset
by sha256, includes a `noop` control arm, and reports `n_items`, `repeats` and a confidence
interval on every number. CI **cannot re-run your model**, and pretending otherwise is how
a benchmark loses the trust it is asking for. Read every row as "this is what the submitter
says they measured."

## Submitting

Four steps, and none of them need anything from the maintainer.

Nothing is published to a package index. `stopbench ...` below stands for
`uvx --from git+https://github.com/jimmyjames177414/stopbench stopbench ...`, or for
`uv run stopbench ...` inside a clone.

```bash
# 1. See what it will cost before you spend anything.
stopbench run --dataset qa-boolean --interventions all \
    --model <your-model> --base-url <your-endpoint> --dry-run

# 2. Run it: up to 9,750 calls (150 items x 13 arms x 5 repeats). Any OpenAI-compatible
#    endpoint works: Ollama, vLLM, LM Studio, llama.cpp, OpenRouter, Together, Groq,
#    DeepSeek, OpenAI.
stopbench run --dataset qa-boolean --interventions all \
    --sides instruction,context --repeats 5 \
    --model <your-model> --base-url <your-endpoint> --out results/

# 3. Validate and package it.
stopbench submit results/<experiment-id>/ --out results/

# 4. Open a pull request adding results/<model>/<date>/.
```

Step 3 writes `results/<model-slug>/<date>/` containing `manifest.json`,
`interventions.json`, `report.json`, `report.md` and a `SUBMISSION.md` that states in
writing that the result is self-reported. `--include-trials` adds the raw
`trials.jsonl` and `outcomes.jsonl`; they are large, and including them is welcome but not
required.

## What gets a submission rejected

`stopbench submit` and CI both refuse:

| Rejection | Why |
|---|---|
| no `manifest.json` | a run without a manifest is not reproducible |
| answers from the built-in toy (`provider: mock`) under another model's name | nobody ran that model |
| an effect with no confidence interval | every number needs its N, repeats and interval |
| a `cxs_version` this build does not read | we will not guess at a format we do not know |
| an intervention id that does not exist here | the number would not mean what its label says |
| a run over part of the dataset (`--limit`) | a row for `qa-boolean` means all of `qa-boolean` |
| no `noop` control arm | an effect size without a control is not an effect size |
| more than 5% of calls errored | failed calls are left out of every number, and too many are missing for the rest to be a measurement |

## Please also tell us

Not enforced, but it makes a row far more useful to the next reader:

- **The quantisation**, if any. A 4-bit and an fp16 run of "the same model" are different
  measurements.
- **The serving stack and version** (`ollama 0.x`, `vLLM 0.x`), in `--notes`.
- **Whether the endpoint honoured your seed.** Most do not. The manifest records
  `determinism` based on what was actually observed across repeats, so this is mostly
  automatic, but a note helps.
- **Anything odd you noticed.** A model that answers `Yes.` with a full stop when the
  instruction says one word is scored wrong by `exact_match:v1`, and that is worth saying
  out loud rather than leaving in the noise.

## Directory layout

```
results/
  README.md              this file
  <model-slug>/
    <YYYY-MM-DD>/
      manifest.json      the CXS RunManifest
      interventions.json the arms that ran, including the control
      report.json        aggregated effects with intervals
      report.md          the human-readable table
      SUBMISSION.md      who ran it, and the self-reported caveat
```

`results/_scratch/` is gitignored working space for local runs. Nothing in it is ever
submitted.
