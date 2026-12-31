"""The statistics the CXS spec makes binding on every project in this family.

Seven rules, and all seven are implemented here rather than left to the reader:

1. **Always report a control arm.** Effect is ``score(intervention) - score(noop)``.
2. **Always report an interval.** Bootstrap percentile CI, 10 000 resamples by default,
   resampling *items*, because items are the independent unit and trials within an item
   are not.
3. **Paired by item.** Control and treatment run on the same items and we take the paired
   difference. Unpaired comparison is not offered.
4. **State N.** ``n_items`` and ``repeats`` travel with every number.
5. **Report the MDE.** Without it, "no effect" and "underpowered" look identical.
6. **Multiplicity.** Holm-adjusted p-values alongside the raw ones, both labelled.
7. **Never round a CI away.**

Method reference, cited rather than claimed: Miller, *Adding Error Bars to Evals*,
arXiv:2411.00640.

Pure standard library on purpose: no numpy, so ``pip install stopbench`` stays small and
the arithmetic is auditable by reading it.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Literal

#: Two-sided normal quantile at alpha = 0.05.
Z_ALPHA_TWO_SIDED = 1.959963984540054
#: Normal quantile for 80% power.
Z_POWER_80 = 0.8416212335729143

#: What a flat result actually means. Distinct from CXS ``Outcome.verdict``, which is
#: about whether one trial passed; this is about whether the run could have seen anything.
#:
#: ``effect``       - the interval excludes zero. Something moved.
#: ``null``         - the interval includes zero and the run could resolve the effect it
#:                    set out to detect. Absence of an effect of that size.
#: ``underpowered`` - the interval includes zero and the effect the arm exists to detect
#:                    is SMALLER than this run's MDE. **Not** evidence of absence: the
#:                    run could not have seen it either way.
#:
#: The third value is the whole point. A benchmark that prints a small flat number and
#: calls it agreement with the literature is claiming a replication it did not perform.
PowerVerdict = Literal["effect", "null", "underpowered"]


@dataclass(frozen=True)
class Effect:
    """One arm's effect versus the control, with everything needed to read it."""

    arm: str
    intervention_id: str
    side: str | None
    n_items: int
    repeats: int
    control_mean: float
    treatment_mean: float
    effect: float
    ci_low: float
    ci_high: float
    p_value: float
    p_holm: float
    mde: float
    sd_diff: float
    mean_token_delta: float
    bootstrap_resamples: int
    #: Trials that actually resolved and therefore entered this number, and trials
    #: dropped because they never resolved. Both travel with the effect so nobody can
    #: reconstruct a rate that quietly includes the second.
    n_trials_resolved: int = 0
    n_trials_excluded: int = 0
    power_verdict: PowerVerdict = "null"
    #: The externally published effect this arm exists to reproduce, in score units
    #: (0.01 == 1 accuracy point). ``None`` for arms with no published target, whose
    #: ``null`` therefore means only 'nothing larger than the MDE'.
    replication_target: float | None = None
    replication_target_source: str | None = None
    #: Items needed to resolve ``replication_target`` at 80% power, given the
    #: variability actually observed in this run.
    n_for_target: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "arm": self.arm,
            "intervention_id": self.intervention_id,
            "side": self.side,
            "n_items": self.n_items,
            "repeats": self.repeats,
            "control_mean": self.control_mean,
            "treatment_mean": self.treatment_mean,
            "effect": self.effect,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "p_value": self.p_value,
            "p_holm": self.p_holm,
            # JSON has no infinity: null means this run cannot say what it could detect.
            "mde": self.mde if math.isfinite(self.mde) else None,
            "sd_diff": self.sd_diff,
            "mean_token_delta": self.mean_token_delta,
            "bootstrap_resamples": self.bootstrap_resamples,
            "n_trials_resolved": self.n_trials_resolved,
            "n_trials_excluded": self.n_trials_excluded,
            "power_verdict": self.power_verdict,
            "replication_target": self.replication_target,
            "replication_target_source": self.replication_target_source,
            "n_for_target": self.n_for_target,
        }


def mean(values: list[float]) -> float:
    return math.fsum(values) / len(values) if values else 0.0


def stdev(values: list[float]) -> float:
    """Sample standard deviation. Zero for fewer than two values, or values all alike.

    The tolerance is for differences of rates: 1.0 - 0.8 and 0.6 - 0.4 are the same
    difference, and the last bit of a float must not pass for spread.
    """
    if len(values) < 2 or max(values) - min(values) < 1e-9:
        return 0.0
    average = mean(values)
    variance = math.fsum((value - average) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance)


def paired_differences(
    control: dict[str, float], treatment: dict[str, float]
) -> tuple[list[float], list[str]]:
    """Per-item ``treatment - control``, over the items present in both arms.

    Returns the differences and the item ids they belong to, in a stable order, so a
    bootstrap resamples the same universe every time.
    """
    shared = sorted(set(control) & set(treatment))
    return [treatment[item] - control[item] for item in shared], shared


def bootstrap_ci(
    differences: list[float],
    *,
    resamples: int = 10_000,
    alpha: float = 0.05,
    seed: int = 7,
) -> tuple[float, float]:
    """Percentile bootstrap CI for the mean paired difference, resampling items."""
    n = len(differences)
    if n == 0:
        return (0.0, 0.0)
    if n == 1:
        return (differences[0], differences[0])
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(resamples):
        sample = rng.choices(differences, k=n)
        means.append(math.fsum(sample) / n)
    means.sort()
    low_index = math.floor((alpha / 2) * resamples)
    high_index = min(resamples - 1, math.ceil((1 - alpha / 2) * resamples) - 1)
    return (means[low_index], means[high_index])


