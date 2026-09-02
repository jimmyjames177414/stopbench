"""The statistics rules the CXS spec makes binding.

These tests are the reason the numbers in a report are worth reading. In particular, the
first one exists because a report that will happily print an effect without a control arm
is a report that will eventually print a wrong one.
"""

from __future__ import annotations

import math

import pytest

from stopbench import stats
from stopbench.report import build_report
from stopbench.types import RunManifest


def test_paired_differences_use_only_shared_items() -> None:
    differences, items = stats.paired_differences(
        {"a": 1.0, "b": 0.0, "c": 1.0}, {"a": 0.0, "b": 0.0, "d": 1.0}
    )
    assert items == ["a", "b"]
    assert differences == [-1.0, 0.0]


def test_bootstrap_ci_brackets_a_clear_effect_and_excludes_zero() -> None:
    differences = [-1.0] * 40 + [0.0] * 10
    low, high = stats.bootstrap_ci(differences, resamples=2000, seed=3)
    assert low <= stats.mean(differences) <= high
    assert high < 0.0


def test_bootstrap_ci_of_a_null_effect_straddles_zero() -> None:
    differences = [1.0, -1.0] * 25
    low, high = stats.bootstrap_ci(differences, resamples=2000, seed=3)
    assert low < 0.0 < high


def test_bootstrap_ci_is_reproducible_for_a_given_seed() -> None:
    differences = [0.3, -0.1, 0.7, -0.4, 0.2, 0.0, 0.9, -0.6]
    assert stats.bootstrap_ci(differences, resamples=500, seed=11) == stats.bootstrap_ci(
        differences, resamples=500, seed=11
    )


def test_bootstrap_ci_handles_degenerate_inputs() -> None:
    assert stats.bootstrap_ci([]) == (0.0, 0.0)
    assert stats.bootstrap_ci([0.4]) == (0.4, 0.4)


def test_permutation_p_value_is_small_for_a_real_effect() -> None:
    assert stats.permutation_p_value([-1.0] * 30, permutations=2000, seed=5) < 0.01


def test_permutation_p_value_is_large_for_no_effect() -> None:
    assert stats.permutation_p_value([1.0, -1.0] * 20, permutations=2000, seed=5) > 0.5


def test_permutation_p_value_is_never_exactly_zero() -> None:
    """The Monte-Carlo +1 correction: we did not observe p = 0, we observed p < 1/(B+1)."""
    assert stats.permutation_p_value([-1.0] * 60, permutations=1000, seed=5) > 0.0


def test_mde_shrinks_as_items_are_added() -> None:
    small = [1.0, 0.0] * 10
    large = [1.0, 0.0] * 100
    assert stats.minimum_detectable_effect(large) < stats.minimum_detectable_effect(small)


def test_mde_is_infinite_when_there_is_nothing_to_detect_with() -> None:
    assert math.isinf(stats.minimum_detectable_effect([0.5]))


def test_holm_is_monotone_bounded_and_order_preserving() -> None:
    adjusted = stats.holm_adjust([0.001, 0.04, 0.03, 0.9])
    assert all(0.0 <= value <= 1.0 for value in adjusted)
    assert adjusted[0] < adjusted[2] <= adjusted[1] <= adjusted[3]
    assert all(a >= r for a, r in zip(adjusted, [0.001, 0.04, 0.03, 0.9], strict=True))


def test_holm_of_nothing_is_nothing() -> None:
    assert stats.holm_adjust([]) == []


def test_estimate_reports_n_repeats_and_an_interval() -> None:
    control = {f"i{n}": 1.0 for n in range(30)}
    treatment = {f"i{n}": 0.0 for n in range(30)}
    effect = stats.estimate(
        arm="negation@context",
        intervention_id="negation",
        side="context",
        control=control,
        treatment=treatment,
        repeats=5,
        token_deltas=[-3] * 30,
        resamples=500,
        seed=1,
    )
    assert effect.n_items == 30
    assert effect.repeats == 5
    assert effect.effect == pytest.approx(-1.0)
    assert effect.ci_low <= effect.effect <= effect.ci_high
    assert effect.mean_token_delta == pytest.approx(-3.0)
    assert set(effect.to_dict()) >= {"ci_low", "ci_high", "n_items", "repeats", "mde", "p_holm"}


def test_a_report_without_a_control_arm_is_refused() -> None:
    """An effect size without a control is not an effect size, and this raises rather
    than quietly reporting the treatment mean as if it were one."""
    manifest = RunManifest(
        experiment_id="x",
        tool={"name": "stopbench", "version": "0.1.0"},
        models=[],
        interventions=[],
        dataset={},
        scorer="exact_match:v1",
        repeats=1,
        seed=7,
        determinism="stochastic",
        cache={},
        totals={},
        environment={},
        sides=["context"],
        mode="delete",
        word_lists={},
    )
    with pytest.raises(ValueError, match="control arm"):
        build_report(manifest, [], [], {})
