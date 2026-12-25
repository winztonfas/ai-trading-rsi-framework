# Bounded RSI Trading Framework

A reference **3-layer architecture** for *bounded* recursive self-improvement (RSI) in trading systems, with a runnable demo on synthetic data. It is a study of an emerging methodology: where disciplined, automated iteration can help, and where it breaks.

> **Research skeleton only.** Synthetic data, no broker connection, no live orders. Not a live trading system and not investment advice.

## The idea in one minute

"Self-improving" trading agents tend to fail when research choices, execution tuning, and live risk checks all sit in one feedback loop. This design separates them by **time horizon**, so each loop can only change what it is allowed to change, and every change has to earn its way through evidence or a hard risk check.

```mermaid
flowchart TD
    L1["Layer 1: Research / Strategy Discovery<br/>(weeks to months)<br/>Locked, hashed StrategySpec"]

    subgraph L2["Layer 2: Slow RSI - Execution & Parameter Loop (days to weeks)"]
        REG["Pre-register hypothesis<br/>(append-only, hash-chained, counts every trial N)"]
        REP["Paired replay<br/>(same episodes, net of fees & slippage)"]
        GATE{"AND-gate<br/>CI > 0, drawdown, worst day, sample size"}
        OUT["Promote or reject<br/>(failures stay on record)"]
        REG --> REP --> GATE --> OUT
    end

    subgraph L3["Layer 3: Fast RSI - Harness & Risk Ops (same day)"]
        GW["Deterministic risk gateway<br/>(position/notional caps, stale-quote breaker, kill switch)"]
        SIM["Conservative paper fills<br/>(trade-through, queue, fees)"]
        PM["Same-day loss postmortem<br/>(algorithm / model / harness)"]
        GW --> SIM --> PM
    end

    L1 -->|"locked spec"| REG
    OUT -->|"promoted revision"| GW
    PM -.->|"new hypothesis"| REG
    PM -.->|"deterministic guard"| GW
    OUT -.->|"edge decay: back to research"| L1
```

| Layer | Cadence | Job | What the code enforces |
|---|---|---|---|
| **1. Research / Discovery** | Weeks–months | Pick the market and the structural edge; decide the data split. | `StrategySpec` is immutable and SHA-256 hashed; any change creates a new version linked to its parent. |
| **2. Slow RSI** | Days–weeks | Test small execution or parameter changes against the current version. | Hypothesis and pass/fail line are registered **before** the replay; gates can only get stricter; verdicts are final; failed trials are kept and counted in `N`. |
| **3. Fast RSI** | Same day | Catch harness bugs and operational risk quickly. | Hard caps on order size, notional and position; stale-quote and heartbeat breakers; latched daily-loss/drawdown stops; manual kill switch; passive fills only on trade-through. |

## Traits, pros and cons

| Trait | Pro | Con |
|---|---|---|
| Layers separated by speed | A tuning loop cannot quietly loosen risk limits or research splits. | More process than a single script. |
| Pre-registered, append-only trial log | Failed ideas stay visible, and the total trial count `N` is honest. | Only works if every idea tried is actually registered. |
| Statistical AND-gate | Rejects a change that raises average PnL but worsens drawdown or the worst day. | Needs many independent paired outcomes; noisy for low-turnover strategies. |
| Conservative paper fills | Shows adverse selection and fee drag that touch or mid-price fills hide. | Queue position is only approximated; a small live test is still needed. |
| Deterministic risk gateway | Kill switch, collars and stale-feed checks live outside the strategy logic. | Only as strong as the real process boundary and operator discipline. |

## Where human judgment still leads

This is meant as a disciplined lab bench around a human thesis, not an autopilot. Experienced traders keep a clear edge in:

- **Regime shifts:** knowing when macro, volatility or liquidity conditions have moved outside the historical sample.
- **Structural judgment:** understanding *why* an edge exists and who is on the other side.
- **Low-turnover discretionary trades:** high-conviction positions that never produce enough independent samples for automated gating.
- **Risk ownership:** setting limits, deciding when a thesis is dead, and deciding whether to restart after a stop.

## Quickstart

Python 3.10+. The library uses only the standard library; tests need `pytest`.

```bash
python3 -m pip install -e ".[dev]"
python3 -m pytest -q          # 77 passed
python3 examples/run_demo.py
```

Excerpt from the demo (seeded synthetic data):

```text
patient   PASS   mean daily change +0.405   N=3
  PASS  95% paired block CI   [+0.397, +0.415]
  PASS  Max drawdown          6.59 -> 3.60
  PASS  Worst day             -2.58 -> -2.22

sweep   FAIL   mean daily change +0.438   N=3
  PASS  95% paired block CI   [+0.288, +0.550]
  FAIL  Max drawdown          6.59 -> 17.91
  FAIL  Worst day             -2.58 -> -9.16

4  Paper fills  |  one contract per bid, marked five seconds later
  Naive touch    20/20 fills   net PnL +0.50   mean markout +0.045
  Trade-through   7/20 fills   net PnL -1.19   mean markout -0.150
```

- `sweep` has the **higher** average gain (+0.438 vs +0.405) but is rejected, because its drawdown and worst day got much worse. A mean-only test would have promoted it.
- Optimistic touch fills show 20/20 fills and a profit; requiring the market to trade **through** the limit leaves 7/20 fills and a loss, because the fills that happen are the ones where price keeps moving against you.

## Risks and pitfalls

Read **[docs/RISK_AND_PITFALLS.md](docs/RISK_AND_PITFALLS.md)** for the failure modes: backtest overfitting and trial count, look-ahead leakage, simulated-fill illusions, the turnover/sample-size bottleneck, statistical gate bugs, and operational harness risk.

## Repository map

| Path | Purpose |
|---|---|
| `src/rsi_framework/layer1_research/spec.py` | Immutable, hashed `StrategySpec` with version lineage. |
| `src/rsi_framework/layer2_slow_rsi/registry.py` | Append-only, hash-chained registry of pre-registered trials. |
| `src/rsi_framework/layer2_slow_rsi/replay_gate.py` | Paired replay, block-bootstrap AND-gate, approximate deflated Sharpe, look-ahead check. |
| `src/rsi_framework/layer3_fast_rsi/risk_gateway.py` | Deterministic risk gateway with caps, breakers and kill switch. |
| `src/rsi_framework/layer3_fast_rsi/paper_sim.py` | Conservative trade-through paper simulator, with touch fills for comparison. |
| `src/rsi_framework/layer3_fast_rsi/postmortem.py` | Same-day loss review routed to algorithm, model or harness. |
| `src/rsi_framework/mock_data.py` | Seeded synthetic PnL and order-book tapes. |
| `examples/run_demo.py` | End-to-end walkthrough of all three layers. |
| `tests/` | 77 tests. |

## Honest limitations

- The risk gateway models an out-of-process boundary **inside one Python interpreter**; it is not real isolation against hostile code.
- The deflated Sharpe ratio is an approximation and is reported as a warning, not part of the pass/fail gate.
- The look-ahead check runs on timestamps the caller supplies; there is no real point-in-time data pipeline.
- All scenarios are scripted synthetic data meant to show the mechanics, not to measure a real edge.

MIT License.
