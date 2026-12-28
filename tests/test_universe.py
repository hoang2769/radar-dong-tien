"""Chọn coin vào danh sách, và nguồn giá cho coin không có trên Binance."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import collect as C


def coin(i, mc=5e7, vol=1e6, p=1.0):
    return {"id": i, "symbol": i, "name": i, "market_cap": mc, "total_volume": vol, "current_price": p}


class Universe(unittest.TestCase):
    def test_floor(self):
        self.assertTrue(C.big_enough(coin("a")))
        self.assertFalse(C.big_enough(coin("a", mc=9e6)))
        self.assertFalse(C.big_enough(coin("a", vol=1e5)))
        self.assertFalse(C.big_enough({"market_cap": None, "total_volume": None}))

    def test_pages_and_fallback(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(C, "CACHE", Path(d)):
            with mock.patch.object(C, "markets", lambda page: [coin(f"c{page}"), coin("trung")]):
                w = []
                self.assertEqual([c["id"] for c in C.universe(w)], ["c1", "trung", "c2", "c3", "c4", "c5"])

            def broken(page):
                if page >= 4:
                    raise OSError("hỏng")
                return [coin(f"m{page}")]
            with mock.patch.object(C, "markets", broken):       # trang sau hỏng: lấy bản vừa lưu
                self.assertEqual([c["id"] for c in C.universe(w)][:4], ["m1", "m2", "m3", "c4"])
                self.assertEqual(w, [])
                (Path(d) / "markets4.json").unlink()
                self.assertNotIn("c4", [c["id"] for c in C.universe(w)])
                self.assertEqual(len(w), 1)

    def test_days_from_other_exchanges(self):
        n, now = 450, int(C.time.time()) // 86400                # nến cuối là hôm nay, chưa đóng
        T = [(now - n + 1 + k) * 86400 for k in range(n)]        # cũ trước mới sau

        def get(url):
            if "okx" in url:
                L = [[str(t * 1000), "1", "2", "0.5", "1.5", "9", "9", "100", "1"] for t in T[::-1]]
                i = 0 if "after=" not in url else next(k for k, r in enumerate(L) if r[0] == url.split("after=")[1]) + 1
                return {"data": L[i:i + 300]}
            if "gate" in url:
                return [[str(t), "100", "1.5", "2", "0.5", "1", "9", "true"] for t in T]
            if "bitget" in url:
                return {"data": [[str(t * 1000), "1", "2", "0.5", "1.5", "9", "100", "100"] for t in T]}
            return {"data": [[str(t), "1", "1.5", "2", "0.5", "9", "100"] for t in T[::-1]]}
        with mock.patch.object(C, "get", get):
            for name, *_ in C.MORE:
                d = C.other_days(name, "X")
                self.assertEqual(len(d), n - 1, name)            # bỏ nến chưa đóng
                self.assertEqual([k[0] for k in d], [t * 1000 for t in T[:-1]], name)
                self.assertEqual(d[0][1:], (1, 2, .5, 1.5, 100, 50), name)
                self.assertEqual(C.M.indicators(d)["n"], [0] * (n - 1))   # không bịa ra mua hay bán ròng

    def test_bad_supply_entry_is_skipped(self):
        import supply
        day = int(C.time.time()) // 86400
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "supply.json").write_text(json.dumps({"CŨ": [[1, 2]], "a": {"f": day, "s": [[day - k, 5e7] for k in range(60, 0, -1)]}}))
            supply.update([{"id": "a", "p": 1.0, "mc": 5e7}], None, d, d, [], lambda *_: None, budget=0)
            self.assertEqual(list(json.loads((d / "unlock.json").read_text())["t"]), ["a"])

    def test_namesake_rejected(self):
        p = C.ticks([{"i": "CRO-USDT", "l": "0.03"}, {"i": "AI-USDT", "l": "9"}, {"i": "CRO-USD", "l": "1"}, {"i": "X-USDT", "l": ""}], "i", "l", "-")
        self.assertEqual(p, {"CROUSDT": .03, "AIUSDT": 9})
        out, bad = C.match([coin("cro", p=.0301), coin("ai", p=.05)], p, ("",))
        self.assertEqual([c["id"] for c, _, _ in out], ["cro"])
        self.assertEqual(len(bad), 1)


if __name__ == "__main__":
    unittest.main()
