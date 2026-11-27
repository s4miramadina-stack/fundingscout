import json, os, unittest
from fundingscout import config, core, paper

FX = os.path.join(os.path.dirname(__file__), "fixtures")


def load():
    with open(os.path.join(FX, "metaAndAssetCtxs.json")) as f:
        mac = json.load(f)
    with open(os.path.join(FX, "predictedFundings.json")) as f:
        pf = json.load(f)
    return core.parse_markets(mac), core.parse_predicted(pf)


class Core(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load()
        self.markets, self.rates = load()

    def test_hourly_normalisation(self):
        # Binance 4h interval: -0.0004 / 4 = -0.0001 per hour
        self.assertAlmostEqual(self.rates["AAA"]["binance"], -0.0001)
        # missing interval -> 8h default
        self.assertAlmostEqual(self.rates["BBB"]["binance"], 0.0001 / 8)
        self.assertNotIn("bybit", self.rates["AAA"])  # null venue dropped

    def test_filters(self):
        rows = core.rank(self.markets, self.rates, self.cfg)
        coins = [r["coin"] for r in rows]
        self.assertIn("AAA", coins)          # OI 100k*50 = $5M
        self.assertNotIn("SMALL", coins)      # OI too small
        self.assertNotIn("DEAD", coins)       # delisted

    def test_spread_and_breakeven(self):
        row = [r for r in core.rank(self.markets, self.rates, self.cfg) if r["coin"] == "AAA"][0]
        self.assertEqual((row["long"], row["short"]), ("binance", "hyperliquid"))
        spread = 0.0001 - (-0.0001)
        self.assertAlmostEqual(row["spread_apr_pct"], round(spread * 8760 * 100, 2))
        cost = 2 * (0.0005 + 0.00045)
        self.assertAlmostEqual(row["breakeven_hours"], round(cost / spread, 1))


class Paper(unittest.TestCase):
    def test_open_then_two_tick_exit(self):
        cfg = config.load()
        markets, rates = load()
        rows = core.rank(markets, rates, cfg)
        led = paper.new_ledger(cfg)
        ev = paper.step(led, rows, rates, cfg, now=0)
        self.assertIn("AAA", led["open"])
        self.assertEqual(ev[0]["kind"], "open")
        flat = {"AAA": {"binance": 0.0, "hyperliquid": 0.0}}
        # tick 1 weak (rollover reset) -> still open
        paper.step(led, [], flat, cfg, now=3600)
        self.assertIn("AAA", led["open"])
        # spread recovers -> weak counter resets
        paper.step(led, [], rates, cfg, now=7200)
        self.assertEqual(led["open"]["AAA"]["weak_ticks"], 0)
        # two consecutive weak ticks -> closed
        paper.step(led, [], flat, cfg, now=10800)
        paper.step(led, [], flat, cfg, now=14400)
        self.assertNotIn("AAA", led["open"])
        c = led["closed"][0]
        # funding accrued: 1h @0.0002 (t0->1h) + 1h @0 + 1h @0.0002 + 1h @0
        self.assertAlmostEqual(c["funding_usd"], 2 * 0.0002 * 1000, places=6)
        fees = 2 * (0.0005 + 0.00045) * 1000
        self.assertAlmostEqual(c["pnl_usd"], 0.4 - fees, places=6)


if __name__ == "__main__":
    unittest.main()
