import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from unittest.mock import Mock

import pytest

from rsi_framework.layer2_slow_rsi.registry import Registry
from rsi_framework.layer2_slow_rsi.replay_gate import Gate
from rsi_framework.mock_data import episode_pnl


DEADLINE = date(2026, 6, 30)
PLAN = Gate(200, drawdown_tolerance=1, worst_tolerance=0.5)


@pytest.fixture
def registry(tmp_path):
    return Registry(tmp_path / "journal.jsonl")


def register(registry, spec, key="patient"):
    return registry.register(
        key, hypothesis="Change timing", predicted_effect="Lower costs",
        gate=PLAN, worst_case="Miss trades", judge_by=DEADLINE, incumbent=spec,
    )


def test_registration_before_replay_and_final_verdict(registry, spec):
    candidate = spec.revise(parameters={"execution": "patient"})
    never = Mock()
    with pytest.raises(KeyError, match="Unregistered"):
        registry.evaluate("patient", spec, candidate, never)
    row = register(registry, spec)
    assert row.spec_hash == spec.content_hash and row.gate.min_sample_size == 200
    assert registry.trial_count == 1

    def replay(base, proposed):
        started = Registry(registry.path).get(row.id)
        assert row.registered_at < started.started_at and started.verdict is None
        assert started.candidate_hash == proposed.content_hash
        with pytest.raises(ValueError, match="already started"):
            registry.tighten(row.id, replace(PLAN, confidence=0.99))
        with pytest.raises(ValueError, match="already started"):
            registry.evaluate(row.id, base, proposed, never)
        return episode_pnl(base, proposed)

    result = registry.evaluate(row.id, spec, candidate, replay)
    saved = Registry(registry.path).get(row.id)
    assert saved.judged_at > saved.started_at
    assert result.passed and result == saved.result and saved.verdict == "PASS"
    with pytest.raises(ValueError, match="final"):
        registry.evaluate(row.id, spec, candidate, never)
    with pytest.raises(ValueError, match="final"):
        registry.tighten(row.id, replace(PLAN, min_sample_size=250))
    never.assert_not_called()


def test_duplicate_is_rejected_without_append(registry, spec):
    register(registry, spec)
    head = registry.head
    with pytest.raises(ValueError, match="Duplicate"):
        register(registry, spec)
    assert registry.head == head and registry.trial_count == 1


@pytest.mark.parametrize("change", [
    {"min_sample_size": 199}, {"confidence": 0.90}, {"block_length": 4},
    {"drawdown_tolerance": 1.1}, {"worst_tolerance": 0.6}, {"seed": 18},
    {"resamples": 3000}, {"min_sample_size": 300, "worst_tolerance": 1},
])
def test_cannot_relax_gate_or_change_resampling_plan(registry, spec, change):
    row = register(registry, spec)
    with pytest.raises(ValueError, match="stricter"):
        registry.tighten(row.id, replace(PLAN, **change))
    assert registry.get(row.id) == row


def test_tighter_gate_is_used_and_failure_counts(registry, spec):
    row = register(registry, spec)
    prefix = registry.path.read_bytes()
    stricter = replace(PLAN, min_sample_size=241, confidence=0.99, worst_tolerance=0)
    registry.tighten(row.id, stricter)
    assert registry.path.read_bytes().startswith(prefix)
    register(registry, spec, "other")
    candidate = spec.revise(parameters={"execution": "patient"})
    result = registry.evaluate(row.id, spec, candidate, episode_pnl)
    assert not result.sample_ok and not result.passed
    saved = Registry(registry.path)
    assert saved.get(row.id).gate == stricter
    assert saved.get(row.id).verdict == "FAIL"
    assert result.trial_count == saved.trial_count == 2
    with pytest.raises(ValueError, match="final"):
        saved.evaluate(row.id, spec, candidate, episode_pnl)
    assert saved.overdue(DEADLINE) == []
    assert saved.overdue(date(2026, 7, 1)) == [saved.get("other")]


def test_invalid_replay_cannot_be_retried_as_a_fresh_trial(registry, spec):
    row = register(registry, spec)
    candidate = spec.revise(name="Invalid replay")
    with pytest.raises(ValueError, match="episode id"):
        registry.evaluate(row.id, spec, candidate, lambda *_: ({1: 1}, {2: 1}))
    saved = registry.get(row.id)
    assert saved.verdict == "FAIL" and saved.error == "ValueError"
    assert registry.verify_integrity() and registry.trial_count == 1
    with pytest.raises(ValueError, match="final"):
        registry.evaluate(row.id, spec, candidate, episode_pnl)


def test_wrong_incumbent_or_parent_never_runs_replay(registry, spec):
    row = register(registry, spec)
    different = spec.revise(name="Different")
    child = different.revise(name="Child")
    replay = Mock()
    with pytest.raises(ValueError, match="Incumbent"):
        registry.evaluate(row.id, different, child, replay)
    with pytest.raises(ValueError, match="directly"):
        registry.evaluate(row.id, spec, child, replay)
    replay.assert_not_called()
    assert registry.get(row.id).started_at is None


def test_hash_chain_tamper_detection_and_refusal_to_append(registry, spec):
    register(registry, spec)
    register(registry, spec, "second")
    lines = registry.path.read_bytes().splitlines(keepends=True)
    first, second = map(json.loads, lines)
    assert second["previous_hash"] == first["hash"]
    assert registry.verify_integrity()
    registry.path.write_bytes(lines[0].replace(b"Lower", b"Higher") + lines[1])
    assert not registry.verify_integrity()
    with pytest.raises(ValueError, match="hash chain"):
        register(registry, spec, "third")
    registry.path.write_bytes(lines[1])
    assert not registry.verify_integrity()


def test_trusted_head_detects_clean_suffix_removal(registry, spec):
    register(registry, spec)
    prefix = registry.path.read_bytes()
    register(registry, spec, "second")
    head = registry.head
    assert registry.verify_integrity(head)
    registry.path.write_bytes(prefix)
    assert not Registry(registry.path).verify_integrity(head)


def test_failed_replace_leaves_previous_registry_intact(registry, spec, monkeypatch):
    register(registry, spec)
    head = registry.head
    monkeypatch.setattr("os.replace", Mock(side_effect=OSError("Interrupted write")))
    with pytest.raises(OSError):
        register(registry, spec, "second")
    assert registry.verify_integrity(head) and registry.trial_count == 1


def test_independent_writers_preserve_all_registrations(registry, spec):
    def write(i):
        return register(Registry(registry.path), spec, f"trial-{i}")

    with ThreadPoolExecutor(max_workers=4) as workers:
        rows = list(workers.map(write, range(12)))
    assert registry.trial_count == 12
    assert registry.verify_integrity()
    assert sorted(r.registered_at for r in rows) == list(range(1, 13))


def test_identical_missing_final_day_cannot_escape_detection(registry, spec):
    row = register(registry, spec)

    def truncated(base, proposed):
        a, b = episode_pnl(base, proposed)
        del a[599], b[599]
        return a, b

    with pytest.raises(ValueError, match="declared replay window"):
        registry.evaluate(row.id, spec, spec.revise(name="Shortened"), truncated)
    assert registry.get(row.id).verdict == "FAIL"


def test_lost_journal_cannot_silently_reuse_id(registry, spec):
    register(registry, spec)
    registry.path.write_bytes(b"")
    assert not registry.verify_integrity()
    with pytest.raises(ValueError, match="lost"):
        register(registry, spec)
