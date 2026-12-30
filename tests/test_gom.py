import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gom as G
import holders as HD

A = lambda n: "0x" + format(n, "040x")
ME, EX, POOL, SAFE, MAN = (A(i) for i in range(11, 16))
D = G.DAY


class GomTest(unittest.TestCase):
    def ops(self):                                         # mới trước, cũ sau; ví có 100, trọn lịch sử
        return [(10 * D + 5, EX, ME, 30), (8 * D + 9, ME, MAN, 50), (8 * D + 1, POOL, ME, 70), (3 * D, SAFE, ME, 50)]

    def test_rebuild(self):
        days, rest, cut = G.rebuild(100, ME, self.ops(), True)
        self.assertEqual((rest, cut), (0, None))           # trừ ngược hết thì phải về đúng 0
        self.assertEqual({d: v[0] for d, v in days.items()}, {10: 100, 8: 70, 3: 50})
        self.assertEqual(days[8][1], {POOL: 70})
        self.assertIsNone(G.rebuild(20, ME, self.ops(), True))   # thiếu lệnh: có lúc âm
        self.assertEqual(G.rebuild(7, ME, [(D, ME, ME, 5)], True)[1], 7)   # tự chuyển cho mình không đổi gì
        # cùng một giây thứ tự lệnh có thể lẫn, không vội kết luận là âm
        self.assertEqual(G.rebuild(1, ME, [(D, EX, ME, 5), (D, ME, EX, 4)], True)[1], 0)

    def test_partial(self):
        days, rest, cut = G.rebuild(100, ME, self.ops()[:3], False)   # chưa đọc hết: lệnh ở giây cuối để trang sau đọc lại
        self.assertEqual((rest, cut, days[8]), (120, 8 * D + 1, [70, {}]))
        w = {"d": {}, "c": 8}
        g = G.groups({EX: "Sàn"}, {}, {POOL: 2}, {MAN})
        G.merge(w, days, g)
        more, rest, _ = G.rebuild(rest, ME, self.ops()[2:], True)
        G.merge(w, more, g, older=True)
        self.assertEqual(rest, 0)
        full = {"d": {}}
        G.merge(full, G.rebuild(100, ME, self.ops(), True)[0], g)
        self.assertEqual(w["d"], full["d"])                # đọc hai lần phải giống đọc một lần

    def test_at(self):
        days = {10: [100], 8: [70], 3: [50]}
        self.assertEqual([G.at(days, d, 0) for d in (2, 3, 7, 9, 10, 12)], [0, 50, 50, 70, 100, 100])
        self.assertIsNone(G.at(days, 7, 8))                # trước ngày biết chắc thì không đoán

    def test_window(self):
        w = {"b": 100, "t": 12 * D, "c": 0, "d": {10: [100, 30, 0, 0, 0], 8: [70, 0, 70, 0, 0], 3: [50, 0, 0, 50, 0]}}
        self.assertEqual(G.window(w, 100, 12, 3), (30, 30, 30, 0, 0, 0))
        self.assertEqual(G.window(w, 100, 12, 7), (50, 50, 30, 70, 0, 0))
        self.assertEqual(G.window(w, 100, 12, 30)[:2], (100, 50))   # 50 đến từ hợp đồng khác nên không tính là gom
        self.assertEqual(G.window(w, 140, 12, 7)[:2], (90, 50))     # 40 vừa đổi, chưa biết từ đâu
        self.assertIsNone(G.window({**w, "c": 8}, 100, 12, 7))
        self.assertEqual((G.gained(0, 5), G.gained(-2, 5), G.gained(6, 5), G.gained(3, 5)), (0, -2, 1, 0))

    def test_daily(self):
        """Biểu đồ theo ngày: cộng mọi ngày lại phải đúng bằng số dư cuối trừ số dư đầu; ngày thiếu số thì bỏ trống."""
        w = {"b": 100, "t": 12 * D, "c": 0, "d": {10: [100, 30, 0, 0, 0], 8: [70, 0, 70, 0, 0], 3: [50, 0, 0, 50, 0]}}
        x = G.daily([ME], {ME: w}, {ME: 100}, 12, 12)
        self.assertEqual((sum(v[0] for v in x.values()), len(x), x[10], x[3][:2], x[9][0]), (100, 12, [30, 0, ME, 30], [50, 50], 0))
        self.assertEqual(sorted(G.daily([ME], {ME: {**w, "c": 8}}, {ME: 100}, 12, 12)), [9, 10, 11, 12])
        # Ví nắm hơn 40% nhóm mà chưa có lịch sử thì không vẽ ngày nào
        self.assertEqual(G.daily([ME, MAN], {ME: w}, {ME: 100, MAN: 80}, 12, 12), {})
        self.assertEqual(len(G.daily([ME, MAN], {ME: w}, {ME: 100, MAN: 60}, 12, 12)), 12)
        # Vừa đổi mà chưa đọc lệnh mới: không biết đổi vào ngày nào
        self.assertEqual(sorted(G.daily([ME], {ME: {**w, "t": 10 * D + 5}}, {ME: 140}, 12, 5)), [8, 9])
        K = {ME: ("lon", ""), MAN: ("quy", "")}
        self.assertEqual(G.chart([ME, MAN], {ME: w}, {ME: 100, MAN: 6}, K, 1000, 0, 12), {})   # một ví thì chưa đủ để vẽ
        with mock.patch.object(G, "FEW", 1):
            c = G.chart([ME, MAN], {ME: w, MAN: {"b": 6, "t": 12 * D, "c": 0, "d": {11: [6, 6, 0, 0, 0]}}}, {ME: 100, MAN: 6}, K, 1000, 0, 12)
        self.assertEqual(([g["k"] for g in c["g"]], len(c["g"][0]["n"]), sum(c["g"][0]["n"]), sum(c["g"][2]["n"])), (["all", [1, 1], "quy"], G.HIST, 100, 6))
        self.assertEqual((c["a"], c["t"][-3]), ([ME], [0, 30]))

    def test_day_flows(self):
        X = {"hours": {str(10 * D): {"x": [5, 9]}, str(10 * D + 7200): {"x": [1, 0]}, str(11 * D): {"x": [1, 0]}}, "seg": [[9 * D + 50, 11 * D + 99]],
             "days": {time.strftime("%Y-%m-%d", time.gmtime(d * D)): {"x": 1, "y": 1} for d in (9, 10, 11)}}
        self.assertEqual(G.day_flows(X, 12), {"x": {9: 0, 10: 3}, "y": {9: 0, 10: 0}})   # ngày 11 mới đọc được vài phút nên bỏ

    def test_started_paid(self):
        d = {3: [50, 0, 0, 0, 0], 8: [20, 0, 0, 0, 0], 10: [60, 40, 0, 0, 0], 12: [90, 20, 10, 5, 0]}
        self.assertEqual((G.started(d, 3, 90), G.started({3: [5]}, 0, 5), G.started(d, 3, 90, up=False)), (10, 3, None))
        self.assertAlmostEqual(G.paid(d, 8, {10: 1, 12: 2}.get), 100 / 70)
        self.assertIsNone(G.paid(d, 12, lambda d: 1))

    def test_trim(self):
        w = {"c": 0, "d": {10: [1], 15: [2], 300: [3]}}
        G.trim(w, 300)
        self.assertEqual((w["d"], w["c"]), ({15: [2], 300: [3]}, 15))

    def test_split(self):
        g, fl = G.split({"lon": 30, "san": 20, "hd": 25}, 22, 90)
        self.assertEqual((g["san"], g["con"], fl, sum(g.values())), (22, 23, 45, 100))
        self.assertEqual(G.split({"lon": 30, "san": 20}, None, 40)[1], 40)      # không vượt lượng lưu hành
        self.assertLessEqual(sum(G.split({"lon": 60, "san": 40.2}, 41)[0].values()), 100 + 1e-9)
        self.assertEqual(G.split({"lon": 80, "san": 40}, 41), (None, None))     # tự mâu thuẫn thì bỏ

    def test_exchange_and_verdict(self):
        E = {90: 10, 95: 9, 100: 8.5}
        self.assertEqual(G.on_exchange(E, 100, 7), (-1.5, 10))
        self.assertEqual(G.on_exchange(E, 100, 5), (-.5, 5))
        self.assertEqual(G.on_exchange(E, 100, 30, first=95), (-.5, 5))
        self.assertEqual(G.on_exchange({90: 10, 95: 2, 100: 2.1}, 100, 30)[1], 5)   # sàn đổi ví: bỏ phần trước
        self.assertEqual(G.on_exchange({100: 1}, 100, 7), (None, 0))
        # Không gọi là gom khi lượng trên sàn cùng tăng
        self.assertEqual([G.verdict(*x) for x in ((.3, -.1), (.3, None), (.3, .2), (-.3, .2), (-.3, -.2), (.01, 0), (None, 1))],
                         ["gom", "gom", "trai", "xa", "trai", "yen", None])

    def test_fish(self):
        r = lambda into, usd, src="", frm="", tx="0x1": [1, "x", into, usd, "Sàn", ME, tx, src, frm]
        self.assertEqual([G.fish(r(0, 2e6), b, 0) for b in (None, 999_999, 1e6, 49e6, 5e7)], [0, 0, 1, 1, 2])
        self.assertEqual(G.fish(r(1, 2e6, MAN), 0, 0), 1)   # vừa nạp 2 triệu thì chắc chắn từng có 2 triệu
        self.assertEqual([G.fish(r(1, 2e6), 5e7, 0), G.fish(r(0, 2e6, tx=""), 5e7, 0), G.fish(r(1, 2e6, MAN, "OKX"), 5e7, 0), G.fish(r(0, 2e6), 5e7, 1)], [0] * 4)
        now = 10 * D
        L = [[now - 9, 0, 5, "S", ME, "t", 1, 0], [now - 8, 0, 6, "S", ME, "u", 1, 0], [now - 7, 1, 7, "S", MAN, "v", 2, 0], [now - 2 * D, 0, 9, "S", EX, "w", 2, 0]]
        self.assertEqual(G.day_sum(L, now), {"r": [1, 0, 11, 0], "n": [0, 1, 7, 0]})
        # Cá voi của riêng coin: đủ phần nguồn cung và đủ tiền, vẫn phải qua các điều kiện của một con cá thật
        self.assertEqual([G.own_fish(r(0, 6e4), t, s, u) for t, s, u in ((0, .001, 1e5), (0, .0009, 1e7), (0, .5, 9e4), (1, .5, 1e6))], [.5, 0, 0, 0])
        self.assertEqual(G.own_fish(r(0, 6e4, tx=""), 0, .5, 1e6), 0)
        self.assertEqual(G.day_sum([[now - 9, 0, 5, "S", ME, "t", .5, 0], [now - 8, 0, 6, "S", MAN, "u", 1, 0]], now), {"r": [1, 0, 11, 1]})

    def test_sync(self):
        """Lần sau đọc bù phải khớp đúng số dư cũ, không khớp thì báo hỏng."""
        O = self.ops()
        def load(c, a, t, upto, page):
            L = [x for x in O if x[0] <= upto][:2]
            return L, len(L) < 2
        w, no = {}, lambda s: None
        G.sync(w, "ethereum", ME, "t", 100, 11 * D, 11, load, no)
        self.assertEqual((w["c"], w["e"]), (8, [8 * D + 9, 70]))
        while w["e"]:
            days = G.sync(w, "ethereum", ME, "t", 100, 11 * D, 11, load, no)
        self.assertEqual(w["c"], 0)
        O.insert(0, (12 * D, EX, ME, 5))
        self.assertEqual(G.sync(w, "ethereum", ME, "t", 105, 13 * D, 13, load, no), {12: [105, {EX: 5}]})
        self.assertIsNone(G.sync(w, "ethereum", ME, "t", 111, 14 * D, 14, load, no))
        self.assertIsNone(G.sync({}, "ethereum", ME, "t", 106, 13 * D, 13, lambda *a: (O, True), no))   # trọn lịch sử mà dư khác 0

    def test_history_checks_time(self):
        bad = {"operations": [{"timestamp": 50, "from": EX, "to": ME, "value": "1", "type": "transfer"}]}
        with mock.patch.object(HD, "fetch", return_value=bad):
            self.assertRaises(ValueError, G.history, "ethereum", ME, "t", 40, 0)
            self.assertEqual(G.history("ethereum", ME, "t", 50, 1), ([(50, EX, ME, 1)], True))

    def test_update(self):
        """Chạy trọn với chain giả: số trên chain thắng số của nguồn, các phần cộng lại không quá 100."""
        now, day = time.time(), int(time.time() // D)
        EXA = next(a.lower() for L in json.loads((HD.ROOT / "exchange_wallets.json").read_text("utf-8")).values() for a in L)
        held = {ME: 300, MAN: 200, EXA: 100, SAFE: 150}
        plat, tok = {"x": {"ethereum": A(99)}}, [{"id": "x", "p": 2, "mc": 2000, "s": "X"}]

        def one(self, m, p):
            return {"eth_blockNumber": "0x64", "eth_getBlockByNumber": {"number": "0x32", "timestamp": hex(int(now))}}[m]

        def many(self, calls, block=None):
            f = lambda q: 1000 if q == "18160ddd" else 0 if q == "313ce567" else held.get("0x" + q[-40:], 0)
            return [f(q) for _, q in calls]

        def load(c, a, t, upto, page, skip=()):
            return ([(int(now) - 2 * D, EXA, ME, 100), (int(now) - 200 * D, SAFE, ME, 200)] if a == ME else [(int(now) - 200 * D, SAFE, MAN, 200)]), True
        with tempfile.TemporaryDirectory() as d, mock.patch.object(G.Chain, "one", one), mock.patch.object(G.Chain, "many", many), \
                mock.patch.object(G.Chain, "code", lambda s, L: dict.fromkeys(L, 1)), mock.patch.object(G.HD, "STEP", 0), mock.patch.object(G, "FEW", 2):
            d = Path(d)
            (d / "holders.json").write_text(json.dumps({"t": {"x": {"c": "ethereum", "t": now, "top": [[ME, 30], [MAN, 25], [SAFE, 15], [EXA, 10]]}},
                                                        "code": {"ethereum": {ME: 0, MAN: 0, SAFE: 1}}, "sup": {"ethereum": {"x": ["1000", 0, now]}}}))
            iso = lambda k: time.strftime("%Y-%m-%d", time.gmtime((day - k) * D))
            row = [int(now) - 60, "x", 0, 90, "Sàn", MAN, "0xabc", "", ""]
            (d / "exflow.json").write_text(json.dumps({"days": {iso(1): {"x": 110}, iso(0): {"x": 100}}, "whales": [row]}))
            with mock.patch.object(G, "sync", lambda *a: _sync(*a, load=load, sleep=lambda s: None)):
                G.update(tok, plat, None, {"ethereum": "u"}, None, None, "0x" + "0" * 40, d, d, {"wal": {MAN: {"b": 2e6}}, "whales": [row]}, {}, lambda *a: None)
            x = json.loads((d / "gom.json").read_text())
            y = json.loads((d / "gom" / "x.json").read_text())
            with mock.patch.object(G, "FEW", 3):               # chỉ có 2 ví thì không kết luận gì
                G.update(tok, plat, None, {"ethereum": "u"}, None, None, "0x" + "0" * 40, d, d, {}, {}, lambda *a: None)
            self.assertEqual(json.loads((d / "gom.json").read_text())["t"]["x"]["w"], {})
        c = x["t"]["x"]
        self.assertEqual((x["chk"]["n"], x["chk"]["bad"]), (4, 1))      # nguồn ghi 25, trên chain là 20
        self.assertEqual((c["g"]["lon"], c["g"]["san"], c["g"]["hd"], c["g"]["con"]), (50, 10, 15, 25))
        w = c["w"]["7"]
        self.assertEqual((w["n"], w["hs"]), (2, 50))
        self.assertEqual((w["st"], w["g"], w["usd"], w["ex"], w["en"], w["fl"]), ("gom", 10, 200, -1, 1, 22.22))
        self.assertEqual((c["f"], c["fx"][0][5], c["s0"]), ({"r": [1, 0, 90, 0]}, "0xabc", day - 2))
        self.assertEqual((sum(y["g"][0]["n"]), y["g"][0]["n"][day - 2 - y["d0"]], x["h"]["x"][0]), (100, 100, 181))
        self.assertEqual(len(c["fx"]), 1)                               # cùng một lệnh ở hai nguồn chỉ tính một lần


_sync = G.sync

if __name__ == "__main__":
    unittest.main()
