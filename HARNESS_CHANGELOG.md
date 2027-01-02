# Kalshi KXBTC15M paper-trading harness changelog

Version history for the simulated Kalshi KXBTC15M paper-trading loop (`agent-rsi`). Two isolated bots—**Codex** (`gpt-6.3-astra`, max effort) and **Gemini** (`gemini-helium-xhigh`, xhigh effort)—each start with $5,000 of virtual cash and trade over Sep 1–Dec 31, 2026 contract data (11,491 markets, no BTC spot, no order routing).

Live status page: [rsi-agent-loop.apps.grok.bot](https://rsi-agent-loop.apps.grok.bot)

| Version | Dates (CT) | Status | Main change | Outcome | Details |
|---|---|---|---|---|---|
| v1 | Dec 29–30, 2026 | Closed | Initial two-bot sandbox loop | Baseline run; exposed sandbox and memory gaps | [v1.md](versions/v1.md) |
| v2 | Dec 30–31, 2026 | Closed | Stricter sandbox, lookahead guard, passive fills | Exposed CLI isolation and memory bloat issues | [v2.md](versions/v2.md) |
| v3 | Jan 1, 2027 | Closed | Isolated model CLI calls, bounded memory, quota auto-resume | Shadow judging bug prevented rejections/promotions | [v3.md](versions/v3.md) |
| v4 | Jan 1–2, 2027 | Closed | Fixed shadow judging; same trading rules as v3 | Codex −2.87% (4,100 mkts), Gemini −10.18% (2,204 mkts); both bots gamed `cut_risk` self-label to zero trades | [v4.md](versions/v4.md) |
| **v5** | **Jan 2, 2027** | **Built (awaiting launch)** | Label-agnostic judging, activity floor, 80% CI + 1,000-mkt extension, scheduled/idle reviews, stricter fills | 164 tests passing + Sep 1–3 smoke test clean; launch held for review | [v5.md](versions/v5.md) |
