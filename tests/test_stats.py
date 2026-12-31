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


# --------------------------------------------------------------------------------------
# Power verdicts: telling "no effect" apart from "we could not have seen one"
# --------------------------------------------------------------------------------------


def test_an_interval_excluding_zero_is_an_effect() -> None:
    assert stats.classify(ci_low=-0.32, ci_high=-0.15, mde=0.11, target=None) == "effect"
    assert stats.classify(ci_low=0.02, ci_high=0.09, mde=0.11, target=0.01) == "effect"


def test_a_flat_result_below_its_declared_target_is_underpowered_not_null() -> None:
    """The whole point. A target of 1pp under an MDE of 5pp is unresolvable, and calling
    that a null would claim a replication the run did not perform."""
    assert stats.classify(ci_low=-0.011, ci_high=0.06, mde=0.0493, target=0.01) == "underpowered"


def test_a_flat_result_the_run_could_have_resolved_is_a_null() -> None:
    assert stats.classify(ci_low=-0.004, ci_high=0.004, mde=0.005, target=0.01) == "null"


def test_a_flat_result_with_no_declared_target_is_a_null() -> None:
    """There is nothing to be underpowered against, so the weaker label is the honest one."""
    assert stats.classify(ci_low=-0.05, ci_high=0.05, mde=0.09, target=None) == "null"


def test_items_needed_inverts_the_mde_formula() -> None:
    differences = [1.0, 0.0] * 60
    sd = stats.stdev(differences)
    needed = stats.items_needed_for(0.01, sd)
    assert needed is not None
    # Feeding that N back through the MDE formula lands on the target, within rounding.
    achieved = (stats.Z_ALPHA_TWO_SIDED + stats.Z_POWER_80) * sd / math.sqrt(needed)
    assert achieved == pytest.approx(0.01, rel=1e-3)


def test_items_needed_grows_with_the_square_of_the_ratio() -> None:
    """Halving the target quadruples the items, which is why 'add a few more' does not work."""
    coarse = stats.items_needed_for(0.02, 0.2)
    fine = stats.items_needed_for(0.01, 0.2)
    assert coarse is not None
    assert fine is not None
    assert fine / coarse == pytest.approx(4.0, rel=0.01)


def test_items_needed_is_undefined_without_variance_or_target() -> None:
    assert stats.items_needed_for(0.01, 0.0) is None
    assert stats.items_needed_for(0.0, 0.2) is None


def test_estimate_labels_an_unresolvable_target_and_prints_the_required_n() -> None:
    control = {f"i{n}": float(n % 2) for n in range(60)}
    treatment = {f"i{n}": float((n + 1) % 2) for n in range(60)}
    effect = stats.estimate(
        arm="articles@context",
        intervention_id="articles",
        side="context",
        control=control,
        treatment=treatment,
        repeats=3,
        token_deltas=[-2] * 60,
        resamples=400,
        seed=1,
        replication_target=0.01,
        replication_target_source="LLM-Microscope, arXiv:2502.15007",
    )
    assert effect.replication_target == 0.01
    assert effect.mde > effect.replication_target
    assert effect.power_verdict == "underpowered"
    assert effect.n_for_target is not None
    assert effect.n_for_target > effect.n_items
    assert effect.to_dict()["power_verdict"] == "underpowered"


def test_identical_answers_do_not_make_a_run_infinitely_sensitive() -> None:
    """22 right with and without articles once printed MDE 0.00 and called the 1 pp target
    resolvable. The README promises UNDERPOWERED, never null."""
    control = {f"i{n}": 1.0 for n in range(22)}
    effect = stats.estimate(
        arm="articles@context",
        intervention_id="articles",
        side="context",
        control=control,
        treatment=dict(control),
        repeats=1,
        token_deltas=[-2] * 22,
        resamples=200,
        replication_target=0.01,
        replication_target_source="LLM-Microscope, arXiv:2502.15007",
    )
    assert effect.power_verdict == "underpowered"
    assert effect.to_dict()["mde"] is None
    assert effect.n_for_target is None
    # The same difference reached by two roads differs in its last bit; that is not spread.
    assert stats.stdev([1.0 - 0.8, 0.6 - 0.4]) == 0.0


def test_estimate_without_a_target_reports_no_required_n() -> None:
    control = {f"i{n}": 1.0 for n in range(20)}
    effect = stats.estimate(
        arm="temporal@context",
        intervention_id="temporal",
        side="context",
        control=control,
        treatment=dict(control),
        repeats=1,
        token_deltas=[0] * 20,
        resamples=200,
        seed=1,
    )
    assert effect.replication_target is None
    assert effect.n_for_target is None
    assert effect.power_verdict == "null"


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
