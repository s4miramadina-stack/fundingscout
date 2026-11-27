# FundingScout

Paper-only scanner for **cross-venue perpetual funding-rate spreads**, built as the open-source core of an agent for the ETHGlobal *Agentic Markets* hackathon (Dec 2026).

> **PAPER ONLY.** No orders, no exchange API keys, no wallet. It reads public data and simulates positions in a local JSON ledger.

## What it does

1. Pulls one public snapshot from the Hyperliquid info API (`metaAndAssetCtxs` + `predictedFundings`). The latter already contains predicted funding for Hyperliquid, Binance and Bybit, so no CEX API is called.
2. Normalises every rate to **per hour** using each venue's funding interval, then to APR.
3. For each coin with Hyperliquid open interest >= $2M, picks the best delta-neutral pair: **long the lowest-rate venue, short the highest-rate venue**.
4. Subtracts real taker fees for 4 fills (open + close, both legs) and reports **break-even hours** and **net APR over an assumed hold** (default 72h).
5. `paper` mode opens simulated positions that clear the thresholds and closes them only after **2 consecutive weak ticks**, so a predicted-funding reset at settlement rollover does not trigger a false exit and double fees.

## Quick start (Python 3.9+, stdlib only)

```bash
python -m fundingscout scan --top 15          # ranked table
python -m fundingscout scan --json            # machine-readable
python -m fundingscout paper                  # one paper tick -> data/paper-ledger.json
python -m fundingscout loop --interval 300    # paper tick every 5 minutes
python -m unittest discover -s tests          # offline tests (fixtures)
```

Optional Telegram alerts for paper open/close: set `TG_BOT_TOKEN` and `TG_CHAT_ID` in the environment.

Override any default with `--config my.json` (see `fundingscout/config.py`): fees, OI filter, hold horizon, entry/exit thresholds, notional.

## Known limitations (v0)

- Fees are base-tier taker defaults; check each venue's fee page.
- Accrual uses the spread observed at the previous tick, not each venue's realised settlement.
- Basis / price divergence between legs, slippage, borrow and margin are not modelled.
- Predicted funding is a forecast, not a guarantee.

## Roadmap (hackathon week)

- Agent loop that explains each decision in plain language.
- Decision log anchored onchain (Hedera Consensus Service, testnet).
- Agent identity + strategy record via ENS.
- Onchain hedge-leg pricing via Uniswap quotes.

## AI usage

Parts of this code were written with an AI assistant; prompts/specs live in `docs/`.

## License

MIT
