# Risk and Pitfalls of Self-Improving Trading Systems

A practical audit of how recursive self-improvement (RSI) loops break in trading. Read this as a map of failure modes to watch for—whether you are testing automated execution tweaks or reviewing someone else's AI trading claims.

> This repository is a synthetic research skeleton, not a live system. Nothing here is investment advice.

## 1. Backtest Overfitting and Cumulative Trial Count

Every idea you test raises the odds that the best result is luck. Discarded ideas, aborted runs, and quick parameter sweeps still count toward total trial count `N`.

**Deflated Sharpe Ratio (DSR) intuition:** If you run one strategy, a high Sharpe is meaningful evidence. If you run dozens of variants and keep only the winner, the winner has to beat the *expected maximum* Sharpe produced by pure chance across all `N` tries. DSR estimates the probability that an observed Sharpe clears that bar, while adjusting its standard error for skewness and kurtosis.

**Public benchmark observation:** In a public 16-LLM quant benchmark (`frank-quant` EP013, 20 crypto perpetual futures over an approximately 17-month blind out-of-sample period in a falling market), **0 of 16 models** reached validation DSR >= 0.95. The rank correlation between validation Sharpe and out-of-sample Sharpe across those models was about **-0.50**. That single benchmark does not prove LLM research can never work, but it shows how aggressively un-deflated validation rankings can invert out of sample.

| Practice | Why it matters |
|---|---|
| Count rejected and failed runs in `N` | Dropping failures hides the true search width. |
| Lock `N` before seeing replay output | Prevents adjusting the trial budget after peeking. |
| Keep DSR visible alongside gates | Flags statistically thin winners early. |

In this skeleton, `Registry.evaluate()` commits `start` and freezes `trial_count = len(rows)` before calling replay, retains failed verdicts (including exceptions), and reports an approximate DSR warning whenever DSR is undefined or `< 0.95`. Remember its limits: the approximation ignores serial dependence and correlation among candidate strategies, and it is reported as a warning separate from the four-check AND-gate.

## 2. Look-Ahead Leakage

Look-ahead leakage silently turns impossible future information into apparent edge. Common forms include:

- **Post-decision features:** Using a revised bar, closing print, or delayed feed timestamp that was not actually available at `decision_time`.
- **Optimistic replay latency:** Simulating fills or decisions faster than real data delivery and order round-trip time.
- **Boundary leakage:** Tuning thresholds on the validation or replay window, or reusing a held-out window after seeing its result.

In an audited open-source `agent-rsi` template, the look-ahead guard existed only as a Markdown checklist—no code checked timestamps, split boundaries, or latency. That is why this skeleton includes `look_ahead_flags()` in `src/rsi_framework/layer2_slow_rsi/replay_gate.py`, which checks three concrete conditions on the same clock:

1. Replay latency shorter than assumed real latency.
2. Feature `available_time` earlier than its `event_time`.
3. Feature `available_time` later than `decision_time`.

`look_ahead_flags()` is still only a building block: callers must invoke it with truthful timestamps, and real leakage prevention requires point-in-time recorded market data plus forward testing.

## 3. Simulated-Fill and Adverse-Selection Illusions

Execution assumptions can create or erase an entire strategy's apparent edge—especially for passive or high-turnover systems.

- **Touch fills vs. trade-through fills:** Assuming a resting bid fills whenever a print touches the bid ignores queue position and misses adverse selection. Prints that merely touch a level often bounce back in your favor; prints that trade *through* your level are far more likely to keep sweeping against you.
- **Missing slippage and fees:** In the public `frank-quant` EP013 benchmark, `slippage_bps = 0` flattered high-turnover strategies—the high-turnover winner traded about **124.6x per year**. Zero-slippage assumptions hide spread, impact, and latency costs that scale directly with turnover.
- **Broker paper-fill illusions:** Paper engines that fill resting orders at midpoint (or rounded mid) remove adverse selection and make passive quoting look safer than it is.

The demo (`examples/run_demo.py`) shows this gap directly on the same 20 synthetic bid tests (one contract per bid, marked five seconds later, fee `0.02`/contract):

| Fill model | Fills | Net PnL | Mean markout (before fees) |
|---|---|---|---|
| Naive touch (`touch_fill=True`) | 20/20 | `+0.50` | `+0.045` |
| Trade-through (`touch_fill=False`) | 7/20 | `-1.19` | `-0.150` |

Both fill counts and sign flip. The honest path for passive execution is a conservative local paper simulator (trade-through, queue ahead, full fees, and slippage on aggressive legs), followed by a tiny live canary to measure real adverse selection before considering size.

## 4. Turnover and Sample-Size Bottleneck

Iterative self-improvement needs many independent outcomes quickly. Without enough outcomes, every iteration just fits noise.

In the public `agent-rsi` video describing an execution-driven esports prediction-market bot, the bot traded on the order of **~1,300 contracts per day** across short **30–50 minute** maps. That high cadence of discrete, fast-settling outcomes is what made rapid paired iteration practical.

