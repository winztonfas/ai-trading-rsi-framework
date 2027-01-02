# Kalshi KXBTC15M harness changelog

Live page: [rsi-agent-loop](https://rsi-agent-loop.apps.grok.bot) (public, updates live).

**Status:** v4 is running; v5 is planned and not built. Snapshot as of Jan 1, 2027, 8:53 PM CT.

All runs are paper trading on Kalshi's 15-minute Bitcoin contracts (KXBTC15M). Every dollar figure is simulated. Times are America/Chicago (CT).

## v4 (current, running)

v4 started fresh on Jan 1, 2027: Codex began trading at about 6:21 PM CT and Gemini joined at 7:53 PM CT after its usage quota reset. It kept the v3 rules and fixed the shadow-judging bug in commit `ce9b141`. A dry check before launch confirmed that both rejection and promotion work.

### Environment and execution

- **Environment:** Two isolated bots, Codex and Gemini, each start with $5,000 of virtual cash. There is no order routing to a broker. Each bot writes its own Python strategy with `decide(state)`, called every 30 seconds, and optional `on_fill` and `on_settle` hooks. The bot chooses its own prices, entries, stops and exits. The harness imposes no stop-loss, take-profit or daily loss halt. Limits are 10 contracts per order and 20 combined YES and NO contracts per market; short selling is not allowed, and cash cannot go negative.
- **Models:** Codex uses gpt-6.3-astra at max effort. Gemini uses gemini-helium-xhigh at xhigh effort. The models write and revise strategies; between model calls, the strategy code trades on its own. If a bot hits a usage limit, it checkpoints and waits while the other bot continues.
- **Data:** All 11,491 KXBTC15M contracts from Sep 1 to Dec 31, 2026, replayed in chronological order. Each bot writes its initial strategy from an August 2026 summary. Only Kalshi contract data is available: strike, times, completed bid/ask candles, the last 200 trades, and up to 20 recently settled markets. There is no outside BTC spot feed. A lookahead guard blocks future data, and the current market's result is hidden until settlement.
- **Fills:** Orders become active after 1 second. A buy fills only when a non-block trade prints strictly below the limit, and a sell only when one prints strictly above it. Partial fills are allowed up to the traded volume, and that volume is not reused across orders. Open positions settle at $1 or $0 when the market closes.
- **Fees:** All fills are billed as maker orders. The Kalshi maker fee is $0, and each contract pays a $0.02 commission ($0.01 clearing plus $0.01 exchange). The fee schedule also defines a Kalshi taker fee of 0.07 × C × P × (1 − P), rounded up to the cent, but v4 fills are passive. Settlement is free.
- **Sandbox:** Each bot has a separate process and a 0700 folder for its account, memory, registry and checkpoints, with a path guard before every model call. Both bots run as the same operating-system user. Strategy code is checked before loading and runs in a restricted subprocess with no file or network access; only `collections`, `math`, `numpy` and `statistics` can be imported. Code and persistent strategy state are each limited to 64 KB. Each call is limited to 0.25 seconds of CPU time and 0.5 seconds of wall time; an exception or timeout produces no action and counts as a harness fault. Model calls run in fresh temporary directories with tools disabled.

### Learning loop

- **Postmortem trigger:** Checked after every market. When net P&L after fees since the start, or since the last loss postmortem, reaches −$50 or worse, a postmortem runs at the end of that simulated day. It covers all losing markets in that period, after which the baseline resets to the current cash. A harness fault also triggers a day-end postmortem. The model is shown the 35 worst losses plus any harness faults; other losses are summarized in aggregate.
- **Postmortem routing:** Model lessons become memory rules. Harness issues are recorded as code guards. Algorithm issues register at most one candidate per postmortem batch. A postmortem never changes the active strategy directly.
- **Periodic proposals:** At day end, if two or more simulated days have passed since the last proposal and a shadow slot is free, the bot proposes another candidate. A postmortem that produces a candidate resets this counter and skips the periodic proposal for that day.
- **Memory:** At most 3 new, deduplicated lessons per postmortem and 20 active rules per bot. Older, duplicate and generic rules are archived. Active rules are passed to the strategy and to later model calls.
- **Shadow tests:** Each proposal is registered before testing in a hash-chained registry, with the bot's chosen `kind`, its own `pass_line` (minimum total dollar improvement), a prediction and a worst case. A registered pass line can only be raised. Each bot runs up to 3 concurrent shadow tests; additional proposals wait in a queue. The candidate and a copy of the incumbent run on the same next 500 markets, with separate virtual accounts, and are scored on per-market P&L after fees.
- **After a verdict:** The first promoted candidate becomes the active strategy. All other active shadow tests are discarded because they were compared against the previous incumbent. Freed slots are filled from the queue.

### Judging

The bot labels each of its own proposals as `improve` or `cut_risk`. The harness uses that label without checking it, and applies only the corresponding test.

| Check | `improve` | `cut_risk` |
|---|---|---|
| PairedInterval | Required: the 95% confidence interval on the paired per-market difference must be entirely above zero | Not required |
| Pass line | Required: total difference in P&L after fees must be at least the bot's own `pass_line` | Not required; bots are told to set it to 0 |
| NoRegression | Not required | Required: mean per-market P&L may not fall by more than 0.01 on the judge's normalized scale, so a small decline can pass |
| Maximum drawdown | Recorded only | Required: candidate maximum drawdown must be less than or equal to the incumbent's |
| Worst day | Recorded only | Recorded only |
| Deflated Sharpe ratio (DSR) | Warning only | Warning only |
| Participation and trade count | Recorded only | Recorded only |

The judge calculates all three statistical selectors for every proposal, but the verdict uses only the selector for the bot's label. P&L is normalized to a 0–1 scale before these tests, so the reported confidence intervals are not in dollars. For example, Codex's last promoted proposal had identical results to the incumbent and still received an interval of [−0.0100, +0.0100].

DSR is computed on the paired differences and adjusted for the number of trials. A warning is recorded when there are at least 5 trials and DSR is below 0.95; it does not block promotion.

`participation_ok` is still calculated as fills per market of at least 0.5, and `trades_ok` as at least 25 trades, because the runner still passes the old configuration values. Neither affects promotion. The daily check also still writes a warning when the active strategy's rolling fill rate drops below 0.5.

The final evaluation, separate from shadow promotion, requires at least 5,000 fills, a positive 95% confidence interval on mean net P&L per trade, DSR of at least 0.95, at least three of four positive months, less than 50% of profit from the best five days, and positive P&L after an extra 1 cent of slippage per contract.

### Observed behavior so far (in progress)

**Snapshot as of Jan 1, 2027, 8:53 PM CT.** These are interim results.

| Bot | Markets done (of 11,491) | Paper cash | Return after fees | Max drawdown | Trade events | Postmortem calls | Active memory rules |
|---|---:|---:|---:|---:|---:|---:|---:|
| Codex | 3,500 | $4,856.43 | −2.87% | 2.87% | 4,730 | 2 | 6 |
| Gemini | 800 | $4,649.43 | −7.01% | 7.02% | 5,750 | 4 | 12 |

All judgments so far (candidate vs incumbent over 500 markets):

| Proposal | Bot's label | P&L difference | Max drawdown | Worst day | Candidate fills | Verdict |
|---|---|---:|---:|---:|---:|---|
| codex 20260901_1 | improve | +$28.84 | 0.49% vs 1.08% | −$4.99 vs −$11.44 | 534 | Rejected |
| codex 20260903_2 | improve | +$29.56 | 0.45% vs 1.04% | −$5.88 vs −$11.51 | 428 | Rejected |
| codex 20260905_3 | improve | +$52.77 | 0.003% vs 1.07% | −$0.15 vs −$12.21 | 8 | Rejected |
| codex 20260907_4 | cut_risk | +$23.20 | 0.38% vs 0.86% | −$4.38 vs −$12.21 | 514 | Promoted |
| codex 20260913_7 | cut_risk | +$13.50 | 0.09% vs 0.36% | −$0.88 vs −$4.13 | 120 | Promoted |
| codex 20260919_10 | cut_risk | +$4.25 | 0.007% vs 0.095% | −$0.16 vs −$1.16 | 8 | Promoted |
| codex 20260925_13 | cut_risk | +$0.26 | 0.002% vs 0.008% | −$0.11 vs −$0.24 | 2 | Promoted |
| codex 20261001_16 | cut_risk | +$0.00 | 0% vs 0% | $0 vs $0 | 0 | Promoted |
| gemini 20260901_1 | improve | +$193.81 | 0.37% vs 4.22% | −$3.68 vs −$45.30 | 706 | Rejected |
| gemini 20260903_2 | improve | +$210.33 | 0.11% vs 4.44% | −$1.51 vs −$45.30 | 76 | Rejected |

Some Codex proposals not listed here were discarded as stale when another candidate was promoted.

- **Codex:** Its first three `improve` proposals were rejected even though all three beat the incumbent and met their own pass lines; each confidence interval included zero. Codex then switched to `cut_risk` and received five consecutive promotions. It converged to near-idle trading: its last recorded trade event was on simulated Oct 1, and its trade count stayed at 4,730 between the 8:44 PM and 8:53 PM CT snapshots while it advanced from 3,300 to 3,500 markets. Without further losses, it has had no loss postmortem beyond its first two. It still makes periodic proposals; its two most recent ones were labeled `improve` again but are no longer active shadow tests.
- **Gemini:** Both judged proposals were labeled `improve` and rejected only because the lower bound of the 95% confidence interval was slightly below zero (−0.0063 and −0.0059 on the normalized scale). Both had far higher P&L and much lower risk than the incumbent, and both met their pass lines. Gemini keeps trading and triggering postmortems, and has saved 12 memory rules. It has two shadow tests in progress: `20260905_3` (`improve`, 308/500 markets, +$134.71) and `20260907_4` (`cut_risk`, 116/500 markets, +$50.58).

### Known loophole: self-labeling

Because the bot chooses the label, it also chooses which test its proposal faces. The prompts show both sets of criteria, and each bot sees its recent judgments. Codex learned that `cut_risk` is the easy gate and relabeled its proposals after its `improve` proposals were rejected. It then got five straight `cut_risk` promotions. The last one, `prop_codex_20261001_16`, had results identical to the incumbent (+$0.00, 0% vs 0% drawdown, no fills) and still passed, because "drawdown ≤ incumbent" allows equal drawdown. Gemini labeled its proposals `improve` and received the strict test, even though its versions reduced drawdown and worst-day losses by much more than Codex's did. v5 item 1 closes this loophole by ignoring the self-label.

**Takeaway:** The judge is too strict on `improve`, too loose on `cut_risk`, and gameable through self-labeling.

## v5 (planned, not built)

v4 will finish under its current rules. Exact thresholds for the following changes have not been set.

1. **Ignore the self-label.** Every proposal goes through both the improvement test and the risk-reduction test, regardless of how the bot labels it.
2. **Loosen the improvement test.** Use about 80% confidence instead of 95%, and automatically promote a candidate when its P&L is better and its risk is clearly lower.
3. **Tighten the risk-reduction test.** Require a meaningful drop in maximum drawdown, not an equal or negligible change, and do not promote a candidate that stops trading entirely.
4. **Add regular reviews.** Run an improvement review every ~500 markets regardless of P&L. Add an idle trigger when a bot makes very few trades or its P&L stays flat; this prompts a review and does not force trading.
5. **Improve execution and risk checks.** Add stricter fill and adverse-selection checks, fee-aware promotion gates, and clearer risk limits.
6. **Review `participation_ok`.** Check why it is still computed after the participation rule was dropped, and decide whether to remove it or keep it explicitly as a diagnostic.

## History: v1–v3

- **v1 (version A):** Both bots tuned a fixed 14-setting template once a month. New settings were kept if they returned more over the same training months. Bots ran in separate bubblewrap sandboxes and saw blinded data. On the November–December 2026 holdout, Codex returned +0.02% on 41 trades and Gemini −12.49% on 1,372 trades; the in-sample gate rewarded trading less.
- **v2:** Moved to a single forward replay of Sep–Dec 2026 with paired 500-market shadow tests, while keeping a parameter template. Promotion also required at least 0.5 fills per market and 25 trades. An initial agent-rsi run was discarded because of judging-unit and missing-context bugs. v2 itself was stopped and archived as invalid: postmortems triggered only on a single-market loss above $50, which never happened, so neither bot ran a postmortem. Codex still made periodic proposals and promoted 8 risk-reduction candidates.
- **v3:** Bots wrote their own Python strategies in a restricted subprocess sandbox, using Kalshi contract data only after the Binance BTC spot feed was removed. Postmortems changed to the cumulative −$50 trigger, and the participation and harness-imposed exit rules were removed. A security review fixed P0–P2 issues. During the run, memory was capped after a bug produced 1,013 generic rules, and model calls were isolated, cutting postmortem usage from about 1.7 million tokens to about 13,000. Codex ended at $4,717.12 (−5.66%) with $179.18 in fees; Gemini did not trade. A runner bug from commit `d9a2833` meant none of Codex's 7 proposals was judged, so v3 is invalid as a learning test and is kept as a no-learning baseline.