def permutation_p_value(
    differences: list[float],
    *,
    permutations: int = 10_000,
    seed: int = 7,
) -> float:
    """Two-sided paired permutation (sign-flip) test on the mean difference.

    The ``+1`` in numerator and denominator is the standard Monte-Carlo correction: it
    keeps the p-value from ever being reported as exactly zero, which it is not.
    """
    n = len(differences)
    if n == 0:
        return 1.0
    observed = abs(math.fsum(differences) / n)
    if observed == 0.0:
        return 1.0
    rng = random.Random(seed)
    at_least_as_extreme = 0
    for _ in range(permutations):
        total = math.fsum(value if rng.getrandbits(1) else -value for value in differences)
        if abs(total / n) >= observed:
            at_least_as_extreme += 1
    return (at_least_as_extreme + 1) / (permutations + 1)


def minimum_detectable_effect(
    differences: list[float],
    *,
    alpha_z: float = Z_ALPHA_TWO_SIDED,
    power_z: float = Z_POWER_80,
) -> float:
    """Smallest effect this run could have detected, at 80% power.

    ``(z_alpha + z_power) * sd(diff) / sqrt(n)``. Report it beside every null result, or
    a reader cannot tell "there is no effect" from "we could not have seen one".

    Infinite when the items show no spread at all. The formula would give zero there, and
    a handful of identical answers cannot detect an arbitrarily small effect.
    """
    sd = stdev(differences)
    if sd == 0.0:
        return float("inf")
    return (alpha_z + power_z) * sd / math.sqrt(len(differences))


def items_needed_for(target: float, sd: float) -> int | None:
    """How many items would be needed to resolve ``target`` at 80% power.

    The MDE formula inverted: ``n = ((z_alpha + z_power) * sd / target) ** 2``.

    ``sd`` is the standard deviation of the paired per-item differences **actually
    observed in this run**, so the answer is an estimate conditioned on that run's
    variability, not a universal constant. A different model with a different variance
    needs a different N, and the number should always be quoted with the run it came
    from. Returns ``None`` when there is no target or no observed variance to work from.
    """
    if target <= 0 or sd <= 0:
        return None
    return math.ceil(((Z_ALPHA_TWO_SIDED + Z_POWER_80) * sd / target) ** 2)


def classify(*, ci_low: float, ci_high: float, mde: float, target: float | None) -> PowerVerdict:
    """Decide whether a flat result is a null or merely unresolvable.

    A result is only evidence of absence if the run could have detected the effect it was
    looking for. Without a declared target there is nothing to be underpowered *against*,
    so such arms report ``null``, which then means no more than "nothing larger than this
    run's MDE" - a weaker claim, and one the report says out loud.
    """
    if ci_low > 0.0 or ci_high < 0.0:
        return "effect"
    if target is not None and mde > target:
        return "underpowered"
    return "null"


def holm_adjust(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni step-down adjustment, preserving input order.

    Adjusted values are made monotone and clipped at 1.0, which is what makes them
    directly comparable to an unadjusted 0.05 threshold.
    """
    m = len(p_values)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda index: p_values[index])
    adjusted = [0.0] * m
    running = 0.0
    for rank, index in enumerate(order):
        candidate = (m - rank) * p_values[index]
        running = max(running, candidate)
        adjusted[index] = min(1.0, running)
    return adjusted


def estimate(
    *,
    arm: str,
    intervention_id: str,
    side: str | None,
    control: dict[str, float],
    treatment: dict[str, float],
    repeats: int,
    token_deltas: list[int],
    resamples: int = 10_000,
    seed: int = 7,
    replication_target: float | None = None,
    replication_target_source: str | None = None,
    n_trials_resolved: int = 0,
    n_trials_excluded: int = 0,
) -> Effect:
    """Full paired estimate for one arm. ``p_holm`` is filled in later by :func:`apply_holm`."""
    differences, items = paired_differences(control, treatment)
    ci_low, ci_high = bootstrap_ci(differences, resamples=resamples, seed=seed)
    p_value = permutation_p_value(differences, permutations=resamples, seed=seed + 1)
    mde = minimum_detectable_effect(differences)
    sd_diff = stdev(differences)
    return Effect(
        arm=arm,
        intervention_id=intervention_id,
        side=side,
        n_items=len(items),
        repeats=repeats,
        control_mean=mean([control[item] for item in items]),
        treatment_mean=mean([treatment[item] for item in items]),
        effect=mean(differences),
        ci_low=ci_low,
        ci_high=ci_high,
        p_value=p_value,
        p_holm=p_value,
        mde=mde,
        sd_diff=sd_diff,
        mean_token_delta=mean([float(delta) for delta in token_deltas]),
        bootstrap_resamples=resamples,
        n_trials_resolved=n_trials_resolved,
        n_trials_excluded=n_trials_excluded,
        power_verdict=classify(ci_low=ci_low, ci_high=ci_high, mde=mde, target=replication_target),
        replication_target=replication_target,
        replication_target_source=replication_target_source,
        n_for_target=(
            items_needed_for(replication_target, sd_diff)
            if replication_target is not None
            else None
        ),
    )


def apply_holm(effects: list[Effect]) -> list[Effect]:
    """Return the same effects with ``p_holm`` filled in across the whole family."""
    adjusted = holm_adjust([effect.p_value for effect in effects])
    return [
        Effect(**{**effect.__dict__, "p_holm": value})
        for effect, value in zip(effects, adjusted, strict=True)
    ]
