# v5 — Planned judging and review changes

[← v4](v4.md) · [Harness changelog index](../HARNESS_CHANGELOG.md)


## Status

**Planned; not built.** None of these changes are running. v4 will finish under its current rules. Exact thresholds for v5 have not been set. Evidence below is from the v4 snapshot at **Jan 1, 2027, 8:59 PM CT**. All dollar figures are simulated.

## Goal

Promote strategies on their measured P&L and risk regardless of the label a bot gives them, prevent promotion of strategies that stop trading, and keep both bots reviewing and proposing ideas when P&L is flat.

## Harness rules

v5 is expected to start from the v4 rules below. Unchanged areas are summarized here; the planned changes are listed in the next section.

### Environment

Paper only, with Codex and Gemini isolated and $5,000 virtual each in v4. Each bot writes its own Python strategy and chooses its own prices and exits. No change to this setup has been specified.

### Data

v4 uses only Kalshi KXBTC15M contract data, with a lookahead guard, over Sep 1–Dec 31, 2026 (11,491 markets). No data change has been specified.

### Fills and fees

v4 fills only when a trade prints strictly through a resting limit, and charges a $0.02 per contract commission. v5 will add stricter fill and adverse-selection checks.

### Sandbox

v4 runs strategy code in a restricted subprocess with no file or network access. No sandbox change has been specified.

### Triggers

v4 runs a postmortem at a cumulative −$50 or on a harness fault, and allows a periodic proposal every two simulated days. v5 adds a scheduled improvement review every ~500 markets and an idle trigger.

### Memory

v4 allows 3 new lessons per postmortem and 20 active memory rules. No change to these caps has been specified.

### Judging and promotion

v4 tests registered candidates alongside the incumbent on 500 markets, with up to 3 shadow tests per bot. v5 keeps the shadow-test approach unless later specified otherwise, but changes how a candidate is promoted: the judge ignores the bot's label, uses about 80% confidence for improvements, and requires a meaningful drawdown reduction and continued trading for risk reduction.

## What changed from the previous version and why

Nothing has been implemented yet. The following changes are planned in response to v4.

### 1. Ignore the self-label

- **Change:** Every proposal goes through both the improvement test and the risk-reduction test. The harness decides from the measured results.
- **v4 evidence:** Codex's first three `improve` proposals were rejected; it then switched to `cut_risk` and received five consecutive promotions. Gemini labeled its first three proposals `improve`, and all three were rejected even though they reduced drawdown far more in absolute terms.

### 2. Loosen the improvement test

- **Change:** Use about 80% confidence instead of 95%. Automatically promote a candidate when its P&L is better and its risk is clearly lower.
- **v4 evidence:** All six judged `improve` proposals beat the incumbent and met their own pass lines, and all six were rejected because the 95% confidence interval included zero. Gemini's `20260901_1` gained $193.81 over the incumbent and cut maximum drawdown from 4.22% to 0.37%, with a worst day of −$3.68 versus −$45.30. Its `20260903_2` gained $210.33 and cut drawdown from 4.44% to 0.11%.

### 3. Tighten the risk-reduction test

- **Change:** Require a meaningful drop in maximum drawdown, not an equal or negligible change. Do not promote a candidate that stops trading entirely.
- **v4 evidence:** Codex's `20261001_16` was promoted with results identical to the incumbent: +$0.00, 0% versus 0% drawdown, and no fills. The existing condition allows equal drawdown. Its preceding promotion had only 2 fills. Codex then remained near idle, with no additional trade events while it moved from 3,300 to 3,700 markets between 8:44 PM and 8:59 PM CT.

### 4. Add scheduled reviews and an idle trigger

- **Change:** Run an improvement review every ~500 markets regardless of P&L. Very few trades or flat P&L over a stretch triggers a review prompt. The idle trigger does not force the bot to trade.
- **v4 evidence:** Codex ran only 2 loss postmortems and saved 6 memory rules. After becoming near idle, it stopped triggering loss postmortems, although periodic proposals every two simulated days continued. Gemini kept trading and had 5 postmortems and 15 memory rules after 1,000 markets. The same harness therefore produced very different amounts of review depending on whether a bot kept losing.

### 5. Add stricter fill and adverse-selection checks, fee-aware promotion gates, and clearer risk limits

- **Change:** Tighten how simulated fills are accepted, check for adverse selection, require promoted strategies to clear trading costs, and define clearer risk limits.
- **v4 evidence:** Both bots are losing in v4: Codex −2.87% after 3,700 markets and Gemini −8.87% after 1,000 markets. Gemini's incumbent had worst days around −$45. v3, which used the same execution rules, showed the cost problem: Codex paid $179.18 in fees out of a $282.88 net loss, and one-sided fills left it on the side the market moved against. Some v4 candidates showed large relative gains with very few fills; Gemini's `20260905_3` was +$224.20 versus the incumbent on 2 fills, mostly by avoiding the incumbent's losses. The v4 harness sets size limits but leaves stops and daily risk limits to each strategy.

### 6. Review the remaining `participation_ok` field

- **Change:** Check why `participation_ok` is still computed after the participation rule was dropped, and either remove it or document it explicitly as a diagnostic.
- **v4 evidence:** The v4 runner still passes the old settings, 0.5 fills per market and 25 trades, to the judge. The judge records `participation_ok` and `trades_ok`, but neither affects promotion. Four of Codex's five promotions had `participation_ok` set to false. The daily check also still warns when the active strategy falls below 0.5 fills per market. This makes the records look as if an old rule still applies.

## Results

No results. v5 has not been built or run.

## Known issues/loopholes

- Loosening the improvement test to about 80% confidence increases the chance of promoting a change that is due to noise.
- An automatic promotion based on higher P&L and lower risk needs a clear definition of "clearly lower"; otherwise a strategy that nearly stops trading could pass through this route. Gemini's rejected `20260905_3` is an example: it reduced risk sharply but made only 2 fills.
- Scheduled reviews add model calls and token use.
- The target thresholds, the definition of an idle period, and the interaction between the new risk-reduction rules and the broader removal of participation requirements still need to be decided.

## What the next version fixes

No later version has been proposed. Before a v5 run starts, its judging changes should be checked with cases covering rejection, promotion through each test, and a candidate identical to the incumbent.

---

[← v4](v4.md) · [Harness changelog index](../HARNESS_CHANGELOG.md)
