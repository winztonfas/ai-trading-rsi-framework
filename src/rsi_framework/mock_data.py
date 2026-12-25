"""Seeded teaching scenarios. All prices and PnL are synthetic currency units."""

from collections.abc import Iterator
from random import Random

from .layer1_research.spec import StrategySpec
from .layer3_fast_rsi.paper_sim import Book, Trade


def episode_pnl(
    incumbent: StrategySpec, candidate: StrategySpec, *, seed: int = 42
) -> tuple[dict[int, float], dict[int, float]]:
    """Replay both execution rules on the same daily shocks, including rare sweeps.

    The replay range is half-open. A day holds one round trip, so both legs
    incur fees and slippage. The execution effects are deliberately scripted.
    """
    if incumbent.market != candidate.market or incumbent.data_split != candidate.data_split:
        raise ValueError("A paired replay needs the same market and split")
    first, stop = incumbent.data_split["replay"]
    rng = Random(seed)
    base, proposed = {}, {}
    for day in range(first, stop):
        shock = rng.gauss(0.10, 1.0)
        effects = {
            "baseline": 0.0,
            "patient": rng.uniform(0.25, 0.55),
            "sweep": 0.55 - (9.0 if rng.random() < 0.025 else 0.0),
            "noise": rng.gauss(0.0, 0.25),
        }
        for spec, series in ((incumbent, base), (candidate, proposed)):
            gross = shock + effects[spec.parameters["execution"]]
            series[day] = gross - 2 * (spec.fee_per_contract + spec.slippage_per_contract)
    return base, proposed


def synthetic_tapes(
    count: int = 20, *, seed: int = 7, market: str = "SYN-A"
) -> Iterator[tuple[Book, tuple[Trade, ...], Book]]:
    """Independent bid tests. Touches often bounce, sweeps tend to keep falling."""
    rng = Random(seed)
    for i in range(count):
        start = 10 * i
        bid = rng.randint(9900, 10100) / 100
        book = Book(start, bid, bid + 0.10, market)
        sweep = rng.random() < 0.35
        price = bid - 0.05 if sweep else bid
        trade = Trade(start + 1, price, rng.randint(1, 5), market)
        later_bid = bid + (-0.20 if sweep else 0.10)
        later = Book(start + 5, later_bid, later_bid + 0.10, market)
        yield book, (trade,), later
