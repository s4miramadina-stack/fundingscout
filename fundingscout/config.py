"""Default config. Override with a JSON file via --config."""
import json

DEFAULTS = {
    # Taker fees as fractions, base (lowest-volume) tier. Verify on each venue's
    # fee page before trusting results; conservative values on purpose.
    "fees": {"hyperliquid": 0.00045, "binance": 0.0005, "bybit": 0.00055},
    "min_oi_usd": 2_000_000,       # Hyperliquid open interest filter
    "assumed_hold_hours": 72,      # horizon used to rank net APR
    "entry_min_net_apr_pct": 20.0, # paper entry: net APR over hold >= this
    "entry_max_breakeven_h": 24.0, # paper entry: fees recovered within this
    "exit_min_spread_apr_pct": 5.0,# exit when spread APR falls below this...
    "exit_confirm_ticks": 2,       # ...for N consecutive ticks (rollover guard)
    "max_open_positions": 3,
    "notional_usd": 1000.0,        # paper notional per leg
    "starting_equity_usd": 10000.0,
}


def load(path=None):
    cfg = json.loads(json.dumps(DEFAULTS))
    if path:
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg
