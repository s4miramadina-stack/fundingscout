"""Pure functions: normalize funding to hourly/APR, rank cross-venue spreads.

Sign convention (same on all three venues): positive funding = longs pay shorts.
A delta-neutral spread is LONG on the venue with the lower rate and SHORT on the
venue with the higher rate; it earns (high - low) per hour while both legs hold.
"""

HOURS_PER_YEAR = 24 * 365
VENUE_NAMES = {"HlPerp": "hyperliquid", "BinPerp": "binance", "BybitPerp": "bybit"}
# Default funding interval if the API omits it (Binance/Bybit standard is 8h).
DEFAULT_INTERVAL_H = {"HlPerp": 1, "BinPerp": 8, "BybitPerp": 8}


def hourly_rate(venue_key, info):
    """Funding per hour as a fraction, or None if the venue has no market."""
    if not info:
        return None
    try:
        rate = float(info.get("fundingRate"))
    except (TypeError, ValueError):
        return None
    interval = info.get("fundingIntervalHours") or DEFAULT_INTERVAL_H.get(venue_key, 8)
    return rate / float(interval)


def apr(hourly):
    return hourly * HOURS_PER_YEAR


def parse_markets(meta_and_ctxs):
    """Map coin -> {oi_usd, mark, vol_usd, delisted} from metaAndAssetCtxs."""
    universe, ctxs = meta_and_ctxs[0]["universe"], meta_and_ctxs[1]
    out = {}
    for u, c in zip(universe, ctxs):
        try:
            mark = float(c.get("markPx") or 0)
            oi = float(c.get("openInterest") or 0) * mark
            vol = float(c.get("dayNtlVlm") or 0)
        except (TypeError, ValueError):
            continue
        out[u["name"]] = {"oi_usd": oi, "mark": mark, "vol_usd": vol,
                          "delisted": bool(u.get("isDelisted"))}
    return out


def parse_predicted(predicted):
    """Map coin -> {venue_name: hourly_rate} (only venues that list the coin)."""
    out = {}
    for coin, venues in predicted:
        rates = {}
        for vkey, info in venues:
            h = hourly_rate(vkey, info)
            if h is not None and vkey in VENUE_NAMES:
                rates[VENUE_NAMES[vkey]] = h
        out[coin] = rates
    return out


def round_trip_cost(fees, long_venue, short_venue):
    """Taker fee fraction to open AND close both legs (4 fills)."""
    return 2 * (fees[long_venue] + fees[short_venue])


def best_spread(rates, fees):
    """Return the best (long, short, spread_hourly) pair or None."""
    venues = [v for v in rates if v in fees]
    if len(venues) < 2:
        return None
    lo = min(venues, key=lambda v: rates[v])
    hi = max(venues, key=lambda v: rates[v])
    if lo == hi:
        return None
    return lo, hi, rates[hi] - rates[lo]


def rank(markets, rates_by_coin, cfg):
    """Rank opportunities. Returns list of dicts sorted by net APR desc."""
    fees = cfg["fees"]
    rows = []
    for coin, rates in rates_by_coin.items():
        m = markets.get(coin)
        if not m or m["delisted"] or m["oi_usd"] < cfg["min_oi_usd"]:
            continue
        if all(abs(r) < 1e-12 for r in rates.values()):
            continue  # all-zero = stale / not trading
        bs = best_spread(rates, fees)
        if not bs:
            continue
        lo, hi, spread_h = bs
        cost = round_trip_cost(fees, lo, hi)
        breakeven_h = cost / spread_h if spread_h > 0 else float("inf")
        hold = cfg["assumed_hold_hours"]
        net_hold = spread_h * hold - cost
        rows.append({
            "coin": coin, "long": lo, "short": hi,
            "rates_apr": {v: round(apr(r) * 100, 2) for v, r in rates.items()},
            "spread_apr_pct": round(apr(spread_h) * 100, 2),
            "round_trip_cost_pct": round(cost * 100, 4),
            "breakeven_hours": round(breakeven_h, 1),
            "net_over_hold_pct": round(net_hold * 100, 4),
            "net_apr_over_hold_pct": round(net_hold / hold * HOURS_PER_YEAR * 100, 2),
            "oi_usd": round(m["oi_usd"]), "vol_usd": round(m["vol_usd"]),
            "spread_hourly": spread_h,
        })
    rows.sort(key=lambda r: r["net_apr_over_hold_pct"], reverse=True)
    return rows
