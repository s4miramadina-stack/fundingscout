"""CLI: python -m fundingscout scan|paper|loop  (paper-only, read-only data)."""
import argparse
import json
import os
import sys
import time

from . import __version__, config, core, hl, notify, paper


def snapshot(fixture_dir=None):
    if fixture_dir:
        with open(os.path.join(fixture_dir, "metaAndAssetCtxs.json")) as f:
            mac = json.load(f)
        with open(os.path.join(fixture_dir, "predictedFundings.json")) as f:
            pf = json.load(f)
        return mac, pf
    return hl.fetch_snapshot()


def analyse(cfg, fixture_dir=None):
    mac, pf = snapshot(fixture_dir)
    markets = core.parse_markets(mac)
    rates = core.parse_predicted(pf)
    return core.rank(markets, rates, cfg), rates


def fmt_rows(rows, top):
    out = [f"{'COIN':<10}{'LONG':<12}{'SHORT':<12}{'SPREAD%APR':>11}{'BE(h)':>8}{'NET%APR':>9}{'OI$M':>8}"]
    for r in rows[:top]:
        out.append(f"{r['coin']:<10}{r['long']:<12}{r['short']:<12}{r['spread_apr_pct']:>11.2f}"
                   f"{r['breakeven_hours']:>8.1f}{r['net_apr_over_hold_pct']:>9.2f}{r['oi_usd']/1e6:>8.1f}")
    return "\n".join(out)


def cmd_scan(a, cfg):
    rows, _ = analyse(cfg, a.fixtures)
    if a.json:
        print(json.dumps(rows[:a.top], indent=2))
    else:
        print(fmt_rows(rows, a.top))
        print(f"\n{len(rows)} coins passed OI >= ${cfg['min_oi_usd']:,.0f}; "
              f"net APR assumes {cfg['assumed_hold_hours']}h hold, taker fees both legs in+out. PAPER ONLY.")


def tick(a, cfg):
    rows, rates = analyse(cfg, a.fixtures)
    led = paper.load(a.ledger, cfg)
    events = paper.step(led, rows, rates, cfg)
    paper.save(a.ledger, led)
    s = paper.summary(led)
    for ev in events:
        line = f"[paper] {ev['kind']} {ev['coin']} " + json.dumps({k: v for k, v in ev.items() if k not in ('kind', 'coin', 'ts')})
        print(line)
        if ev["kind"] in ("open", "close"):
            notify.send("FundingScout (PAPER) " + line)
    print("[paper] " + json.dumps(s))
    return s


def cmd_paper(a, cfg):
    tick(a, cfg)


def cmd_loop(a, cfg):
    while True:
        try:
            tick(a, cfg)
        except Exception as e:  # keep running on transient API errors
            print(f"[error] {type(e).__name__}: {e}", file=sys.stderr)
        time.sleep(a.interval)


def main(argv=None):
    p = argparse.ArgumentParser(prog="fundingscout", description=f"FundingScout v{__version__} (paper-only)")
    p.add_argument("--config")
    p.add_argument("--fixtures", help="read snapshot JSON from a folder instead of the live API")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan"); s.add_argument("--top", type=int, default=15); s.add_argument("--json", action="store_true")
    for name in ("paper", "loop"):
        q = sub.add_parser(name); q.add_argument("--ledger", default="data/paper-ledger.json")
        if name == "loop":
            q.add_argument("--interval", type=int, default=300)
    a = p.parse_args(argv)
    cfg = config.load(a.config)
    if a.cmd in ("paper", "loop"):
        os.makedirs(os.path.dirname(a.ledger) or ".", exist_ok=True)
    {"scan": cmd_scan, "paper": cmd_paper, "loop": cmd_loop}[a.cmd](a, cfg)


if __name__ == "__main__":
    main()
