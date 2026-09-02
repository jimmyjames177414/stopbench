---
title: "Grow qa-boolean until the articles replication control can actually resolve 1 pp"
labels: help-wanted, dataset, statistics
---

# Grow `qa-boolean` until the replication control works

This is the largest single thing wrong with StopBench v0.1, and it is a plan error rather
than an implementation one.

## The problem

`articles` ships as a **replication target**: an arm whose job is to reproduce
LLM-Microscope's published article-removal effect of roughly **1 accuracy point**
([arXiv:2502.15007](https://arxiv.org/abs/2502.15007)), so that a run which comes back
wrong is visibly wrong.

With 150 `qa-boolean` items the minimum detectable effect is roughly **3 to 12 points**
depending on how variable the per-item differences are. **The target is below the floor.**
The arm cannot resolve the number it exists to resolve, so:

- it reports **`UNDERPOWERED`**, never `null` - the machinery enforces this, see
  `stopbench.stats.classify`;
- and **the pipeline is unvalidated against any known external effect.** Nothing StopBench
  currently reports is corroborated by an independent published measurement.

## The number

Every run computes what it would take, from the variability it actually observed:

```
n = ((z(0.975) + z(0.8)) * sd(paired differences) / target) ** 2
```

On the committed offline demo that comes out at roughly **3,600 items** on the context
side and **4,000** on the instruction side, against the 150 shipped. Both numbers appear in
the rendered report and in the README, and both are recomputed on every run rather than
being written down anywhere by hand.

Two caveats worth keeping in front of you:

- The demo's `sd` is a property of the **synthetic fixture**, not of a language model. A
  real model will have different per-item variance and therefore a different required N.
  Run `stopbench run --dataset qa-boolean --interventions articles` against a real endpoint
  and read the number that run prints; do not plan against the fixture's figure.
- Required N grows with the **square** of the ratio. Halving the target quadruples the
  items. This is why "just add a few more items" does not help.

## What to do

Author enough additional `qa-boolean` items to reach the N that a real run reports, in a
new `data/qa-boolean/v2/` directory. **Do not edit `v1`**: it is hash-pinned, and editing
it silently invalidates every result anyone has already submitted against it.

Everything in [`CONTRIBUTING.md`](../../CONTRIBUTING.md) about dataset contributions
applies, and none of it is negotiable at this scale:

- **Self-authored.** Nothing copied from MMLU, BoolQ, BABILong or any other benchmark. At
  four thousand items the temptation to scrape something is enormous; that would import a
  licence problem and a contamination problem in one move and would destroy the only thing
  this dataset currently has going for it.
- **`PROVENANCE.md`** to the same standard as v1: who, when, how, and an honest
  contamination statement. If the items are AI-drafted, say so, as v1 does.
- **Preserve v1's structure**, which the tests assert and which is load-bearing:
  half negation-bearing; balanced 50/50 on the answer; and crucially the off-diagonal mass
  that keeps marker-spotting at 73.3% rather than 100%. A larger dataset that is
  *easier* buys nothing.
- **Re-pin**: `stopbench pin-dataset qa-boolean --dataset-version v2`.

## Smaller contributions that genuinely help

This does not have to be one heroic pull request, and it should not be:

1. **A few hundred items at a time**, each PR self-contained with its provenance. The
   required N is a target, not a gate.
2. **Reduce the variance instead of raising N.** Required items scale with `sd**2`, so
   anything that makes per-item differences less noisy is worth as much as more data:
   more repeats per item, less ambiguous phrasing, removing items whose answer is
   genuinely arguable. A variance analysis of v1 pointing at which items are noisiest
   would be a valuable PR on its own and needs no new writing at all.
3. **Check the arithmetic.** `items_needed_for` inverts the MDE formula and assumes the
   normal approximation. If that assumption is wrong at this effect size, say so - being
   told our power calculation is naive is worth more to this project than 500 items.

## Done when

- A real run against a real model reports `articles` as `null` rather than
  **`UNDERPOWERED`**, meaning the declared 1 pp target sits at or above that run's MDE.
- The README and `docs/interventions.md` are updated to say the pipeline is now validated
  against a known external effect - and to state whether the measured value actually
  agreed with the published one, including if it did not.
