# Kalshi KXBTC15M harness changelog

This records the harness rules for the agent-rsi experiment on Kalshi's 15-minute Bitcoin contracts (KXBTC15M), from v1 through v4, plus the planned v5 changes. All runs are paper trading. Each bot, Codex and Gemini, starts with $5,000 of virtual cash. The bots are isolated from each other, use read-only market data, and have no order routing to a broker. Every dollar figure below is simulated. Times are America/Chicago (CT).

| Version | Status | Main change |
|---|---|---|
| v1 (version A) | Finished | Monthly tuning of a fixed 14-setting template |
| v2 | Stopped; archived as invalid | agent-rsi loop with forward shadow tests and loss postmortems |
| v3 | Finished; invalid as a learning test | Bot-written strategy code in a restricted sandbox |
| v4 | In progress | Fixed shadow judging; otherwise the same rules as v3 |
| v5 | Planned; not built | Regular improvement reviews, including when a bot is idle |

## v1 — Fixed decision template

v1 moved the experiment from CME /MBT futures to Kalshi. In the earlier futures runs, bots wrote whole strategies and two runs ended flat, so v1 limited both bots to tuning one shared, strategy-neutral template. A stricter alternative gate (version B) was dropped because it was considered too tight to allow trading.

- **Environment:** Both bots used the same 14 settings: entry side, signal threshold, lookback, price band, entry offset, maximum spread, size, stops, take-profit, holding time and re-entry. Bots could not write code. No-trade settings were rejected, so both bots had to keep trading.
- **Data:** Public Kalshi trade prints and 1-minute bid/ask candles for 2026. The bots saw blinded data: relative times and contract numbers, with dates and tickers hidden. A lookahead guard rejected future data, and the November–December holdout stayed locked until the end.
- **Fills:** Decisions every 30 seconds; orders arrived after 1 second. Resting limits filled only when a trade printed strictly through the limit, up to the traded volume. Marketable limits could fill at the prevailing quote.
- **Fees:** Kalshi taker fee of 0.07 × C × P × (1 − P), rounded up to the cent, plus a $0.02 per contract commission. Maker fills paid only the commission. Settlement was free. No margin.
- **Sandbox:** Each bot ran in its own bubblewrap sandbox with no market-data mounts and no access to the other bot's data or output.
- **Triggers:** One review per monthly training round, nine rounds in total, expanding from January through September 2026.
- **Judging and promotion:** The bot proposed new settings and a one-line rationale, with up to two attempts if rejected. Old and new settings were replayed over January through the latest training month. The new settings were kept only if they returned more after fees. Settings were then frozen for the November–December holdout.
- **Memory:** No separate postmortem or lesson store. Each round, the bot received its current settings, summary metrics and its last 80 trades.

**Changes from previous version:** First Kalshi version. It replaced open-ended strategy writing with a fixed parameter template.

**Result:** The starting template lost 94% in January. On the November–December holdout, Codex returned +0.02% on 41 trades and Gemini returned −12.49% on 1,372 trades. Because the gate only compared settings on training months already seen, losing less by trading less was often enough to win. Nine proposals per bot also gave little feedback.

## v2 — Forward shadow testing with a parameter template

Between v1 and v2 there was an initial agent-rsi run that was also archived as invalid. That run compared promotion thresholds in the wrong units, did not show the models their own prior rollouts, judgments or memory, and resumed from checkpoints created under the faulty setup. v2 started clean with those problems fixed.

- **Environment:** agent-rsi, with Codex (gpt-6.3-astra, max effort; raised from medium before launch) and Gemini (gemini-helium-xhigh, xhigh effort). Maximum 10 contracts, no margin, and a harness daily loss stop of $250 that paused trading until the next day. Bots still tuned a fixed parameter template and short declarative rules, within limits on how much each change could move a setting.
- **Data:** All KXBTC15M contracts from Sep 1 to Dec 31, 2026 (11,491 markets), replayed once in chronological order. Inputs were Kalshi trades and candles, guarded against lookahead. Each bot wrote its initial policy from a summary of August 2026 only. No v1 state was carried over.
- **Fills:** Decisions every 30 seconds and 1-second latency. Resting orders filled only on non-block trades strictly through the limit, without reusing volume across orders. Marketable orders could fill at the quote as taker orders. Remaining positions settled at $1 or $0.
- **Fees:** Same fee schedule as v1.
- **Sandbox:** Separate processes and separate 0700 sandbox folders for each bot's account, memory, registry, logs and checkpoints. A path guard ran before every model call, and each call was a fresh model session. An isolation audit checked each new run. The bots ran as the same operating-system user.
- **Triggers:** A postmortem ran at day end for markets that lost more than $50 individually, or on a harness fault. Separately, the bot could propose a candidate every two simulated days when a shadow slot was free.
- **Judging and promotion:** Candidates were registered in a hash-chained registry with a prediction, a minimum improvement (pass line) and a worst case. Up to three candidates per bot ran alongside the incumbent on the next 500 identical markets. Improvement candidates needed a statistically significant gain in P&L after fees and had to meet their pass line; risk-reduction candidates needed no regression in P&L. Both also needed no worse maximum drawdown or worst day, at least 25 trades, and at least 0.5 fills per market.
- **Memory:** Postmortems routed model lessons to memory rules, harness issues to recorded code guards, and algorithm issues to registered candidates only.

