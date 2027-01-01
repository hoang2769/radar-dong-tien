import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import view as V


def tok(**k):
    return {"id": "x", "s": "XXX", "name": "Xname", "p": 50, "mc": 1e9, "vol": 1e7, "circ": 90, **k}


class ViewTest(unittest.TestCase):
    PS = {"dd": -50, "rng": 20, "lo": 45, "hi": 60, "r7": 1, "r30": -5, "ma": False, "sg": 1.0, "new_lo": False}

    def flow(self, i7, o7):
        return {"flow": {"cov7": 168, "t": {"x": {"res": 1e8, "i7": i7, "o7": o7}}}}

    def test_phase(self):
        w = ({}, {}, {})
        self.assertEqual(V.accum(tok(), self.PS, self.flow(1e6, 5e6), w, None)[0], "gom")
        self.assertEqual(V.accum(tok(), self.PS, self.flow(5e6, 1e6), w, None)[0], "xa")
        self.assertEqual(V.accum(tok(), self.PS, self.flow(1e6, 1.1e6), w, None)[0], "im")
        self.assertEqual(V.accum(tok(), self.PS, {}, w, None)[0], "mu")
        self.assertEqual(V.accum(tok(), self.PS, self.flow(1e6, 5e6), w, (3, 5.0))[0], "tron")
        self.assertEqual(V.accum(tok(), {**self.PS, "dd": -10}, self.flow(1e6, 5e6), w, None)[0], "cao")
        self.assertEqual(V.accum(tok(p=61), {**self.PS, "r7": 12}, self.flow(1e6, 5e6), w, None)[0], "keo")

    def test_small_or_cancelled_signs_are_not_enough(self):
        w = ({}, {}, {})
        ph = lambda oc, w=w, ps=self.PS, u=None: V.accum(tok(), ps, oc, w, u)[0]
        self.assertEqual(ph(self.flow(1e6, 2.5e6)), "nhe")                            # 1,5% lượng trên sàn, 0,15% vốn hóa
        self.assertEqual(ph(self.flow(3.2e6, 3.2e6), ({"x": -45e5}, {}, {})), "im")     # cá voi nạp nhưng tổng cân bằng
        self.assertEqual(ph(self.flow(3e6, 3e6), ({}, {}, {"x": 9e6})), "nhe")          # chỉ có quỹ tăng nắm giữ
        self.assertEqual(ph(self.flow(1e6, 2.5e6), ({"x": 1e6}, {}, {})), "gom")        # hai dấu hiệu nhỏ cùng phía
        self.assertEqual(ph(self.flow(1e6, 5e6), ps={**self.PS, "new_lo": True}), "roi")
        self.assertEqual(ph({}, u=(3, 1.5)), "nhe")
        self.assertEqual(ph({}, u=(3, 5.0)), "xa")

    def test_burst(self):
        c, v = [10.0] * 80, [1e6] * 80
        self.assertEqual(V.burst(c, v, 10), {})
        self.assertEqual(V.burst(c[:-1] + [12.0], v[:-1] + [4e6], 12.5), {"bp": [0, 4.0]})
        self.assertEqual(V.burst(c[:-1] + [12.0], v[:-1] + [2e6], 12.5), {})             # khối lượng chưa đủ
        self.assertEqual(V.burst(c[:-1] + [12.0], v[:-1] + [4e6], 9.9), {})              # đã rơi lại dưới đỉnh cũ
        self.assertEqual(V.burst(c[:-1] + [12.0], v[:-1] + [4e6], 25), {"du": 2.5})      # vọt trong ngày thì đừng đuổi
        self.assertEqual(V.burst(c[:-10] + [21.0] * 10, v, 21), {"du": 2.1})
        self.assertEqual(V.burst(c[:-30] + [21.0] * 30, v, 21), {})
        self.assertEqual(V.burst([10.0] * 30, [1.0] * 30, 50), {})

    def test_coders(self):
        import pathlib, tempfile, time, urllib.error
        iso = lambda d: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - d * 86400))
        def get(u):
            if "/ma/" in u:
                raise urllib.error.HTTPError(u, 404, "", {}, None)
            return [{"pushed_at": iso(3)}, {"pushed_at": iso(40)}, {"pushed_at": iso(1), "fork": True}] if "/song/" in u else [{"pushed_at": iso(200)}]
        p = {"a": {"g": "https://github.com/song/x"}, "b": {"g": "https://github.com/chet"}, "c": {"g": ""}, "d": {"g": "https://github.com/ma"}}
        with tempfile.TemporaryDirectory() as d:
            r = V.coders(p, pathlib.Path(d), get)
        self.assertEqual({k: x["n"] for k, x in r.items()}, {"a": 1, "b": 0})
        t = {"id": "z", "mc": 1e8, "circ": 90}
        k = lambda dv: {x[1]: x[0] for x in V.quality(t, {}, {}, None, 1e6, dv)[1]}.get("Đội ngũ lập trình")
        self.assertEqual([k(r["a"]), k(r["b"]), k({"n": 5, "l": time.time()}), k(None)], [0, None, 1, None])

    def test_trust(self):
        e = [[1, "a", 2], [1, "b", 1], [0, "c"]]
        good = {"gom": {"30": [25, 4.0, 60]}, "xa": {"30": [25, 4.0, 60]}}
        self.assertEqual(V.trust("gom", e, 7, {}, [[1]] * 7), [2, 3])
        self.assertEqual(V.trust("gom", e, 7, good, [[1]] * 5), [3, 2])
        self.assertEqual(V.trust("xa", [[-1, "a", 2], [-1, "b", 1]], 7, good, [[None]] * 9), [2, None])   # xả mà giá vẫn hơn thị trường thì chưa được chứng minh
        self.assertEqual(V.trust("gom", e, 2, good, [[1]] * 4), [1, 1])
        self.assertEqual(V.trust("im", [], 7, {}, [])[0], None)

    def test_dilution(self):
        f = {"x": {"r": 5e6, "r0": 4e6, "hr": 4e6}}
        self.assertEqual(V.quality(tok(circ=60), f, {"c": [0, 0, 0, 60]}, None, 5e7)[0], 50)
        q, c = V.quality(tok(circ=100), f, {"c": [0, 0, 0, 53]}, None, 5e7)
        self.assertGreater(q, 60)
        self.assertIn("gần hết", next(x[2] for x in c if x[1] == "Lạm phát"))

    def test_context_is_not_accumulation(self):
        oc = {"chains": [{"id": "x", "name": "X", "st": [4e8] * 8 + [6e8]}]}
        ph, ev = V.accum(tok(), self.PS, oc, ({}, {}, {}), None)
        self.assertEqual((ph, ev[0][0]), ("im", 0))

    def test_alerts(self):
        import alerts
        r = {"tokens": [tok(d1=0, st="Giảm")]}
        oc = {"view": {"tk": {"x": {"ph": "gom", "bc": ["gom", 4, 0, 6, [["san", 1, "rút sàn"], ["gia", 0, "bối cảnh"]]]}}, "ls": {"bc": ["x"]}, "vote": {"x": [[1, "Vote", "https://s/1", "active"]]}}}
        ev = dict(alerts.events(r, oc, {"XXX"}, {}, 0))
        self.assertIn("rút sàn", ev["gxgom"]); self.assertNotIn("bối cảnh", ev["gxgom"])
        self.assertEqual(len(ev), 2)
        self.assertIn("Bằng chứng nghiêng về gom: XXX", alerts.brief(r, oc, set()))

    def test_evidence(self):
        s = {"c": [10 + (k % 2) for k in range(60)], "v": [3 if k % 2 else 1 for k in range(60)]}
        t = tok(n={"30": 5}, v={"30": 100}, sc={"accum": 70}, circ=100, p=1, mc=1e9)
        oc = {"flow": {"t": {t["id"]: {"i": 0, "o": 0, "i7": 0, "o7": 4e6, "res": 1e8, "cov": 168, "w1": [10, "0x"]}}}}
        rk = lambda x: {"g": [{"n": [x] * 30}]}
        e = lambda x, oc=oc, ps=dict(self.PS, ma=True, new_lo=False), **k: V.evidence(dict(t, **k), s, ps, oc, ({}, {}, {}), None, rk(x), 1e9)
        g = e(1e5)                                          # 0,3% nguồn cung
        self.assertEqual(e(1e5, n={30: 5}, v={30: 100}), g)  # khóa là số (lúc dựng web) hay là chữ đều ra như nhau
        self.assertIn("nhiều hơn 5,0%", g[4][3][2])
        self.assertIn("ví sàn", V.evidence(t, s, self.PS, oc, ({}, {}, {}), None, mixed=True)[4][0][2])
        self.assertEqual((g[0], [d for _, d, _ in g[4]]), ("gom", [1, 1, 0, 1, 1, 1, 0]))
        self.assertEqual(e(-1e5)[0], "chua")                # ví lớn ngược chiều với nạp rút thì phe ví không nghiêng
        n = e(0, {})
        self.assertEqual((n[0], n[1]), ("chua", 3))         # chỉ có lệnh và giá thì chưa được kết luận
        self.assertEqual(V.evidence(t, s, self.PS, {}, ({}, {}, {}), None)[0], "thieu")
        one = {"g": [{"n": [0] * 29 + [5e6]}]}              # cả tháng chỉ một ngày chuyển lớn
        self.assertEqual(V.evidence(t, s, self.PS, oc, ({}, {}, {}), None, one, 1e9)[4][0][1], 0)

    def test_wallets(self):
        f = {"wal": {"a": {"z": 2}, "b": {"k": "fund"}, "c": {"z": 1, "ho": "Binance"}},
             "whales": [[1, "x", 0, 100, "Binance", "a", "t"], [1, "x", 1, 30, "Binance", "d", "t", "a", ""],
                        [1, "x", 1, 50, "OKX", "b", "t", "", ""], [1, "x", 0, 999, "OKX", "c", "t", "", ""], [1, "x", 1, 999, "OKX", "a", "t", "", "Binance"]]}
        big, fund, _ = V.wallets(f)
        self.assertEqual((big, fund), ({"x": 70}, {"x": -50}))

    def test_bad_supply_is_not_scored(self):
        rec = {"r": 2e6, "r0": 2e6}
        for y in (-10145415758.45, 7377.8):
            q = next(x for x in V.quality(tok(circ=60), {tok()["id"]: rec}, {"c": [0, 0, 0, y]}, None, 5e7)[1] if x[1] == "Lạm phát")
            self.assertIsNone(q[0])
            self.assertIn("Chưa rõ", q[2])

    def test_quality(self):
        good = {"x": {"r": 5e6, "r0": 4e6, "hr": 4e6, "tvl": 0, "tvl0": 0}}
        q, _ = V.quality(tok(), good, {"c": [0, 0, 0, 1]}, None, 5e7)
        self.assertEqual(q, 100)
        bad, _ = V.quality(tok(circ=20), {}, {"c": [0, 0, 0, 60]}, (5, 4.0), 1e6)
        self.assertEqual(bad, 0)
        meme, _ = V.quality(tok(), {}, {"c": [0, 0, 0, 0]}, None, 5e7)
        self.assertEqual(meme, 50)                        # không doanh thu thì không thể là "tốt"
        self.assertIsNone(V.quality(tok(circ=None), {}, {}, None, 1e6)[0])
        self.assertEqual([V.quadrant(80, 3), V.quadrant(80, 1), V.quadrant(20, 4), V.quadrant(20, 0), V.quadrant(None, 3)], ["tot", "cho", "luot", "tranh", "thieu"])

    def test_back(self):
        """b7 phải là bảng của đúng 7 ngày trước, và lịch sử không dài quá 9 ngày."""
        st = {}
        for d in range(100, 112):
            x = {"bc": ["chua", 0, 0, 2, [["vi", 1 if d == 104 else -1, ""], ["san", None, ""], ["ca", 0, ""]]]}
            V.back(st, d, {"a": x, "b": {}})
        self.assertEqual(x["b7"], "+?0")
        self.assertEqual(sorted(map(int, st["bh"])), list(range(103, 112)))

    def test_news_names(self):
        import tempfile
        rss = ("<rss><channel><item><title>Aave passes vote &amp; more</title><link>https://a.b/1?x=1</link><pubDate>%s</pubDate></item>"
               "<item><title>Prices are near the top</title><link>https://a.b/2</link><pubDate>%s</pubDate></item>"
               "<item><title>Aave again</title><link>javascript:alert(1)</link><pubDate>%s</pubDate></item></channel></rss>")
        from email.utils import formatdate
        rss = (rss % ((formatdate(),) * 3)).encode()
        T = [tok(id="aave", s="AAVE", name="Aave"), tok(id="near", s="NEAR", name="Near")]
        with tempfile.TemporaryDirectory() as d:
            r = V.news(T, lambda u: rss, Path(d))
        self.assertEqual(list(r), ["aave"])
        self.assertEqual(r["aave"][0][1:3], ["Aave passes vote & more", "https://a.b/1"])


