# Bounded recursive self-improvement for trading systems — a 3-layer reference architecture, risk audit, and synthetic demo

## Currently running: v4 closed; v5 built and awaiting launch

**v4** is closed (Codex −2.87% at 4,100 markets; Gemini −10.18% at 2,204 markets; both bots gamed the `cut_risk` self-label). **v5** is built and tested (164 tests passing + clean Sep 1–3 smoke test) and awaiting launch pending review.

[Live trading page](https://rsi-agent-loop.apps.grok.bot) · [Harness changelog index](HARNESS_CHANGELOG.md) · [v4 final log](versions/v4.md) · [v5 spec & verification](versions/v5.md)

> **Independent reference study · Zi (Winston) Wang**
> A research skeleton modeling how disciplined, automated iteration can be separated from research decisions and live
> risk controls.
>
> "Self-improving" trading agents tend to break when strategy discovery, execution tuning, and risk limits share one
> feedback loop. This repository separates them into **three time horizons**—enforced by standard-library Python,
> audited against common failure modes, and demonstrated on **seeded synthetic data**. Every number below comes from
> running [`examples/run_demo.py`](examples/run_demo.py). *Synthetic data only · no broker connection · no live orders ·
> not investment advice.*

| Read | Link |
|---|---|
| **Original sources & attribution** (upstream repos and videos studied) | [`#original-sources`](#original-sources--attribution) |
| Kalshi KXBTC15M paper-trading harness changelog (v4 closed, v5 built, and history) | [`HARNESS_CHANGELOG.md`](HARNESS_CHANGELOG.md) |
| Live Kalshi paper-trading run (public, updates live) | [`rsi-agent-loop.apps.grok.bot`](https://rsi-agent-loop.apps.grok.bot) |
| Risk & pitfalls audit (6 failure modes, benchmark lessons, gate bugs) | [`docs/RISK_AND_PITFALLS.md`](docs/RISK_AND_PITFALLS.md) |
| Runnable end-to-end demo (all three layers on synthetic data) | [`examples/run_demo.py`](examples/run_demo.py) |
| Source package (stdlib-only Python 3.10+) | [`src/rsi_framework/`](src/rsi_framework/) |
| Test suite (synthetic data only, no external files needed) | [`tests/`](tests/) |

[![architecture: 3 layers · 3 cadences](https://img.shields.io/badge/architecture-3%20layers%20%C2%B7%203%20cadences-blue)](#architecture)
[![tests: 77 passing, no data needed](https://img.shields.io/badge/tests-77%20passing%2C%20no%20data%20needed-brightgreen)](tests/)
[![deps: stdlib only (Python 3.10+)](https://img.shields.io/badge/deps-stdlib%20only%20(Python%203.10%2B)-orange)](pyproject.toml)
[![data: synthetic only](https://img.shields.io/badge/data-synthetic%20only-lightgrey)](#demo-results)
[![based on studying: agent-rsi](https://img.shields.io/badge/based%20on%20studying-agent--rsi-6a4ce2)](https://github.com/ChokepointPT/agent-rsi)
[![benchmark: EP013](https://img.shields.io/badge/benchmark-EP013-555555)](https://github.com/frank-quant/ai-trading-videos/tree/main/EP013_sixteen-llm-quant-benchmark)

**Contents** — [Original sources](#original-sources--attribution) · [At a glance](#at-a-glance) ·
[Executive summary](#executive-summary) · [Architecture](#architecture) · [Demo results](#demo-results) ·
[Traits, pros & cons](#traits-pros-and-cons) · [Human judgment](#where-human-judgment-still-leads) ·
[Risks & pitfalls](#risks-and-pitfalls) · [Repo map](#repository-map) · [Limitations](#limitations) ·
[License](#license)

## Original sources & attribution

This repository is Zi (Winston) Wang's own **independent** 3-layer reference architecture, risk audit, and synthetic
demo, built from studying the public sources below. It is not affiliated with or endorsed by their authors, and no
code from them is copied here. Go to the original repositories and videos for the source projects themselves.

| Source | What it is | What this repo took from studying it |
|---|---|---|
| [`ChokepointPT/agent-rsi`](https://github.com/ChokepointPT/agent-rsi) | Open-source execution-driven slow/fast self-improvement loop and bookkeeping template | Horizon separation concept and engineering lessons from auditing its look-ahead checklist and gate design |
| [ScalableX video (`agent-rsi` walkthrough)](https://www.youtube.com/watch?v=5aaM8Bm48K4) | Video explaining the `agent-rsi` system and a 50-day esports prediction-market bot | Cadence context (~1,300 contracts/day over 30–50 min maps) and the intraday equity-high sizing bug case study |
| [`frank-quant` EP013 benchmark](https://github.com/frank-quant/ai-trading-videos/tree/main/EP013_sixteen-llm-quant-benchmark) ([repo root](https://github.com/frank-quant/ai-trading-videos)) | Public 16-LLM quant benchmark on 20 crypto perpetual futures | Evidence on un-deflated Sharpe inversion (`0/16` hit validation DSR ≥ 0.95) and zero-slippage cost sensitivity |
| [`frank-quant` EP013 video](https://www.youtube.com/watch?v=FFjtXbFQoo4) | Companion video presenting the EP013 16-LLM benchmark | Context for how validation rankings inverted during the ~17-month blind out-of-sample falling market |
| [`HectorHHZ/llm-honing`](https://github.com/HectorHHZ/llm-honing) | Paired judging library used optionally by `agent-rsi` | Referenced as part of the optional `agent-rsi` ecosystem (no dependency here) |
| [`Human-Agent-Society/reef`](https://github.com/Human-Agent-Society/reef) | Record/report infrastructure used optionally by `agent-rsi` | Referenced as part of the optional `agent-rsi` ecosystem (no dependency here) |

## At a glance

| | |
|---|---|
| Architecture | **3 layers, 3 cadences**: Research (weeks–months) · Slow RSI (days–weeks) · Fast RSI (same day) |
| Data | **Synthetic data only** — seeded daily PnL episodes (`episode_pnl`) and 20 synthetic bid/trade tapes (`synthetic_tapes`) |
| Dependencies | Python 3.10+, **standard library only** (`pyproject.toml` lists zero runtime dependencies; `pytest` for tests) |
| Tests | **77 passing** (`python3 -m pytest -q`), no market data or external files required |
| Demo: gate finding | `sweep` is **rejected** despite a higher mean daily change (`+0.438` vs `+0.405` for `patient`) because max drawdown rises `6.59 -> 17.91` and worst day drops `-2.58 -> -9.16` |
| Demo: fill finding | Naive touch fills report `20/20` fills and `+0.50` net PnL; trade-through fills drop to `7/20` fills and `-1.19` net PnL |

## Executive summary

1. **Separate research, execution tuning, and live risk by speed.** Putting all three in one loop lets parameter
   tweaks silently alter data splits or loosen risk limits. Here each layer owns a fixed horizon and passes locked,
   verifiable artifacts to the next.
2. **Higher mean PnL is not enough to promote a change.** On 240 paired synthetic days (`N=3`), `sweep` beats
   `patient` on mean daily change (`+0.438` vs `+0.405`), yet fails the strict AND-gate on drawdown (`6.59 -> 17.91`)
   and worst day (`-2.58 -> -9.16`). A mean-only check would have promoted it.
3. **Optimistic fill assumptions can flip the sign of passive execution.** Across the same 20 synthetic bid tests,
   touch fills show `20/20` fills, `+0.50` net PnL, and `+0.045` mean markout. Requiring price to trade *through* the
   limit leaves `7/20` fills, `-1.19` net PnL, and `-0.150` mean markout because sweeps keep moving against you.
4. **Automated iteration works only with honest bookkeeping—and still needs humans.** Public evidence audited in
   [`docs/RISK_AND_PITFALLS.md`](docs/RISK_AND_PITFALLS.md) highlights both the overfitting trap (`0/16` EP013 models
   at validation DSR ≥ 0.95) and the sample-size bottleneck (~1,300 contracts/day in the esports bot case study).
   Regime shifts, structural theses, and low-turnover decisions stay with human traders.

## Architecture

| The problem | Our answer | Where |
|---|---|---|
| Strategy edits drift without changing the split or record | Immutable, SHA-256 hashed `StrategySpec`; `revise()` links every change to its `parent_hash` | [`layer1_research/spec.py`](src/rsi_framework/layer1_research/spec.py) |
| Failed trials vanish, shrinking apparent search width `N` | Append-only, hash-chained JSONL journal (`flock` + `fsync` + `os.replace`); verdicts are final and `N` is frozen before replay | [`layer2_slow_rsi/registry.py`](src/rsi_framework/layer2_slow_rsi/registry.py) |
| Loose gates promote noise (OR-rules, clipped losses, missing days) | Strict 4-check **AND-gate** on ordered, unclipped net PnL with exact day-set matching, moving-block bootstrap CI, and approximate DSR warning | [`layer2_slow_rsi/replay_gate.py`](src/rsi_framework/layer2_slow_rsi/replay_gate.py) |
| Look-ahead assumptions hide in prose checklists | Code-level `look_ahead_flags()` checks replay latency, `available_time >= event_time`, and `available_time <= decision_time` | [`layer2_slow_rsi/replay_gate.py`](src/rsi_framework/layer2_slow_rsi/replay_gate.py) |
| Runaway orders, stale feeds, or recovered-loss resets | Deterministic `RiskGateway` outside strategy logic: caps, collar, stale-quote/heartbeat breakers, latched stops, manual kill switch | [`layer3_fast_rsi/risk_gateway.py`](src/rsi_framework/layer3_fast_rsi/risk_gateway.py) |
| Touch/mid paper fills conceal adverse selection | Trade-through `PaperSim` (default `touch_fill=False`) with `queue_ahead`, fees, slippage, and `LossReview` routing | [`layer3_fast_rsi/paper_sim.py`](src/rsi_framework/layer3_fast_rsi/paper_sim.py), [`postmortem.py`](src/rsi_framework/layer3_fast_rsi/postmortem.py) |

```mermaid
flowchart TD
    L1["Layer 1: Research / Strategy Discovery<br/>(weeks to months)<br/>Locked, hashed StrategySpec"]

    subgraph L2["Layer 2: Slow RSI — Execution & Parameter Loop (days to weeks)"]
        REG["Pre-register hypothesis<br/>(append-only, hash-chained, freezes N)"]
        REP["Paired replay<br/>(same day IDs, net of fees & slippage)"]
        GATE{"Strict AND-gate<br/>CI > 0, drawdown, worst day, sample size"}
        OUT["Promote or reject<br/>(failures stay on record)"]
        REG --> REP --> GATE --> OUT
    end

    subgraph L3["Layer 3: Fast RSI — Harness & Risk Ops (same day)"]
        GW["Deterministic risk gateway<br/>(caps, collar, breakers, kill switch)"]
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
| **1. Research / Discovery** | Weeks–months | Pick the market and structural edge; lock the data split and per-contract costs. | `StrategySpec` freezes nested containers and SHA-256 fingerprints them; `revise()` increments version and assigns `parent_hash`. |
| **2. Slow RSI** | Days–weeks | Test narrow execution or parameter changes against the incumbent. | Structured `Gate` is locked before replay; `tighten()` only allows stricter thresholds (same seed, resamples, and block length); replay exceptions still record `FAIL`. |
| **3. Fast RSI** | Same day | Catch harness bugs, limit breaches, and adverse fill illusions quickly. | Order/notional/position/rate caps, price collar, heartbeat and stale-quote checks, latched daily-loss and drawdown freezes, manual kill switch, trade-through fills. |

<details>
<summary><b>Under the hood:</b> registry lifecycle, AND-gate checks, and risk-gateway order</summary>

- **Canonical hashing ([`_canonical.py`](src/rsi_framework/_canonical.py)):** Deterministic sorted-key UTF-8 JSON with
  `allow_nan=False`, hashed with SHA-256 for both `StrategySpec.content_hash` and `Registry` journal links.
- **Registry event lifecycle ([`registry.py`](src/rsi_framework/layer2_slow_rsi/registry.py)):**
  `register` → optional `tighten` (strictly tighter only) → `start` (commits `trial_count = len(rows)` before calling
  replay once) → `verdict` (final; validated to match `GateResult.passed`). Each commit writes to a temp file,
  calls `fsync()`, and swaps via `os.replace()` under `fcntl.flock` on a sibling `.lock` file.
- **Four-check AND-gate ([`replay_gate.py`](src/rsi_framework/layer2_slow_rsi/replay_gate.py)):**
  1. Lower bound of moving-block percentile CI (`seed=17`, `block_length=5`, `resamples=2500`, `confidence=0.95`) `> 0`.
  2. `candidate_drawdown <= incumbent_drawdown + drawdown_tolerance`.
  3. `candidate_worst >= incumbent_worst - worst_tolerance`.
  4. `sample_size >= min_sample_size`.
  `deflated_sharpe()` runs separately and sets `warning` if undefined or `< 0.95`.
- **Risk-gateway check order ([`risk_gateway.py`](src/rsi_framework/layer3_fast_rsi/risk_gateway.py)):**
  Manual kill switch → latched daily-loss/drawdown freeze → missing/expired heartbeat → missing quote → stale quote →
  order size → order notional → price collar → per-market position → gross total position → orders per minute.
  `reset()` clears kill/freeze flags and immediately re-checks current `daily_pnl` against loss limits.
- **Loss-review routing ([`postmortem.py`](src/rsi_framework/layer3_fast_rsi/postmortem.py)):**
  `algorithm` → pre-register a new hypothesis; `model` → review a proposed model rule;
  `harness` → add a deterministic guard and a regression test.

</details>

## Demo results

Python 3.10+. Runtime code uses only the standard library; tests require `pytest`.

```bash
python3 -m pip install -e ".[dev]"
python3 -m pytest -q          # 77 passed
python3 examples/run_demo.py
```

`examples/run_demo.py` also runs directly from a clean checkout without installing the package. Key excerpt:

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

- **`sweep` vs `patient`:** `sweep` posts the higher mean daily gain (`+0.438` vs `+0.405`), yet fails because max
  drawdown jumps from `6.59` to `17.91` and the worst day worsens from `-2.58` to `-9.16`. `noise` (`-0.016`) also
  fails and stays on record with `DSR = 0.710`.
- **Touch vs trade-through:** Naive touch fills assume every print at the bid fills and bounces (`20/20`, `+0.50`).
  Requiring price to trade *through* the limit keeps only the adverse fills (`7/20`, `-1.19`, mean markout `-0.150`).

<details>
<summary><b>Full demo output</b> — click to expand verbatim output of <code>python3 examples/run_demo.py</code></summary>

```text
1  Research lock  |  SYN-A  |  synthetic data only
  Baseline v1  c44ba9abccd03c0112fb4aedb46f857ab80843f318dc603919337d872dc98655
  Patient  v2  e78a6ef2a3fa857310388571ed8d91b60e3616634f4e32b5bc4928cef732edcd

2  Slow RSI  |  paired daily PnL after fees and slippage
  Registered all 3 trials before replay

patient   PASS   mean daily change +0.405   N=3
  PASS  95% paired block CI   [+0.397, +0.415]
  PASS  Max drawdown          6.59 -> 3.60
  PASS  Worst day             -2.58 -> -2.22
  PASS  Days replayed         240 (minimum 200)
  Approximate DSR             1.000

sweep   FAIL   mean daily change +0.438   N=3
  PASS  95% paired block CI   [+0.288, +0.550]
  FAIL  Max drawdown          6.59 -> 17.91
  FAIL  Worst day             -2.58 -> -9.16
  PASS  Days replayed         240 (minimum 200)
  Approximate DSR             0.998

noise   FAIL   mean daily change -0.016   N=3
  FAIL  95% paired block CI   [-0.046, +0.017]
  FAIL  Max drawdown          6.59 -> 7.17
  FAIL  Worst day             -2.58 -> -2.73
  PASS  Days replayed         240 (minimum 200)
  Approximate DSR             0.710
  Warning  Sharpe is not significant after trial deflation (DSR < 0.95)

  Failures retained  sweep, noise
  Registry integrity  PASS   N=3

3  Fast RSI  |  order decisions
  ALLOW  Buy 1 at 100   within limits
  DENY   Buy 5 at 100   order size limit
  DENY   Buy 1 at 100   stale quote
  DENY   Buy 1 at 100   manual kill switch
  DENY   Buy 1 at 100   daily loss limit

4  Paper fills  |  one contract per bid, marked five seconds later
  Naive touch    20/20 fills   net PnL +0.50   mean markout +0.045
  Trade-through   7/20 fills   net PnL -1.19   mean markout -0.150
```

</details>

## Traits, pros and cons

| Trait | Pro | Con |
|---|---|---|
| Layers separated by speed | A tuning loop cannot quietly loosen risk limits or research splits. | More process than a single script. |
| Pre-registered, append-only trial log | Failed ideas stay visible, and the total trial count `N` stays honest. | Only works if every idea tried is actually registered. |
| Statistical AND-gate | Rejects changes that raise mean PnL while worsening drawdown or the worst day. | Needs many independent paired outcomes; noisy for low-turnover strategies. |
| Conservative paper fills | Surfaces adverse selection and fee drag hidden by touch or mid-price fills. | Queue position is only approximated; a tiny live test is still needed. |
| Deterministic risk gateway | Kill switch, collars, and stale-feed checks live outside strategy logic. | Only as strong as the real OS process boundary and operator discipline. |

## Where human judgment still leads

This framework is a disciplined lab bench around a human thesis, not an autopilot. Experienced discretionary and
systematic traders keep a clear edge in:

- **Regime shifts:** Recognizing when macro, volatility, or liquidity conditions have moved outside the historical
  sample.
- **Structural judgment:** Understanding *why* an edge exists, who is on the other side, and when crowding or rule
  changes break it.
- **Low-turnover discretionary trades:** High-conviction positions that never produce enough independent samples
  for automated gating.
- **Risk ownership:** Setting limits, deciding when a thesis is dead, and authorizing any restart after a stop.

## Risks and pitfalls

Full audit: **[`docs/RISK_AND_PITFALLS.md`](docs/RISK_AND_PITFALLS.md)**. Quick index of the six failure modes:

| Failure mode | Core risk | Audit section |
|---|---|---|
| **Backtest overfitting & `N`** | Dropped failures hide search width; un-deflated validation Sharpes invert out of sample (`0/16` EP013 models hit DSR ≥ 0.95). | [§1](docs/RISK_AND_PITFALLS.md#1-backtest-overfitting-and-cumulative-trial-count) |
| **Look-ahead leakage** | Post-decision features, optimistic replay latency, or boundary reuse create impossible edge. | [§2](docs/RISK_AND_PITFALLS.md#2-look-ahead-leakage) |
| **Simulated-fill illusions** | Touch/mid fills and zero-slippage assumptions hide adverse selection and turnover-scaled costs. | [§3](docs/RISK_AND_PITFALLS.md#3-simulated-fill-and-adverse-selection-illusions) |
| **Sample-size bottleneck** | Slow strategies produce too few independent outcomes for weekly automated tuning. | [§4](docs/RISK_AND_PITFALLS.md#4-turnover-and-sample-size-bottleneck) |
| **Statistical gate bugs** | OR-gates, neutral padding, clipped PnL, editable gates, or overwritable verdicts approve noise. | [§5](docs/RISK_AND_PITFALLS.md#5-statistical-gate-design-pitfalls) |
| **Operational & harness risk** | Sizing bugs, stale feeds, unlatched stops, missing isolation, venue changes, or untrusted text. | [§6](docs/RISK_AND_PITFALLS.md#6-operational-and-harness-risk) |

## Repository map

| Path | Purpose |
|---|---|
| [`src/rsi_framework/_canonical.py`](src/rsi_framework/_canonical.py) | Deterministic JSON encoding and SHA-256 helper shared across layers. |
| [`src/rsi_framework/layer1_research/spec.py`](src/rsi_framework/layer1_research/spec.py) | Immutable, hashed `StrategySpec` with version lineage. |
| [`src/rsi_framework/layer2_slow_rsi/registry.py`](src/rsi_framework/layer2_slow_rsi/registry.py) | Append-only, hash-chained JSONL registry of pre-registered trials. |
| [`src/rsi_framework/layer2_slow_rsi/replay_gate.py`](src/rsi_framework/layer2_slow_rsi/replay_gate.py) | Paired replay, block-bootstrap AND-gate, approximate DSR, and `look_ahead_flags()`. |
| [`src/rsi_framework/layer3_fast_rsi/risk_gateway.py`](src/rsi_framework/layer3_fast_rsi/risk_gateway.py) | Deterministic `RiskGateway` with caps, collar, breakers, latched stops, and kill switch. |
| [`src/rsi_framework/layer3_fast_rsi/paper_sim.py`](src/rsi_framework/layer3_fast_rsi/paper_sim.py) | Trade-through `PaperSim`, with `touch_fill=True` for side-by-side comparison. |
| [`src/rsi_framework/layer3_fast_rsi/postmortem.py`](src/rsi_framework/layer3_fast_rsi/postmortem.py) | Same-day `LossReview` routed to `algorithm`, `model`, or `harness`. |
| [`src/rsi_framework/mock_data.py`](src/rsi_framework/mock_data.py) | Seeded synthetic daily PnL (`episode_pnl`) and bid/trade tapes (`synthetic_tapes`). |
| [`docs/RISK_AND_PITFALLS.md`](docs/RISK_AND_PITFALLS.md) | Failure-mode audit with lessons from public benchmarks and templates. |
| [`examples/run_demo.py`](examples/run_demo.py) | End-to-end walkthrough of all three layers (runnable without installing). |
| [`tests/`](tests/) | 77 `pytest` tests covering specs, registry, gates, gateway, paper fills, and demo output. |
| [`pyproject.toml`](pyproject.toml) | Package metadata (Python 3.10+, zero runtime deps, `dev` extra for `pytest`). |
| [`LICENSE`](LICENSE) | MIT License. |

## Limitations

- **Single-interpreter gateway:** `RiskGateway` models an out-of-process boundary inside one Python interpreter. It is
  not real isolation against hostile code; live deployments need a separate OS process or host holding credentials.
- **Approximate DSR warning only:** `deflated_sharpe()` ignores serial dependence and correlation across candidate
  strategies. It reports a warning rather than blocking promotion inside the four-check AND-gate.
- **Caller-supplied timestamps:** `look_ahead_flags()` checks only the timestamps passed to it. Preventing real
  leakage requires point-in-time recorded data and forward testing.
- **Local hash chain:** Checksums protect integrity inside the file, but detecting full-file replacement or suffix
  truncation across restarts requires keeping an external copy of the journal's `head` hash.
- **Simplified fill model:** `PaperSim` approximates queue priority via `queue_ahead` and assumes sufficient depth
  for aggressive orders.
- **Synthetic scripted data:** Every scenario in `mock_data.py` is seeded to illustrate mechanics, not to measure a
  real market edge.

## License

MIT License — see [`LICENSE`](LICENSE). The license covers this repository's code only; upstream projects linked in
[Original sources & attribution](#original-sources--attribution) remain separate projects under their own terms.
