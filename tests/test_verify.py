import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect as C
import metrics as M
import onchain as O
import verify as V
import view

D = V.DAY


def tok(i, p=1.0, **k):
    return {"id": i, "s": i.upper(), "pair": i.upper() + "USDT", "mul": 1, "p": p, "mc": 1e9 * p, "vol": 1e7, "d7": 0, "d30": 0, "circ": 100} | k


class Verify(unittest.TestCase):
    def test_deviation_ignores_other_coin_and_thin_pair(self):
        t = tok("ai", 1.0)
        q = V.quotes(t, {"Binance": {"AI": (1.01, 1e6)}, "OKX": {"AI": (.85, 100)}, "Gate": {"AI": (9.0, 1e9)}})
        self.assertEqual(set(q), {"Binance", "OKX"})           # Gate là coin khác trùng ký hiệu
        self.assertAlmostEqual(V.deviation(1.0, q), .990, 2)   # cặp OKX gần như không giao dịch, không kéo lệch

    def test_own_venue_always_counts_and_multiplier(self):
        t = tok("cat", 1e-6, pair="1000CATUSDT", mul=1000)
        q = V.quotes(t, {"Binance": {"1000CAT": (.002, 1e6)}})
        self.assertAlmostEqual(V.deviation(t["p"], q), 50)

    def test_price_moved_during_run_is_not_held(self):
        T = [tok("a", 1.0), tok("b", 1.0)]
        tb = {"Binance": {"A": (1.1, 1e6), "B": (1.1, 1e6)}}
        dev, why, _ = V.prices(T, tb, lambda ids: {"a": 1.1, "b": 1.0}, False)
        self.assertEqual(set(why), {"b"})
        self.assertAlmostEqual(dev["a"], 0)

    def test_stale_price_without_recheck_is_unknown(self):
        def boom(ids):
            raise OSError
        self.assertEqual(V.prices([tok("a")], {"Binance": {"A": (2, 1)}}, boom, True)[:2], ({}, {}))

    def test_history_of_another_coin(self):
        self.assertGreater(V.history(tok("clo", .08, d7=90, d30=160), {"c": [.000282] * 180}, 0), 1000)
        self.assertEqual(V.history(tok("x", 1.0), {"c": [1.0] * 180}, 0), 0)

    def test_etf_and_shares(self):
        ok = {"BTC": [["d", 5e6, 0, 10e6, 0], ["d", -2e6, 0, 8e6, 0]]}
        self.assertEqual(V.etf_gaps(ok), [0])
        ok["BTC"][1][1] = 2e6
        self.assertGreater(V.etf_gaps(ok)[0], 100)
        self.assertEqual(max(V.shares({}, {"flow": {"t": {"mx": {"sh": 363.0}}}}, {})), 263)

    def test_dead_sources_do_not_break(self):
        def boom(*a):
            raise OSError("chết")
        now = int(time.time() * 1000)
        r = V.check({"built": now, "day": now - D, "tokens": [tok("a")]}, lambda n: {}, boom, now)
        by = {c["id"]: c for c in r["c"]}
        self.assertEqual(len(by), 13)
        for k in ("gia", "btc", "vol", "oi", "fund", "stable", "mvrv", "past"):
            self.assertIsNone(by[k]["ok"], k)
        self.assertEqual(r["hold"], [])
        json.dumps(r, allow_nan=False)

    def test_age(self):
        now = 1000 * D
        t = V.table([["cũ", now - 7 * 3600000, 6], ["mới", now, 6], ["thiếu", None, 6]], now)
        self.assertEqual([x["ok"] for x in t], [False, True, None])

    def test_missing_time_counts_as_not_passed(self):
        def boom(*a):
            raise OSError("chết")
        now = int(time.time() * 1000)
        data = {"built": now, "day": now - D, "tokens": [tok("a")], "fut": {}, "at": {"stable": now}}
        c = next(c for c in V.check(data, lambda n: {}, boom, now)["c"] if c["id"] == "age")
        self.assertIs(c["ok"], False)
        self.assertEqual(c["n"] - c["bad"], 3)                    # giá, nến ngày, stablecoin; phần còn lại chưa có giờ lấy
        self.assertIn("Funding", c["note"])

    def test_supply_year(self):
        w = lambda *a: list(a) + [100] * (53 - len(a))
        year = lambda y, s: V.supply_year({"c": [0, 0, 0, y], "s": s})
        self.assertEqual(year(25.0, w(*[80] * 7)), 25.0)
        self.assertIs(year(-25318169705.7, w(80, -2, 80, 80, 80, 80, 80)), False)       # nguồn trả lượng lưu hành âm
        self.assertIs(year(7377.8, w(48, 6, 7, 7, 7, 10, 59)), False)
        self.assertIs(year(420.5, w(73, 19.2, 19.2, 19.6, 75, 75, 75)), False)          # mốc một năm trước lạc khỏi các tuần quanh đó
        self.assertIs(year(-55.0, w(*[222] * 7)), False)
        self.assertEqual(year(311.0, w(*[24.3] * 7)), 311.0)                            # tăng nhiều nhưng nguồn nhất quán thì giữ
        self.assertEqual(year(217.0, w(31.6, 31.5, 60, 60, 60, 62, 62)), 217.0)          # mở khóa thật ngay sau mốc: vẫn tin
        self.assertEqual(year(84.0, w(54, 54, 54, 54, 54, 63, 271)), 84.0)
        self.assertIsNone(V.supply_year({"c": [1, 2, 3, None]}))
        self.assertIsNone(V.supply_year({}))

    def test_basics_range(self):
        t = tok("a") | {"circ": 50, "mc": 1e6, "p": 1}
        by = lambda u, r=None, **k: {n for n, ok in V.basics(t | k, u, r, 10) if not ok}
        self.assertEqual(by({"c": [1, 2, 3, None], "n": [[12, 1e5, 1]]}, {"r": 1e5, "r0": 9e4, "hr": 100}), set())
        self.assertEqual(by({"c": [-1e9, 0, 0, None], "n": [[12, 2e6, 1]]}, {"r": -5, "r0": 0}, circ=130), {"kỳ", "mở khóa", "doanh thu", "lưu hành"})
        self.assertEqual(by({}, {"r": 2e6, "r0": 6e4, "tvl": 0, "tvl0": 2e7, "hr": 1e6}), {"tăng doanh thu", "tăng tiền gửi", "trả người giữ"})

    def test_update_writes_file(self):
        now, w = int(time.time() * 1000), []
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(V, "VENUES", {"Binance": lambda get: {"A": (2.0, 1e6)}}):
                V.update({"built": now, "day": now - D, "tokens": [tok("a")]}, mock.Mock(side_effect=OSError), Path(d), Path(d), w, lambda *a: None)
            r = json.loads((Path(d) / "verify.json").read_text("utf-8"))
        self.assertEqual(r["hold"], ["a"])
        self.assertTrue(any("Giữ lại 1 coin" in x for x in w))


