from dataclasses import replace

import pytest

from rsi_framework.layer2_slow_rsi.replay_gate import (
    Feature, Gate, look_ahead_flags, paired_replay,
)
from rsi_framework.mock_data import episode_pnl, synthetic_tapes


GATE = Gate(min_sample_size=200)


def test_same_shocks_and_two_legs_of_costs(spec):
    changed = spec.revise(fee_per_contract=0.03, slippage_per_contract=0.03)
    left, right = episode_pnl(spec, changed)
    assert all(right[i] == pytest.approx(left[i] - 0.06) for i in left)
    assert (left, right) == episode_pnl(spec, changed)
    assert left != episode_pnl(spec, changed, seed=8)[0]
    assert list(synthetic_tapes()) == list(synthetic_tapes())
    with pytest.raises(ValueError):
        episode_pnl(spec, spec.revise(data_split={"replay": [0, 100]}))


@pytest.mark.parametrize("base, candidate", [
    ({}, {}), ({1: 1}, {2: 2}), ({1: 1, 2: 2}, {1: 1}),
    ({1: 1}, {1: 1, 2: 2}), ({1: 1, 3: 2}, {1: 1, 3: 2}),
    ({1: 1}, {1: float("nan")}), ({1: float("inf")}, {1: 1}),
])
def test_missing_or_invalid_episodes_raise(base, candidate):
    with pytest.raises(ValueError):
        paired_replay(base, candidate, GATE, trial_count=1)


def test_unclipped_higher_mean_fails_on_both_tails(spec):
    base, proposed = episode_pnl(spec, spec.revise(parameters={"execution": "sweep"}))
    result = paired_replay(base, proposed, GATE, trial_count=3)
    assert result.mean_difference > 0 and result.interval_ok and result.sample_ok
    assert result.candidate_worst == min(proposed.values()) < -8
    assert not result.worst_ok and not result.drawdown_ok
    assert not result.passed and len(result.reasons) == 2


def test_bootstrap_seed_and_numeric_chronology(spec):
    a, b = episode_pnl(spec, spec.revise(parameters={"execution": "patient"}))
    result = paired_replay(a, b, GATE, trial_count=3)
    assert result.passed and not result.reasons
    reordered = dict(reversed(list(a.items())))
    assert result == paired_replay(reordered, b, GATE, trial_count=3)
    other = paired_replay(a, b, replace(GATE, seed=18), trial_count=3)
    assert result.interval != other.interval


def test_drawdown_starts_at_zero_and_tolerance_is_inclusive():
    a = dict(enumerate([-3, 2, 2, 2, 2, 2]))
    b = dict(enumerate([-4, 4, 4, 4, 4, 4]))
    gate = Gate(6, drawdown_tolerance=1, worst_tolerance=1, block_length=2)
    result = paired_replay(a, b, gate, trial_count=1)
    assert (result.incumbent_drawdown, result.candidate_drawdown) == (3, 4)
    assert result.passed
    assert not paired_replay(a, b, replace(gate, worst_tolerance=0), trial_count=1).passed
    assert not paired_replay(a, b, replace(gate, drawdown_tolerance=0), trial_count=1).passed


def test_no_override_for_zero_lower_bound_or_too_few_days():
    a = dict(enumerate(range(20)))
    b = {i: x + 1 for i, x in a.items()}
    tie = paired_replay(a, a, Gate(20), trial_count=1)
    assert tie.interval == (0, 0) and not tie.interval_ok and not tie.passed
    short = paired_replay(a, b, Gate(21), trial_count=1)
    assert short.interval_ok and not short.sample_ok and not short.passed
    single = paired_replay({1: 1}, {1: 2}, Gate(2), trial_count=1)
    assert single.interval is None and not single.passed


def test_dsr_is_a_warning_separate_from_the_gate():
    base = dict(enumerate([-1, 1] * 50))
    candidate = {i: x + 0.25 for i, x in base.items()}
    first = paired_replay(base, candidate, Gate(100), trial_count=1)
    many = paired_replay(base, candidate, Gate(100), trial_count=10000)
    assert first.dsr > 0.95 and first.warning is None
    assert many.dsr < 0.95 and many.warning and many.trial_count == 10000
    assert first.passed and many.passed


def test_availability_and_latency_use_decision_clock():
    features = [Feature("late", 1, 4, 3), Feature("ready", 1, 3, 3)]
    flags = look_ahead_flags(features, replay_latency=0.1, assumed_latency=0.2)
    assert len(flags) == 2 and "latency" in flags[0] and "late" in flags[1]
    assert not look_ahead_flags(features[1:], replay_latency=0.2, assumed_latency=0.2)


@pytest.mark.parametrize("invalid", [
    {"min_sample_size": 1}, {"drawdown_tolerance": float("nan")},
    {"worst_tolerance": -1}, {"block_length": 0}, {"confidence": 1},
])
def test_invalid_gate(invalid):
    with pytest.raises(ValueError):
        replace(GATE, **invalid)


def test_win_majority_cannot_override_uncertain_mean():
    # Four wins per five days. The fifth day gives back all four gains.
    baseline = dict(enumerate([-5, 0, 0, 0, 0] * 12))
    proposed = dict(enumerate([-4, 1, 1, 1, -4] * 12))
    result = paired_replay(baseline, proposed, Gate(60, block_length=3), trial_count=1)
    assert result.worst_ok and result.drawdown_ok and result.sample_ok
    assert result.interval[0] < 0 < result.interval[1]
    assert not result.passed
