"""Paper ledger: simulated delta-neutral funding spreads. No orders, no keys.

Accrual model (documented limitation): funding earned between two ticks is
approximated with the spread observed at the PREVIOUS tick times elapsed hours.
Real settlement uses each venue's actual realized rate at its own interval.
Price moves between legs (basis) are NOT modelled in v0.
"""
import json
import os
import time

from .core import apr, round_trip_cost


def new_ledger(cfg):
    return {"version": 1, "equity_usd": cfg["starting_equity_usd"],
            "open": {}, "closed": [], "events": []}


def load(path, cfg):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return new_ledger(cfg)


def save(path, ledger):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ledger, f, indent=2)
    os.replace(tmp, path)


def _event(ledger, kind, **kw):
    ev = {"ts": kw.pop("ts"), "kind": kind, **kw}
    ledger["events"].append(ev)
    return ev


def step(ledger, rows, rates_by_coin, cfg, now=None):
    """Advance the paper book one tick. Returns list of new events."""
    now = now if now is not None else time.time()
    fees, notional = cfg["fees"], cfg["notional_usd"]
    new = []
    # 1) accrue + exit checks on open positions
    for coin, pos in list(ledger["open"].items()):
        hrs = max(0.0, (now - pos["last_ts"]) / 3600.0)
        pos["funding_usd"] += pos["last_spread_h"] * hrs * pos["notional_usd"]
        pos["last_ts"] = now
        r = rates_by_coin.get(coin, {})
        if pos["long"] in r and pos["short"] in r:
            spread_h = r[pos["short"]] - r[pos["long"]]
        else:
            spread_h = 0.0  # a leg disappeared -> treat as no edge
        pos["last_spread_h"] = spread_h
        if apr(spread_h) * 100 < cfg["exit_min_spread_apr_pct"]:
            pos["weak_ticks"] += 1
        else:
            pos["weak_ticks"] = 0
        if pos["weak_ticks"] >= cfg["exit_confirm_ticks"]:
            close_fee = (fees[pos["long"]] + fees[pos["short"]]) * pos["notional_usd"]
            pnl = pos["funding_usd"] - pos["open_fee_usd"] - close_fee
            ledger["equity_usd"] += pnl
            rec = dict(pos, closed_ts=now, close_fee_usd=close_fee, pnl_usd=pnl)
            ledger["closed"].append(rec)
            del ledger["open"][coin]
            new.append(_event(ledger, "close", ts=now, coin=coin,
                              pnl_usd=round(pnl, 4),
                              held_h=round((now - pos["opened_ts"]) / 3600, 2)))
        elif pos["weak_ticks"] > 0:
            new.append(_event(ledger, "weak", ts=now, coin=coin,
                              tick=pos["weak_ticks"],
                              spread_apr_pct=round(apr(spread_h) * 100, 2)))
    # 2) entries
    for row in rows:
        if len(ledger["open"]) >= cfg["max_open_positions"]:
            break
        if row["coin"] in ledger["open"]:
            continue
        if row["net_apr_over_hold_pct"] < cfg["entry_min_net_apr_pct"]:
            continue
        if row["breakeven_hours"] > cfg["entry_max_breakeven_h"]:
            continue
        open_fee = round_trip_cost(fees, row["long"], row["short"]) / 2 * notional
        ledger["open"][row["coin"]] = {
            "coin": row["coin"], "long": row["long"], "short": row["short"],
            "opened_ts": now, "last_ts": now, "notional_usd": notional,
            "entry_spread_apr_pct": row["spread_apr_pct"],
            "last_spread_h": row["spread_hourly"], "funding_usd": 0.0,
            "open_fee_usd": open_fee, "weak_ticks": 0,
        }
        new.append(_event(ledger, "open", ts=now, coin=row["coin"],
                          long=row["long"], short=row["short"],
                          spread_apr_pct=row["spread_apr_pct"],
                          breakeven_h=row["breakeven_hours"]))
    return new


def summary(ledger):
    closed = ledger["closed"]
    wins = sum(1 for c in closed if c["pnl_usd"] > 0)
    return {"equity_usd": round(ledger["equity_usd"], 2),
            "open": len(ledger["open"]), "closed": len(closed), "wins": wins,
            "realized_usd": round(sum(c["pnl_usd"] for c in closed), 4),
            "unrealized_funding_usd": round(sum(p["funding_usd"] for p in ledger["open"].values()), 4)}
