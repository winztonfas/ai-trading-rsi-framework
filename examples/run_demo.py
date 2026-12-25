"""Run from a clean checkout with python3 examples/run_demo.py."""

import sys
from datetime import date
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory

# Keep the source checkout directly runnable without an installation step.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rsi_framework.layer1_research.spec import StrategySpec
from rsi_framework.layer2_slow_rsi.registry import Registry
from rsi_framework.layer2_slow_rsi.replay_gate import Gate, GateResult
from rsi_framework.layer3_fast_rsi.paper_sim import PaperSim
from rsi_framework.layer3_fast_rsi.risk_gateway import OrderRequest, RiskGateway
from rsi_framework.mock_data import episode_pnl, synthetic_tapes


def status(ok: bool) -> str:
    return "PASS" if ok else "FAIL"


def report(name: str, result: GateResult, gate: Gate) -> None:
    r = result
    ci = "unavailable" if r.interval is None else f"[{r.interval[0]:+.3f}, {r.interval[1]:+.3f}]"
    dsr = "undefined" if r.dsr is None else f"{r.dsr:.3f}"
    print(f"\n{name}   {status(r.passed)}   mean daily change {r.mean_difference:+.3f}   N={r.trial_count}")
    print(f"  {status(r.interval_ok)}  {gate.confidence:.0%} paired block CI   {ci}")
    print(f"  {status(r.drawdown_ok)}  Max drawdown          {r.incumbent_drawdown:.2f} -> {r.candidate_drawdown:.2f}")
    print(f"  {status(r.worst_ok)}  Worst day             {r.incumbent_worst:.2f} -> {r.candidate_worst:.2f}")
    print(f"  {status(r.sample_ok)}  Days replayed         {r.sample_size} (minimum {gate.min_sample_size})")
    print(f"  Approximate DSR             {dsr}")
    if r.warning:
        print(f"  Warning  {r.warning}")


def research() -> StrategySpec:
    spec = StrategySpec(
        name="Synthetic liquidity", market="SYN-A", parameters={"execution": "baseline"},
        data_split={"research": [0, 240], "validation": [240, 360], "replay": [360, 600]},
        fee_per_contract=0.02, slippage_per_contract=0.01,
    )
    proposals = {
        "patient": ("Wait for better prices", "Improve daily net PnL", "Miss the trade"),
        "sweep": ("Take more size in sweeps", "Earn more on quiet days", "Large single-day losses"),
        "noise": ("Vary order timing", "Reduce timing costs", "Pay more on volatile days"),
    }
    candidates = {k: spec.revise(parameters={"execution": k}) for k in proposals}
    print("1  Research lock  |  SYN-A  |  synthetic data only")
    print(f"  Baseline v{spec.version}  {spec.content_hash}")
    print(f"  Patient  v{candidates['patient'].version}  {candidates['patient'].content_hash}")
    print("\n2  Slow RSI  |  paired daily PnL after fees and slippage")
    gate = Gate(min_sample_size=200)
    # Isolate the demonstration. A persistent Registry path retains history across runs.
    with TemporaryDirectory() as directory:
        registry = Registry(Path(directory) / "trials.jsonl")
        for key, (idea, effect, risk) in proposals.items():
            registry.register(
                key, hypothesis=idea, predicted_effect=effect, worst_case=risk,
                judge_by=date(2026, 6, 30), gate=gate, incumbent=spec,
            )
        print(f"  Registered all {registry.trial_count} trials before replay")
        for key, candidate in candidates.items():
            result = registry.evaluate(key, spec, candidate, episode_pnl)
            report(key, result, gate)

        history = Registry(registry.path)
        failed = [key for key in proposals if history.get(key).verdict == "FAIL"]
        print(f"\n  Failures retained  {', '.join(failed)}")
        print(f"  Registry integrity  {status(history.verify_integrity())}   N={history.trial_count}")
    return spec


def risk_checks(market: str) -> None:
    print("\n3  Fast RSI  |  order decisions")
    gateway = RiskGateway(dict(
        max_order_size=4, max_order_notional=500, max_position_per_market=8,
        max_total_position=12, max_daily_loss=50, max_drawdown=75,
        max_orders_per_minute=6, price_collar=0.02, max_quote_age=3, heartbeat_timeout=10,
    ))
    submit = gateway.client.submit
    order = OrderRequest(market, "buy", 1, 100)
    gateway.heartbeat()
    gateway.update_quote(market, 100, 0)
    submit(order)
    submit(OrderRequest(market, "buy", 5, 100))
    gateway.advance(4)
    submit(order)
    gateway.update_quote(market, 100, 4)
    gateway.kill()
    submit(order)
    gateway.reset()
    gateway.update_pnl(-50)
    submit(order)
    for event in gateway.events:
        decision = "ALLOW" if event.allowed else "DENY "
        print(f"  {decision}  Buy {event.order.quantity} at {event.order.price}   {event.reason}")


def paper_comparison(spec: StrategySpec) -> None:
    print("\n4  Paper fills  |  one contract per bid, marked five seconds later")
    tapes = list(synthetic_tapes(market=spec.market))
    for label, touch in (("Naive touch", True), ("Trade-through", False)):
        sim = PaperSim(spec.fee_per_contract, spec.slippage_per_contract, touch_fill=touch)
        reports = [
            sim.passive("buy", 1, book.bid, book, trades, later)
            for book, trades, later in tapes
        ]
        fills = [r for r in reports if r.filled]
        pnl = sum(r.pnl for r in fills)
        markout = fmean(r.markout for r in fills)
        print(f"  {label:<14} {len(fills):2}/{len(tapes)} fills   net PnL {pnl:+.2f}   mean markout {markout:+.3f}")


if __name__ == "__main__":
    baseline = research()
    risk_checks(baseline.market)
    paper_comparison(baseline)
