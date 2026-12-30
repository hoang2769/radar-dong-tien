import math, random, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect as C
import metrics as M


def walk(n=200, seed=1, drift=0.0):
    r, p, out = random.Random(seed), 100.0, []
    for i in range(n):
        q = p * math.exp(r.gauss(drift, .04))
        v = 1e6 * math.exp(r.gauss(0, .3))
        out.append((i * M.DAY, p, max(p, q) * 1.01, min(p, q) * .99, q, v, v * r.uniform(.4, .6)))
        p = q
    return out


class T(unittest.TestCase):
    def test_net_flow(self):
        self.assertEqual(M.net_flow(100, 60), 20)   # mua 60, bán 40

    def test_rsi_extremes(self):
        self.assertEqual(M.rsi(list(range(1, 40)))[-1], 100)
        self.assertEqual(M.rsi(list(range(40, 1, -1)))[-1], 0)
        self.assertEqual(M.rsi([5.0] * 40)[-1], 50)

    def test_spike_found_and_sell_ignored(self):
        k = walk()
        v = [x[5] for x in k]; n = [M.net_flow(x[5], x[6]) for x in k]
        v[150], n[150] = 2e7, 1e7
        self.assertTrue(M.spikes(v, n)[150])
        n[150] = -1e7
        self.assertFalse(M.spikes(v, n)[150])

    def test_no_lookahead(self):
        k = walk(260)
        full, cut = M.indicators(k), M.indicators(k[:180])
        self.assertEqual(M.scores(full, 179), M.scores(cut, 179))
        self.assertEqual(full["sp"][:180], cut["sp"])

    def test_scores_range_and_direction(self):
        for s in range(30):
            sc = M.scores(M.indicators(walk(seed=s)), 199)
            self.assertTrue(all(0 <= x <= 100 for x in sc.values()))
        up = M.scores(M.indicators(walk(drift=.02)), 199)
        dn = M.scores(M.indicators(walk(drift=-.02)), 199)
        self.assertGreater(up["bull"], dn["bull"])
        self.assertGreater(up["sust"], dn["sust"])
        self.assertLess(up["risk"], dn["risk"])
        self.assertIsNone(M.scores(M.indicators(walk(50)), 49))

    def test_risk_check(self):
        """Coin rung lắc mạnh phải nằm ở nhóm cao và rơi mạnh nhiều hơn; ngày sau không được đổi điểm của ngày trước."""
        def coin(i):
            r = random.Random(i); p = 100; out = []
            for d in range(200):
                q = p * math.exp(r.gauss(0, .005 + i * .0012)); out.append((d * M.DAY, p, max(p, q), min(p, q), q, 1e7, 5e6)); p = q
            return M.indicators(out), {d * M.DAY: d for d in range(200)}
        panel = {i: coin(i) for i in range(60)}
        r = M.risk_check(panel, [d * M.DAY for d in range(200)])
        self.assertGreater(r["g"][4], r["g"][0])
        self.assertGreaterEqual(r["n"], 10)
        self.assertGreater(r["up"], r["n"] * .7)
        self.assertIsNone(M.risk_check(dict(list(panel.items())[:20]), [d * M.DAY for d in range(200)]))
        k = walk(260)
        self.assertEqual(M.risk_raw(M.indicators(k), 179), M.risk_raw(M.indicators(k[:180]), 179))
        self.assertEqual(M.risk_cuts(range(100)), [20, 40, 60, 80])
        self.assertEqual(M.risk_cuts(range(10)), [])

    def test_zones_conserve_volume(self):
        k = walk(100)
        z = M.zones(k, 100)
        self.assertAlmostEqual(sum(b + s for _, _, b, s, _ in z) / sum(x[5] for x in k), 1, 6)
        self.assertAlmostEqual(sum(b for _, _, b, *_ in z) / sum(x[6] for x in k), 1, 6)

    def test_market_heat(self):
        self.assertEqual(M.market_heat(*M.heat_parts(100, 100, 1.5, 1)), 100)
        self.assertEqual(M.market_heat(*M.heat_parts(0, 0, .5, 1)), 0)
        self.assertEqual(M.market_heat(*M.heat_parts(50, 50, 1, 1)), 50)

    def test_rank_ic(self):
        self.assertAlmostEqual(M.rank_ic([1, 2, 3, 4], [10, 20, 30, 40]), 1)
        self.assertAlmostEqual(M.rank_ic([1, 2, 3, 4], [4, 3, 2, 1]), -1)
        self.assertIsNone(M.rank_ic([1, 1, 1], [1, 2, 3]))

    def test_backtest_no_signal_in_noise(self):
        days = [i * M.DAY for i in range(400)]
        p = {s: (M.indicators(walk(400, s)), {d: i for i, d in enumerate(days)}) for s in range(80)}
        b = M.backtest(p, days, 7)
        self.assertGreater(b["periods"], 40)
        for k, r in b["scores"].items():
            self.assertLess(abs(r["t"]), 3.5, k)

    def test_perp_summary(self):
        r = lambda oi, f, **k: dict(contract_type="perpetual", coin_id="bitcoin", base="BTC", open_interest_usd=oi,
                                    converted_volume={"usd": "5"}, funding_rate=f, **k)
        got = C.perp_summary({"Binance": [r(3e6, .01), r(7e6, 1, rwa_id="gold")], "OKX": [r(1e6, -.01)]})
        self.assertEqual(got, [{"id": "bitcoin", "s": "BTC", "oi": 4000000, "v": 10, "f": .005}])

    def test_dex_volumes(self):
        day = 1_798_243_200_000
        P = [{"name": n, "category": k, "parentProtocol": p} for n, k, p in
             [("Uniswap V3", "Dexs", "parent#uniswap"), ("Uniswap V4", "Dexs", "parent#uniswap"),
              ("Kalshi", "Prediction Market", None), ("A", "Dexs", None), ("B", "Dexs", None)]]
        rows = [[day // 1000, {"Uniswap V3": 5, "Uniswap V4": 7, "Kalshi": 99, "A": 3, "B": 1}]]
        got = C.dex_volumes(rows, P, day, top=1)
        self.assertEqual([(x["name"], x["v"][-1]) for x in got], [("Uniswap", 12), ("Khác", 4)])

    def test_vwap_and_cap_change(self):
        ind = {"c": [1.0, 2.0], "v": [10.0, 20.0]}          # 10 token giá 1, 10 token giá 2
        self.assertAlmostEqual(M.vwap(ind, 0, 1), 1.5)
        self.assertEqual(M.cap_change([(200, [1.0, 2.0]), (100, [1.0, 1.0]), (999, [5.0])], 1), 50.0)

    def test_merge_etf(self):
        # Mẫu lấy từ tài liệu của SoSoValue
        rows = [{"date": "2024-04-12", "total_net_inflow": -55066297.0, "total_value_traded": 4706120449.0,
                 "total_net_assets": 56216535367.0, "cum_net_inflow": 13534833596.095}]
        old = [["2024-04-11", 1, 2, 3, 4], ["2024-04-12", 0, 0, 0, 0]]
        self.assertEqual(C.merge_etf(old, rows), [["2024-04-11", 1, 2, 3, 4],
                         ["2024-04-12", -55066297, 56216535367, 13534833596, 4706120449]])

    def test_match_rejects_same_ticker_other_coin(self):
        cs = [dict(id="a", symbol="abc", current_price=1.0), dict(id="b", symbol="xyz", current_price=5.0),
              dict(id="c", symbol="sats", current_price=.0002)]
        ok, bad = C.match(cs, {"ABCUSDT": 1.01, "XYZUSDT": 9.0, "1000SATSUSDT": .2})
        self.assertEqual([(c["id"], m) for c, _, m in ok], [("a", 1), ("c", 1000)])
        self.assertEqual(bad, ["b~XYZUSDT"])


if __name__ == "__main__":
    unittest.main()
