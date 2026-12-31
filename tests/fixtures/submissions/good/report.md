# StopBench run `01MB72Q7Z9R0AHFMVQN4GEE9D6`

- **Model**: `mock` via `mock`
- **Params**: `{"max_tokens": 64, "temperature": 0.0}`
- **Dataset**: `qa-boolean/v1` (`sha256:90e234ddbc2f...`)
- **N items**: 150  **Repeats**: 2
- **Sides**: instruction, context  **Mode**: delete
- **Scorer**: exact_match:v1
- **Determinism**: stochastic
- **Control (noop) accuracy**: 71.33%

## Effects versus the control arm

| Intervention | Side | Accuracy | Effect (pp) | 95% CI (pp) | Verdict | p | p (Holm) | MDE (pp) | Mean token delta |
|---|---|---|---|---|---|---|---|---|---|
| `negation` | context | 47.00% | -24.33 | [-33.00, -16.00] | `effect` | 0.0001 | 0.0002 | 12.20 | -0.5 |
| `negation` | instruction | 72.33% | +1.00 | [-3.00, +5.00] | `null` | 0.7467 | 0.7467 | 5.69 | -3.4 |

Effect is the paired per-item difference against the `noop` control over 150 items and 2 repeats. Intervals are 95% bootstrap percentile CIs over items. MDE is the smallest effect this run could have detected at 80% power.

**Verdict** is `effect` when the interval excludes zero; **`UNDERPOWERED`** when it does not and the arm's declared replication target is smaller than the MDE, which is not evidence of absence; and `null` otherwise. An arm with no declared target reports `null` meaning only *nothing larger than this run's MDE*, which is a weaker claim than *no effect*.