| Strategy type | Outcome cadence | Fit for fast RSI loops |
|---|---|---|
| High-turnover execution / short events | Hundreds to thousands of trades/day | Can gather paired evidence in days–weeks (costs and fill realism dominate). |
| Swing / event / discretionary | A handful of trades per week or month | Too few independent samples for automated tuning; high risk of fitting noise. |

If a strategy generates only a few dozen independent trades a year, tightening execution rules automatically every week will chase variance rather than signal.

## 5. Statistical Gate Design Pitfalls

Auditing an open-source `agent-rsi` template surfaced several subtle bugs that make automated evaluation gates look stricter than they actually are. Described generally as engineering lessons:

| Pitfall found in audited template | How it breaks evaluation | How this skeleton handles it |
|---|---|---|
| **OR-combination of tests** | A win-count majority can override a paired interval that still includes zero, promoting noise. | Strict **AND-gate**: CI lower bound > 0, drawdown check, worst-day check, and minimum sample size must all pass. |
| **Missing episodes filled with a neutral value** | Missing outcomes get padded to break-even, letting incomplete or even disjoint episode sets look like wins. | Requires identical, non-empty, contiguous integer day sets matching the declared replay window; raises otherwise. |
| **PnL clipped to `[0, 1]`** | Losses beyond the scaling cap look identical, hiding fat-tail blowups. | Evaluates finite, **unclipped** net-of-fees PnL alongside explicit max drawdown and worst-day checks. |
| **Verdicts that can be overwritten** | Later runs can replace a `FAIL` with a `PASS`; non-atomic rewrites risk corruption and erase history. | Append-only, SHA-256 hash-chained JSONL journal (`fcntl.flock` + temp file + `fsync` + `os.replace`); verdicts are final and must match `GateResult`. |
| **Editable gates after the fact** | Thresholds stored as free text can be relaxed once results look borderline. | Structured `Gate` frozen before `start`; `tighten()` permits only strictly stricter thresholds before replay starts and locks seed, resamples, and block length. |
| **Order-dependent / string-sorted IDs** | Lexicographic sorting (`"10" < "2"`) breaks chronology and can flip order-sensitive intervals. | Uses integer day IDs sorted numerically in chronological order with a fixed bootstrap seed. |
| **Silent fallback or untracked retries** | Missing optional dependencies or crashed runs alter behavior without leaving a record. | Single stdlib implementation; replay exceptions record a `FAIL` verdict and re-raise. |

None of these safeguards replace statistical judgment, and they depend on keeping an external copy of the journal's `head` hash if you need to detect full-file replacement or suffix truncation across restarts.

## 6. Operational and Harness Risk

Even a sound edge loses money when the execution harness breaks.

- **Intraday sizing bugs:** The `agent-rsi` video highlighted a classic harness failure where position sizing increased intraday after an equity high—amplifying subsequent drawdowns. Fixes for harness bugs belong in deterministic code guards with regression tests, not soft reminders in prompts.
- **Stale feeds and missing heartbeats:** Trading on frozen quotes or after a strategy stall creates unintended exposure. `RiskGateway` rejects orders when heartbeats time out or quote age exceeds `max_quote_age`.
- **Kill switches and latched limits:** Loss and drawdown halts must latch even if unrealized PnL recovers before the next order. In `RiskGateway`, daily loss and drawdown freezes stay active until an explicit `reset()`, and `reset()` re-checks current daily PnL.
- **Limits the agent cannot edit:** In production, the risk gateway must run in a separate OS process (or isolated host) that holds the venue credentials, reads config the strategy/agent cannot write, reconciles fills with the venue, and cancels open orders on a dead-man's timer. This skeleton models that boundary in one Python interpreter only.
- **Venue rule and fee changes:** Exchange matching logic, tick sizes, rate limits, and fee schedules change without warning and can erase thin execution edges faster than parameter drift.
- **Untrusted external text:** In real agent setups that read news, docs, or venue changelogs into postmortem memory or training exports, external text is a prompt-injection and data-poisoning vector. Treat retrieved text as untrusted data, never executable instructions.

## 7. Where This Does Not Replace Human Judgment

Bounded RSI tools can enforce bookkeeping, catch regressions, and test narrowly scoped execution hypotheses on frequent data. They do **not** replace experienced human judgment in:

- **Regime shifts:** Judging when macro conditions, volatility regimes, or liquidity have moved outside historical training data.
- **Structural market judgment:** Evaluating participant incentives, crowding, regulatory shifts, and why a trade should still pay.
- **Low-turnover discretionary trades:** High-conviction, thesis-driven trades where independent sample counts are small and context dominates mechanics.
- **Oversight and stops:** Defining acceptable risk budgets, approving changes after a postmortem, and deciding whether a halted strategy belongs back on the book.

Treat RSI as a disciplined lab bench around a clear human thesis—not as an autopilot.