class Mau(unittest.TestCase):
    def coin(self, i, vi=1, mk=0, g=2, **kw):
        t = {"id": i, "mc": 5e8, "p": 6.0, "vol": 5e6, "circ": 80, "rk": {"g": g}, **kw}
        return t, {"q": 70, "m": 3, "ps": {"pk": 10.0, "new_lo": False, "ma": True}, "bc": ["x", 0, 0, 0, [["vi", vi, ""], ["mk", mk, ""]]]}

    def test_mau(self):
        C = [self.coin("a"), self.coin("thieu", vi=None, mk=None), self.coin("cao", g=4), self.coin("lon", mc=1e9), self.coin("nhe", p=8.0), self.coin("mong", vol=1e6), self.coin("it", circ=40)]
        r = V.mau([t for t, _ in C], {t["id"]: x for t, x in C})
        self.assertEqual({k: set(v) for k, v in r.items()}, {"m1": {"a", "nhe", "mong", "it"},
                                                             "m2": {"a", "cao", "lon", "it"},
                                                             "m3": {"a", "thieu", "cao", "lon", "mong"}, "m4": {"a", "thieu", "lon", "nhe", "it"}})

    def test_mau_giong_web(self):
        """Đổi mẫu ở web/loc.js thì phải đổi view.mau(), tăng số trong lichsu.LUAT, rồi mới sửa chuỗi này."""
        s = (Path(__file__).resolve().parent.parent / "web" / "loc.js").read_text("utf-8")
        self.assertIn("const LMAU=[['m1',{mc:['m'],vi:['1'],rk:['a','b'],mk:['0']}],['m2',{vol:['3'],dd:['b','c'],day:['0'],vi:['1','0']}],['m3',{q:['a'],dd:['b','c'],circ:['a','b']}],"
                      "['m4',{vol:['3'],ma:['1'],m:['3'],rk:['a','b']}]];", s)


if __name__ == "__main__":
    unittest.main()
