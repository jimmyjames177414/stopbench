# How a StopBench number is computed

Seven rules, taken from the CXS v0.1 spec that binds this project family, implemented in
`src/stopbench/stats.py`, and tested in `tests/test_stats.py`. They exist because a
deletion effect reported without them is not a finding, it is a vibe.

Method reference, cited rather than claimed: Miller, *Adding Error Bars to Evals: A
Statistical Approach to Language Model Evaluations*, [arXiv:2411.00640](https://arxiv.org/abs/2411.00640).

## 1. There is always a control arm

Every run includes a `noop` arm - the same items, the same repeats, the prompt untouched -
whether or not you asked for it. The reported effect is always

    effect = mean over items of (score with intervention - score without)

`score(intervention)` on its own is never printed as an effect. `build_report` raises if
the control arm is missing rather than falling back to something that looks similar.

## 2. There is always an interval

95% bootstrap percentile confidence interval, 10 000 resamples by default
(`--bootstrap-resamples`). **Items are resampled, not trials**, because items are the
independent unit: five repeats of the same item are five looks at one observation, not
five observations.

Intervals are printed to two decimal places in percentage points and are never rounded
away. `-23.78 [-32.00, -15.78]`, not `-24%`.

## 3. Everything is paired by item

Control and treatment run on the same items, and the statistic is the per-item difference.
Unpaired comparison wastes power and is not offered.

## 4. N travels with every number

`n_items` and `repeats` appear in every `Effect` object, in every rendered table's header,
and in the sentence under every table. A number without its N is not submittable:
`stopbench submit` rejects an effect missing `n_items`, `repeats`, `ci_low` or `ci_high`.

## 5. The minimum detectable effect is reported

    MDE = (z(0.975) + z(0.8)) * sd(paired differences) / sqrt(n)

This is the smallest true effect the run had an 80% chance of detecting. It is the
difference between "there is no effect here" and "we could not have seen one if there
were". A null result whose magnitude is below the MDE means **underpowered**, not
**absent**, and the README says so beside every null it prints.

When every item gives the same difference, the formula has no spread to work with and would
say zero. The report prints `n/a` instead (`null` in `report.json`), and an arm with a
declared target then counts as `UNDERPOWERED`: a few identical answers are not a run that
could have seen anything.

With 150 items the MDE on `qa-boolean` runs at roughly 3-12 percentage points depending on
how variable the per-item differences are. That is not small. A one-point article effect of
the kind LLM-Microscope reports is **below** what this dataset can resolve, which is a real
limitation of shipping 250 items and is listed as one.

## 0. What counts as a trial at all

Before any of the rules below apply, there is a prior question: did the trial resolve?

A provider error means the scorer never ran. There is no truthful pass/fail to record, and
scoring it zero puts a trial nobody resolved into the failure rate - a number computed over
a denominator that silently contains unresolved trials. That is precisely the error this
benchmark exists to expose in other people's evaluations, so shipping it here would be
self-refuting.

Since **CXS 0.1.1**, an unresolved trial is recorded as:

```json
{"trial_id": "...", "scorer": "exact_match:v1", "score": 0.0, "verdict": "error",
 "detail": {"reason": "provider error", "error": "..."}}
```

`verdict` is the field a reader must branch on. **`passed` is omitted entirely** - not set
to `false` - so a reader that understands only `passed` skips the record instead of
misreading it. `score` stays because the vendored schema requires it; it is a placeholder
on an unresolved record and StopBench's own aggregation never reads it.

Excluded trials are **removed from every denominator**, and the count travels beside the
numbers it changed: on the control line, in a dedicated table column, and in
`report.json` under `resolution` (`resolved_trials`, `excluded_trials`,
`excluded_by_arm`) plus `n_trials_resolved` / `n_trials_excluded` on every effect. There is
no way to reconstruct a rate from this file that quietly includes them.

### This changed what the numbers mean, between 0.1 and 0.1.1

Stated plainly, because it is a break in comparability rather than a cosmetic edit:

| | StopBench writing CXS 0.1 | StopBench writing CXS 0.1.1 |
|---|---|---|
| A provider error | `score: 0.0, passed: false` | `score: 0.0, verdict: "error"`, no `passed` |
| Counted as | a **failure** | **not counted at all** |
| Accuracy denominator | every trial attempted | trials that **resolved** |

**A run with errors will report a higher accuracy under 0.1.1 than the same raw data did
under 0.1**, because the failures it used to invent have been removed. The 0.1.1 number is
the correct one; the 0.1 number was a pass rate over a denominator containing trials that
never happened. On a run with no errors the two are identical.

Anything already submitted under 0.1 is still valid and still validates - the amendment is
additive and `stopbench submit` accepts both versions - but **do not compare an accuracy
from a 0.1 run that had errors against a 0.1.1 run.** Re-run
`stopbench report <dir> --write` over the raw trials to restate an old run on the new
basis; the raw records are append-only and were never lost.

## 5a. A flat result is labelled, not left to the reader

Reporting the MDE and hoping someone divides is not enough, so every arm carries a
`power_verdict`:

| Verdict | Means |
|---|---|
| `effect` | The interval excludes zero. Something moved. |
| **`UNDERPOWERED`** | The interval includes zero **and** the arm's declared replication target is smaller than the run's MDE. **Not evidence of absence** - the run could not have seen it either way. |
| `null` | The interval includes zero and there was nothing the run demonstrably failed to see. |

An arm may declare the published effect it exists to reproduce, in its YAML:

```yaml
replication_target_pp: 1.0
replication_target_source: >
  LLM-Microscope, arXiv:2502.15007: ~1 accuracy point on MMLU at 8B scale.
```

Only `articles` declares one, and at v0.1 it always comes back **`UNDERPOWERED`**. See
[`interventions.md`](interventions.md) for what that means for the whole benchmark: the
pipeline is currently **unvalidated against any known external effect**.

An arm with no declared target reports `null`, and the report says in writing that this
means only *nothing larger than this run's MDE*, not *no effect*. Without a smallest
effect of interest there is nothing to be underpowered against, and inventing one to make
the label look better would be worse than the weaker claim.

## 5b. The required N is computed, not estimated by feel

Inverting the MDE formula gives the item count that would resolve a target:

    n = ((z(0.975) + z(0.8)) * sd(paired differences) / target) ** 2

Every arm with a declared target prints it. Two things to hold on to:

- **It is conditioned on the variability that run observed.** A different model with
  different per-item variance needs a different N, so the number must always be quoted with
  the run it came from. The figure in the README comes from the synthetic offline demo and
  is labelled as such; it is an order-of-magnitude guide, not a specification.
- **It scales with the square** of the ratio. Halving the target quadruples the items. This
  is why reducing per-item variance is worth as much as collecting more data, and why
  "add a few more items" does not move the floor.

## 6. Multiplicity is corrected, and both numbers are shown

A run with six interventions on two sides tests twelve hypotheses. Raw p-values from a
two-sided paired permutation (sign-flip) test appear as `p`; Holm-Bonferroni step-down
adjusted values appear as `p (Holm)`. Both are labelled. Which one you should believe
depends on whether you had a pre-registered hypothesis, and that is your call, not ours.

The permutation test uses the standard Monte-Carlo correction `(k + 1) / (B + 1)`, so a
p-value is never reported as exactly zero. We did not observe `p = 0`; we observed
`p < 1/(B+1)`.

## 7. Length is reported because it cannot be removed

Deleting a category shortens the prompt. Every effect carries `mean_token_delta`, the
average change in estimated tokens on the ablated side. A large effect that coincides with
a large token delta may be about length rather than about meaning, and there is no honest
way to separate them from a deletion experiment alone. We report the confound; we do not
claim to control it.

The token estimator is words-plus-punctuation, not a provider tokenizer. That is
deliberate: it is stable across providers and versions, which is what makes a delta
comparable between two runs. It is labelled as an approximation everywhere it appears.

## Determinism is observed, not assumed

`manifest.determinism` is `deterministic` only when the temperature was zero **and** every
repeat of every item actually produced identical text **and** no call errored. Otherwise it
is `stochastic`. The spec forbids claiming determinism without having observed it, so the
check looks at the responses rather than at the request.

## What none of this fixes

- Self-reported submissions. We validate structure, not honesty.
- 250 items. The MDE is what it is.
- Two task families and English only.
- Deterministic scorers, so format-and-fact tasks rather than open generation.
- Five instruction frames on one dataset and four on the other, so instruction-side
  variance is measured across items but over a small pool of distinct instruction texts.