**Changes from v1:** Moved from monthly in-sample comparisons to a single forward replay, where each candidate is tested on markets that come after its registration. Added postmortems and separate memory. The intent was to stop rewarding strategies that only fit past training months and to give the bots more frequent feedback.

**Result:** Stopped and archived as invalid. The per-market −$50 postmortem trigger never fired: the worst single-market losses were about $0.51 for Codex and $1.67 for Gemini. The final archived snapshot shows Codex at 6,700 markets with $4,592.12 (−8.16%) and Gemini at 600 markets with $5,035.23 (+0.70%). Neither bot ran a postmortem or saved a memory rule. Codex judged 33 periodic proposals and promoted 8, all of them risk-reduction candidates. These numbers are partial and do not count as experiment results.

## v3 — Bot-written strategies in a restricted sandbox

- **Environment:** Same models, capital and Sep 1–Dec 31, 2026 window as v2. Each bot writes its own Python strategy exposing `decide(state)`, with optional fill and settlement hooks. Bots choose their own prices, entries and stops; there is no fixed buy price. Harness-imposed stops, take-profits and the daily loss halt were removed. Remaining limits: 10 contracts per order, 20 per market (including a combined limit for YES and NO), no short selling, and no negative cash.
- **Data:** Kalshi contract data only. The Binance BTC spot feed was dropped at the experiment owner's request. Strategies see the strike, time left, completed bid/ask candles, the last 200 trade prints and up to 20 recently settled markets. The current market's result is hidden until settlement. Initial strategies still come from the August 2026 summary.
- **Fills:** Every order is a resting limit order that becomes active after 1 second and fills only when a non-block trade prints strictly through its price. Partial fills are allowed, and trade volume is not reused across orders.
- **Fees:** Same schedule. Fills are billed as maker orders: $0 Kalshi maker fee plus $0.02 per contract commission. Settlement is free.
- **Sandbox:** Each bot keeps its own isolated account and memory. Strategy code is checked before loading and runs in a restricted subprocess with no network or file access; only `collections`, `math`, `numpy` and `statistics` can be imported. Calls are limited to 0.25 seconds of CPU time and 0.5 seconds of wall time. A security review closed the issues rated P0, P1 and P2, covering sandbox restrictions and causal execution, and the v3 suite had 112 tests. Later in the run, model calls were moved to empty temporary directories with tools disabled, reducing postmortem usage from about 1.7 million tokens to about 13,000.
- **Triggers:** A postmortem runs at day end when cumulative net P&L since the last postmortem reaches −$50 or worse, or when a harness fault occurs. It reviews the losing markets since the previous postmortem and can register at most one algorithm candidate. The periodic proposal every two simulated days remained.
- **Judging and promotion:** Candidates are registered before a 500-market side-by-side shadow test against the incumbent. The score is per-market P&L after fees. Improvement candidates need a 95% confidence interval on the difference entirely above zero and must meet their registered pass line. Risk-reduction candidates need to pass a no-regression test on P&L without increasing maximum drawdown. The participation floor and minimum trade count were removed from promotion and kept as reported statistics. When a candidate is promoted, remaining shadow tests against the old incumbent are discarded.
- **Memory:** Same three-way routing as v2. Initially, a bug wrote a generic memory rule for each losing market that the postmortem prompt did not show in detail, producing 1,013 generic rules in total, 580 of them in a single postmortem. A mid-run fix limited memory to 3 deduplicated lessons per postmortem and 20 active rules; older rules are archived.

