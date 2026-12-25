"""Paired replay on ordered, unclipped net PnL. One synthetic day per episode."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from math import e, isfinite, sqrt
from random import Random
from statistics import NormalDist, fmean, stdev

Episodes = Mapping[int, float]


@dataclass(frozen=True, slots=True)
class Gate:
    min_sample_size: int
    drawdown_tolerance: float = 0.0
    worst_tolerance: float = 0.0
    confidence: float = 0.95
    block_length: int = 5
    resamples: int = 2500
    seed: int = 17

    def __post_init__(self):
        for value in (self.min_sample_size, self.block_length, self.resamples, self.seed):
            if type(value) is not int:
                raise TypeError("Sample size, block length, resamples and seed must be integers")
        if self.min_sample_size < 2 or self.block_length < 1 or self.resamples < 2:
            raise ValueError("Need at least two samples and resamples and a positive block length")
        for value in (self.drawdown_tolerance, self.worst_tolerance, self.confidence):
            if type(value) not in (int, float) or not isfinite(value) or value < 0:
                raise ValueError("Invalid tolerance or confidence")
        if not 0 < self.confidence < 1:
            raise ValueError("Confidence must lie strictly between zero and one")

    def stricter_than(self, old: "Gate") -> bool:
        """Changing the resampling plan could change a verdict in either direction."""
        return (
            self != old
            and self.seed == old.seed
            and self.resamples == old.resamples
            and self.block_length == old.block_length
            and self.min_sample_size >= old.min_sample_size
            and self.confidence >= old.confidence
            and self.drawdown_tolerance <= old.drawdown_tolerance
            and self.worst_tolerance <= old.worst_tolerance
        )


@dataclass(frozen=True, slots=True)
class GateResult:
    sample_size: int
    trial_count: int
    mean_difference: float
    interval: tuple[float, float] | None
    incumbent_drawdown: float
    candidate_drawdown: float
    incumbent_worst: float
    candidate_worst: float
    interval_ok: bool
    drawdown_ok: bool
    worst_ok: bool
    sample_ok: bool
    dsr: float | None
    warning: str | None

    @property
    def reasons(self) -> tuple[str, ...]:
        checks = (
            (self.interval_ok, "Insufficient blocks" if self.interval is None else "CI lower bound <= 0"),
            (self.drawdown_ok, "Drawdown increased beyond tolerance"),
            (self.worst_ok, "Worst day deteriorated beyond tolerance"),
            (self.sample_ok, "Below declared sample size"),
        )
        return tuple(reason for ok, reason in checks if not ok)

    @property
    def passed(self) -> bool:
        return not self.reasons


def _bootstrap(deltas: Sequence[float], gate: Gate) -> tuple[float, float] | None:
    """Moving-block percentile interval, trimming the final block to exactly n."""
    n, length = len(deltas), gate.block_length
    if n <= length:
        return None  # No variation in block starts.
    rng = Random(gate.seed)
    means = []
    for _ in range(gate.resamples):
        sample = []
        for offset in range(0, n, length):
            start = rng.randrange(n - length + 1)
            sample.extend(deltas[start:start + min(length, n - offset)])
        means.append(fmean(sample))
    means.sort()
    tail = int((1 - gate.confidence) * gate.resamples / 2)
    return means[tail], means[-1 - tail]


def _drawdown(pnl: Sequence[float]) -> float:
    """Largest peak-to-trough loss in currency units, including the starting equity."""
    equity = high = loss = 0.0
    for change in pnl:
        equity += change
        high = max(equity, high)
        loss = max(loss, high - equity)
    return loss


def deflated_sharpe(pnl: Sequence[float], trial_count: int) -> float | None:
    """Approximate probability that per-episode Sharpe beats a null search maximum.

    Assume independent trials with null Sharpe SD 1/sqrt(T-1). Approximate the
    expected maximum with two normal quantiles weighted by Euler's constant.
    Adjust the observed Sharpe standard error for skew and raw kurtosis. This
    diagnostic ignores serial dependence and correlation among strategies.
    """
    if type(trial_count) is not int or trial_count < 1:
        raise ValueError("Trial count must be a positive integer")
    n = len(pnl)
    if n < 2 or (sd := stdev(pnl)) == 0:
        return None
    normal = NormalDist()
    benchmark = 0.0
    if trial_count > 1:
        gamma = 0.5772156649
        benchmark = -(
            (1 - gamma) * normal.inv_cdf(1 / trial_count)
            + gamma * normal.inv_cdf(1 / (trial_count * e))
        ) / sqrt(n - 1)

    mean = fmean(pnl)
    sharpe = mean / sd
    population_sd = sd * sqrt((n - 1) / n)
    z = [(x - mean) / population_sd for x in pnl]
    skew = fmean(x ** 3 for x in z)
    kurtosis = fmean(x ** 4 for x in z)
    variance = (1 - skew * sharpe + (kurtosis - 1) * sharpe ** 2 / 4) / (n - 1)
    if variance <= 0:
        return None
    return normal.cdf((sharpe - benchmark) / sqrt(variance))


def paired_replay(
    incumbent: Episodes,
    candidate: Episodes,
    gate: Gate,
    *,
    trial_count: int,
    expected_days: range | None = None,
) -> GateResult:
    """Compare day-indexed net PnL in numeric order, regardless of insertion order."""
    if not incumbent or incumbent.keys() != candidate.keys():
        raise ValueError("Identical, nonempty episode id sets are required")
    for series in (incumbent, candidate):
        if any(type(i) is not int for i in series):
            raise ValueError("Use chronological integer day ids")
        if any(type(x) not in (int, float) or not isfinite(x) for x in series.values()):
            raise ValueError("Each episode must have finite net PnL")
    ids = sorted(incumbent)
    if ids[-1] - ids[0] + 1 != len(ids):
        raise ValueError("Missing day in replay")
    actual_days = range(ids[0], ids[-1] + 1)
    if expected_days is not None and actual_days != expected_days:
        raise ValueError("Episode ids differ from the declared replay window")
    base = [incumbent[i] for i in ids]
    proposed = [candidate[i] for i in ids]
    deltas = [b - a for a, b in zip(base, proposed)]
    interval = _bootstrap(deltas, gate)
    old_dd, new_dd = _drawdown(base), _drawdown(proposed)
    old_worst, new_worst = min(base), min(proposed)
    dsr = deflated_sharpe(proposed, trial_count)
    warning = None
    if dsr is None:
        warning = "Deflated Sharpe is undefined for this sample"
    elif dsr < 0.95:
        warning = "Sharpe is not significant after trial deflation (DSR < 0.95)"
    return GateResult(
        sample_size=len(ids), trial_count=trial_count, mean_difference=fmean(deltas),
        interval=interval, incumbent_drawdown=old_dd, candidate_drawdown=new_dd,
        incumbent_worst=old_worst, candidate_worst=new_worst,
        interval_ok=interval is not None and interval[0] > 0,
        drawdown_ok=new_dd <= old_dd + gate.drawdown_tolerance,
        worst_ok=new_worst >= old_worst - gate.worst_tolerance,
        sample_ok=len(ids) >= gate.min_sample_size, dsr=dsr, warning=warning,
    )


@dataclass(frozen=True, slots=True)
class Feature:
    name: str
    event_time: float
    available_time: float
    decision_time: float


def look_ahead_flags(
    features: Iterable[Feature], *, replay_latency: float, assumed_latency: float
) -> list[str]:
    """All timestamps and latencies use the same clock and units."""
    flags = []
    if not all(isfinite(t) and t >= 0 for t in (replay_latency, assumed_latency)):
        raise ValueError("Invalid latency")
    if replay_latency < assumed_latency:
        flags.append("Replay latency is shorter than assumed real latency")
    for feature in features:
        times = (feature.event_time, feature.available_time, feature.decision_time)
        if not all(isfinite(t) for t in times):
            raise ValueError("Invalid feature time")
        if feature.available_time < feature.event_time:
            flags.append(f"{feature.name} available before its event")
        if feature.available_time > feature.decision_time:
            flags.append(f"{feature.name} unavailable at decision time")
    return flags
