# NOVELTY.md — StopBench

Novelty gate completed 2026-09-02, before any code was written. This is the **least
algorithmically novel** project in its family, and this document says so up front. Every claim
below is sourced.

---

## 1. Problem

"How much language does an LLM actually need?" is a good question that exists only as scattered
one-off paper figures. There is no maintained, contributable, multi-category benchmark; no
versioned dataset; no machine-readable per-(model × category × task) result artifact; and no way
for someone with a model we cannot afford to run to contribute a result.

## 2. Existing closest projects

### Systematic category removal — already done, on a smaller scale
- **LLM-Microscope** ([arXiv:2502.15007](https://arxiv.org/abs/2502.15007)) — *Uncovering the
  Hidden Role of Punctuation in Context Memory of Transformers*. Selectively removes
  **punctuation, stopwords and articles**; evaluated on **MMLU and BABILong-4k**. **This is the
  closest prior art and directly covers part of StopBench's proposed method.** Its models top out
  around 8B.
- **C-BOD (Chameleon Benchmark Overfit Detector)**
  ([arXiv:2502.07445](https://arxiv.org/abs/2502.07445)) — systematically distorts benchmark
  prompts; reports ~2.15% mean degradation across 26 LLMs on MMLU. Goal is overfit detection.

### Adversarial perturbation — a different question
- **PromptBench / PromptRobust** ([arXiv:2306.04528](https://arxiv.org/abs/2306.04528)) —
  adversarial attacks at character, word, sentence and semantic level; ~33% average drop from
  word-level attacks. This is **worst-case robustness**, not systematic category ablation. Lower
  overlap than it first appears, but it must be cited so readers can tell them apart.
- **FormatSpread** and prompt-format sensitivity work — separators, casing, ordering.

### Benchmark infrastructure
- **HELM** (Stanford CRFM) — publishes a public leaderboard, curated by CRFM, not open
  submission.
- **lm-evaluation-harness** (EleutherAI) — YAML tasks; was the engine behind the
  **now-archived** Open LLM Leaderboard.
- **Inspect AI** (UK AISI) — best-in-class trials and variance (`--epochs`, `stderr`).
- **Finding:** no major framework accepts third-party-submitted model results.

## 3. Exact overlap

Stated plainly:

- **Systematic linguistic ablation as a method is not new.** LLM-Microscope did it.
- **Articles, punctuation and stopword removal specifically** are covered.
- **Politeness, modal verbs, negation, instruction ordering and formatting sensitivity** are all
  occupied by existing work.
- **Prompt-perturbation benchmarking as a genre** is occupied (PromptBench, C-BOD).

**StopBench is not the first to ask the question.** The README says this.

## 4. Exact differentiation

Each of the following was searched for and not found:

1. **Uncovered categories.** No dedicated prompt-ablation study exists for **pronouns**,
   **conjunctions**, **prepositions as an isolated class**, **exception language** (`except`,
   `unless`, `other than`), **temporal language**, or **semantic redundancy / restated
   instructions**. v0.1 deliberately targets four of these rather than re-running the covered
   ones — while keeping `articles` as a **replication control**, because a pipeline that cannot
   reproduce a known ~1pp article effect is a broken pipeline.
2. **Category deletion outside knowledge-QA.** Every published deletion result is on MMLU,
   BABILong, LongBench-v2 or classification. There is **no** function-word-deletion result for
   coding, RAG, tool selection, **structured output**, or planning. Structured output is the most
   tractable: it has a deterministic pass/fail verifier, so the measurement is unambiguous. v0.1
   ships it.
3. **Instruction-side vs context-side ablation, compared.** LLM-Microscope ablates the *context*;
   PromptRobust and FormatSpread perturb the *instruction/format*. **No work found ablates the
   same category on both sides of the same prompt and compares.** Small, well-defined, cheap
   given the machinery, and genuinely unclaimed.
4. **A machine-readable per-category degradation matrix.** Everyone publishes a paper table.
   Nobody publishes a queryable, versioned, per-(model × category × task) result artifact.
   Infrastructure, not science — but real, and the part outsiders can extend.
5. **Any results-contribution mechanism at all.** Per §2, no major framework accepts third-party
   model results. If StopBench solves reproducible third-party submission, **that mechanism is
   arguably more novel than the measurement.**
6. **Category deletion at frontier scale.** No published article/stopword/punctuation-deletion
   result exists for a frontier-class model. A replication finding the effect *vanishes* at scale
   would itself be a real contribution — and is plausible, given the articles effect is only
   ~1 point at 8B.

## 5. Why someone would use this instead

- You want a reproducible, versioned dataset rather than a figure in a PDF.
- You want to contribute a result for your model without asking anyone's permission or
  spending the maintainer's API budget.
- You want per-category numbers with confidence intervals rather than a single headline.
- You want to know whether the effect holds on *your* task family, not on MMLU.

## 6. Research questions this makes askable

1. Does function-word deletion still matter at frontier scale, or does it vanish?
2. Is a model more sensitive to category deletion in its *instructions* or in its *context*?
3. Which categories are safe on structured-output tasks but dangerous on reasoning?
4. Is exception language (`unless`, `except`) measurably more load-bearing than negation?
5. How much of the measured effect is length, and how much is meaning?

## 7. Claims we MUST NOT make

| Forbidden claim | Why it is false | Source |
|---|---|---|
| "The first benchmark to ask how much language an LLM needs" | LLM-Microscope | arXiv:2502.15007 |
| "First to remove articles/punctuation/stopwords and measure" | LLM-Microscope | arXiv:2502.15007 |
| "First systematic prompt perturbation benchmark" | PromptBench/PromptRobust, C-BOD | arXiv:2306.04528, 2502.07445 |
| "Nobody has measured politeness / modals / ordering / formatting effects" | All occupied | see §2 |
| Any leaderboard row for a model we did not actually run | Fabrication | — |
| Any number without its N, repeats and interval | Violates our own reporting rules | — |

Also banned: "first ever", "the definitive benchmark", "state of the art".

## 8. Recommendation

**GO, with reduced claims and a deliberate release position.**

The measurement method is prior art and the README leads with that. StopBench's contribution is
**infrastructure and breadth, honestly labelled**: a versioned dataset, four genuinely uncovered
categories, both-sides comparison, statistics on every number, and a working submission path.

Two constraints that follow from this assessment and are binding on the implementation:

1. **Release last** in its family, so it can cite findings the sibling projects produced rather
   than launching on borrowed novelty.
2. **An empty leaderboard is mandatory over a fabricated one.** "No submissions yet — be the
   first" is infinitely better than a plausible-looking invented table, and submitted results
   must be labelled as **self-reported and schema-validated, not independently verified.** CI
   cannot re-run someone else's model, and pretending otherwise is how benchmarks lose trust.
