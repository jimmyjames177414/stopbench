# StopBench run `01M1J2V08W37T97ES2WD0AY1J8`

- **Model**: `mock` via `mock`
- **Params**: `{"max_tokens": 64, "temperature": 0.0}`
- **Dataset**: `qa-boolean/v1` (`sha256:90e234ddbc2f...`)
- **N items**: 20  **Repeats**: 2
- **Sides**: instruction, context  **Mode**: delete
- **Scorer**: exact_match:v1
- **Determinism**: stochastic
- **Control (noop) accuracy**: 72.50%

## Effects versus the control arm

| Intervention | Side | Accuracy | Effect (pp) | 95% CI (pp) | Verdict | p | p (Holm) | MDE (pp) | Mean token delta |
|---|---|---|---|---|---|---|---|---|---|
| `negation` | context | 55.00% | -17.50 | [-42.50, +7.50] | `null` | 0.2918 | 0.5835 | 37.03 | -0.6 |
| `negation` | instruction | 70.00% | -2.50 | [-10.00, +5.00] | `null` | 1.0000 | 1.0000 | 12.34 | -3.4 |

Effect is the paired per-item difference against the `noop` control over 20 items and 2 repeats. Intervals are 95% bootstrap percentile CIs over items. MDE is the smallest effect this run could have detected at 80% power.

**Verdict** is `effect` when the interval excludes zero; **`UNDERPOWERED`** when it does not and the arm's declared replication target is smaller than the MDE, which is not evidence of absence; and `null` otherwise. An arm with no declared target reports `null` meaning only *nothing larger than this run's MDE*, which is a weaker claim than *no effect*.
