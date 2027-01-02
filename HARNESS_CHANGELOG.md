# Kalshi KXBTC15M harness changelog

Live page: [rsi-agent-loop](https://rsi-agent-loop.apps.grok.bot) (public, updates live).

**Currently running: v4** — in progress as of Jan 1, 2027, 8:59 PM CT. Codex: 3,700 of 11,491 markets, −2.87%, near idle. Gemini: 1,000 markets, −8.87%, still trading and recording lessons.

This experiment compares two isolated AI bots paper trading Kalshi 15-minute Bitcoin contracts, each starting with $5,000 of virtual cash. All results are simulated. Times are CT.

## What we're improving next (v5)

v5 is planned and has not been built. See [versions/v5-planned.md](versions/v5-planned.md) for the v4 evidence behind each change.

1. [Ignore the bot's self-label](versions/v5-planned.md#1-ignore-the-self-label) and run both judging tests on every proposal.
2. [Loosen the improvement test](versions/v5-planned.md#2-loosen-the-improvement-test) to about 80% confidence, and auto-promote when P&L improves and risk is clearly lower.
3. [Tighten the risk-reduction test](versions/v5-planned.md#3-tighten-the-risk-reduction-test): require a meaningful drop in drawdown and continued trading.
4. [Add scheduled reviews](versions/v5-planned.md#4-add-scheduled-reviews-and-an-idle-trigger) every ~500 markets, plus an idle trigger that prompts a review without forcing trades.
5. [Improve execution and risk checks](versions/v5-planned.md#5-add-stricter-fill-and-adverse-selection-checks-fee-aware-promotion-gates-and-clearer-risk-limits) with stricter fill and adverse-selection checks, fee-aware promotion gates, and clearer risk limits.
6. [Review `participation_ok`](versions/v5-planned.md#6-review-the-remaining-participation_ok-field), which is still computed although the participation rule was dropped from promotion.

## Versions

| Version | Dates | Status | Summary | Headline result | Details |
|---|---|---|---|---|---|
| v1 | Dec 30, 2026 – Jan 1, 2027 | Archived | Monthly tuning of a fixed 14-setting template on training months | Nov–Dec holdout: Codex +0.02% (41 trades), Gemini −12.49% (1,372 trades) | [v1.md](versions/v1.md) |
| v2 | Jan 1, 2027, 2:18–2:34 PM CT | Invalid, archived | Forward 500-market shadow tests, still with a parameter template | Stopped early; no postmortems ran because no single market lost $50 | [v2.md](versions/v2.md) |
| v3 | Jan 1, 2027, 4:21–5:44 PM CT | Invalid as a learning test, archived | Bot-written strategies in a restricted sandbox; cumulative loss trigger | Codex ended at $4,717.12 (−5.66%); 0 of 7 proposals judged | [v3.md](versions/v3.md) |
| **v4** | **Jan 1, 2027, 6:21 PM CT – now** | **Running** | Fixed shadow judging; same trading rules as v3 | **In progress:** Codex −2.87%, Gemini −8.87%; 5 Codex promotions, all labeled risk reduction | [v4.md](versions/v4.md) |
| v5 | Not started | Planned | Uniform judging, balanced promotion tests and regular reviews | No results yet | [v5-planned.md](versions/v5-planned.md) |
