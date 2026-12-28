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

    def test_context_is_not_accumulation(self):
        oc = {"chains": [{"id": "x", "name": "X", "st": [4e8] * 8 + [6e8]}]}
        ph, ev = V.accum(tok(), self.PS, oc, ({}, {}, {}), None)
        self.assertEqual((ph, ev[0][0]), ("im", 0))

    def test_alerts(self):
        import alerts
        r = {"tokens": [tok(d1=0, st="Giảm")]}
        oc = {"view": {"tk": {"x": {"ph": "gom", "ev": [[1, "rút sàn"], [0, "bối cảnh"]]}}, "ls": {"gom": ["x"]}, "vote": {"x": [[1, "Vote", "https://s/1", "active"]]}}}
        ev = dict(alerts.events(r, oc, {"XXX"}, {}, 0))
        self.assertIn("rút sàn", ev["gxgom"]); self.assertNotIn("bối cảnh", ev["gxgom"])
        self.assertEqual(len(ev), 2)
        self.assertIn("Ví lớn đang gom: XXX", alerts.brief(r, oc, set()))

    def test_wallets(self):
        f = {"wal": {"a": {"z": 2}, "b": {"k": "fund"}, "c": {"z": 1, "ho": "Binance"}},
             "whales": [[1, "x", 0, 100, "Binance", "a", "t"], [1, "x", 1, 30, "Binance", "d", "t", "a", ""],
                        [1, "x", 1, 50, "OKX", "b", "t", "", ""], [1, "x", 0, 999, "OKX", "c", "t", "", ""], [1, "x", 1, 999, "OKX", "a", "t", "", "Binance"]]}
        big, fund, _ = V.wallets(f)
        self.assertEqual((big, fund), ({"x": 70}, {"x": -50}))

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

    def test_ledger(self):
        px = {"x": {d: 100 + (d == 107) * 20 for d in range(100, 140)}, "y": {d: 100 for d in range(100, 140)}}
        st = {"log": [], "from": 100}
        L = {k: [] for k in V.LISTS} | {"gom": ["x"]}
        V.ledger(st, 100, L, px)
        r = V.ledger(st, 110, L, px)                      # còn trong danh sách thì không ghi trùng
        self.assertEqual(len(st["log"]), 1)
        self.assertEqual(r["gom"]["7"], [1, 10.0, 100])   # lên 20%, trung bình thị trường lên 10%
        V.ledger(st, 131, L, px)
        self.assertEqual(len(st["log"]), 2)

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


if __name__ == "__main__":
    unittest.main()