class Regressions(unittest.TestCase):
    def test_reused_ticker_history_is_dropped(self):
        now = 1000 * D
        c = {"current_price": .0759, "price_change_percentage_7d_in_currency": 90, "price_change_percentage_30d_in_currency": 161}
        days = lambda p: [(now - D * i, p, p * 1.02, p * .98, p, 1, 1) for i in range(400, 0, -1)]
        self.assertFalse(C.same_coin(c, days(.000282), now))
        self.assertTrue(C.same_coin(c, days(.035), now))
        self.assertTrue(C.same_coin({"current_price": 1}, days(5), now))   # thiếu số so thì không loại

    def test_mislabelled_perps_go_to_real_coin(self):
        coins = [{"id": "shiba-inu", "symbol": "shib", "current_price": 3e-6}, {"id": "pump-fun", "symbol": "pump", "current_price": .0034},
                 {"id": "zksync", "symbol": "zk", "current_price": .02}]
        x = lambda b, i, p: {"contract_type": "perpetual", "base": b, "coin_id": i, "open_interest_usd": 5e6, "funding_rate": .01,
                             "converted_volume": {"usd": "1"}, "converted_last": {"usd": p}}
        got = C.perp_summary({"Binance": [x("SHIB", "shiba-inu", 3e-6), x("1000SHIB", "1000shib", .003), x("PUMP", "pumpbtc-2", .0034),
                                          x("ZK", "polyhedra-network", .006)]}, coins=coins)
        by = {p["id"]: p for p in got}
        self.assertEqual(by["shiba-inu"]["oi"], 1e7)
        self.assertEqual(by["shiba-inu"]["s"], "SHIB")
        self.assertIn("pump-fun", by)
        self.assertIn("polyhedra-network", by)                 # cùng ký hiệu nhưng khác giá thì giữ nguyên

    def test_share_on_exchange_over_100_is_blank(self):
        self.assertIsNone(O.on_exchange(363, 100))
        self.assertEqual(O.on_exchange(91, 100), 91)
        self.assertIsNone(O.on_exchange(5, 0))

    def test_whale_list_keeps_whole_day(self):
        now = 10 ** 9
        L = [[now - 60 * i] for i in range(1500)]              # 1.440 lệnh trong 24 giờ
        self.assertEqual(len(O.recent(L, now)), 1440)
        self.assertEqual(len(O.recent([[0]] * 900, now)), 600)

    def test_failed_balance_reads_are_not_zero(self):
        self.assertIsNone(O.sum_bal([10, None, 5], 0))
        self.assertEqual(O.sum_bal([10, 0, 5], 0), 15)

    def test_no_machine_timezone(self):
        src = (Path(O.__file__)).read_text("utf-8")
        self.assertNotIn("time.mktime", src)

    def test_held_coin_leaves_every_list(self):
        f = Path(view.__file__).parent / "web" / "data"
        if not (f / "radar.json").exists():
            self.skipTest("chưa có dữ liệu")
        read = lambda n: json.loads((f / n).read_text("utf-8"))
        r, S, oc, sup = read("radar.json"), read("series.json"), read("onchain.json"), read("unlock.json")
        a = view.build(r, S, oc, sup)["ls"]
        i = next((x for L in a.values() for x in L), None)
        if i is None:
            self.skipTest("không có danh sách nào")
        b = view.build(r, S, oc, sup, hold={i})["ls"]
        self.assertFalse(any(i in L for L in b.values()))


if __name__ == "__main__":
    unittest.main()