The final evaluation of the active strategy requires at least 5,000 fills, a positive 95% confidence interval on mean net P&L per trade, a deflated Sharpe probability of at least 0.95, at least three of four positive months, limited concentration of profit in the best five days, and positive P&L after an extra 1 cent of slippage per contract.

**Changes from v2:** The per-market trigger missed accumulated small losses, so it became cumulative. The fixed template constrained what the bots could try, so they were allowed to work out their own strategies inside a sandbox. Participation and harness-imposed exits were removed so that promotion depended on P&L after fees and on the strategy's own risk management. Memory and model-call fixes were applied during the run to remove generic rules and reduce token use.

**Result:** Codex completed all 11,491 markets and ended at $4,717.12 (−5.66%), paying $179.18 in fees. Monthly P&L was −$55.44 in September, −$75.50 in October, −$78.59 in November and −$72.25 in December. Codex ran 5 postmortems, saved 9 lessons and registered 7 proposals. **None of the proposals was judged.** A bug introduced in commit `d9a2833` compared proposal IDs with shadow-test objects, so every completed shadow test was skipped; 3 proposals finished their shadow tests and 4 remained queued. Codex therefore used its initial policy for the whole window. Gemini did not trade in this run. v3 is invalid as a learning test and is kept only as a no-learning baseline.

## v4 — Judging fix (in progress)

- **Environment, data, fills, fees, sandbox:** Unchanged from the end of v3. Each bot started fresh with $5,000, empty memory and a new initial policy from the August 2026 summary.
- **Triggers:** Unchanged. Postmortems at cumulative −$50 or on a harness fault, plus periodic proposals every two simulated days if a shadow slot is free.
- **Judging and promotion:** Same promotion criteria as v3. Commit `ce9b141` fixed the comparison so completed shadow tests are judged, fixed an error in cleanup after promotion, and added an end-to-end regression test using the real judge. A dry check before launch confirmed that both rejection and promotion work: one test candidate was rejected and another was promoted.
- **Memory:** Unchanged; 3 lessons per postmortem and 20 active rules.

**Changes from v3:** Only the judging fix and its verification. A fresh run was started instead of continuing v3, because v3 had run four months without judging any candidate.

**Result (in progress):** Codex started trading on Jan 1, 2027 at about 6:21 PM CT. Gemini joined at 7:53 PM CT after its usage quota reset. Snapshot below: **Jan 1, 2027, 8:44 PM CT.**

| Bot | Markets done (of 11,491) | Paper cash | Return after fees | Trade events | Postmortem calls | Active memory rules |
|---|---:|---:|---:|---:|---:|---:|
| Codex | 3,300 | $4,856.43 | −2.87% | 4,730 | 2 | 6 |
| Gemini | 600 | $4,741.41 | −5.17% | 4,357 | 3 | 9 |

Judging now works. Codex's first three improvement candidates beat the incumbent by +$28.84, +$29.56 and +$52.77, but all three were rejected because their 95% confidence intervals included zero. At 7:17 PM CT, `prop_codex_20260907_4` became the first promotion: a risk-reduction candidate that gained $23.20 over the incumbent and lowered maximum drawdown from 0.86% to 0.38%. Codex has since promoted three more risk-reduction candidates (+$13.50, +$4.25 and +$0.26 versus the incumbent), for 4 promotions and 3 rejections in total.

Codex converged to a near-idle strategy, making about 56 trades over 800 markets. With few trades it accumulates little loss, so loss postmortems no longer fire. Its periodic proposals continue, but the two in shadow testing both show a $0.00 difference so far. Gemini trades aggressively and keeps triggering postmortems. In its first 5 simulated days it saved 9 memory rules and put 3 proposals into shadow testing. All three of those Gemini proposals are ahead of its incumbent so far, but none has reached 500 markets. The same rules have therefore produced repeated testing in one bot and very little new learning in the other.

## v5 — Planned, not built

v4 will finish under its current rules. The following changes are planned for v5; exact thresholds have not been set.

- **Scheduled improvement reviews:** Review each bot every ~500 markets regardless of P&L, so a flat or idle strategy still gets new ideas tested.
- **Idle trigger:** Very few trades or flat P&L over a stretch of markets prompts a review to look for an edge. This is a prompt only; bots are not forced to trade.
- **Fills and adverse selection:** Stricter checks on simulated fills and on one-sided fills that leave the bot holding the losing side.
- **Promotion:** Fee-aware promotion gates, so candidates must clear trading costs.
- **Risk limits:** Clearer limits on how much risk a strategy can take.
- **Result:** None yet.
