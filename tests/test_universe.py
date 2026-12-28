"""Chọn coin vào danh sách, và nguồn giá OKX cho coin không có trên Binance."""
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

    def test_okx_days(self):
        n = 450
        rows = [[str((n - k) * C.M.DAY), "1", "2", "0.5", "1.5", "9", "9", "100", "0" if k == 0 else "1"] for k in range(n)]

        def get(url):
            i = 0 if "after=" not in url else next(k for k, r in enumerate(rows) if r[0] == url.split("after=")[1]) + 1
            return {"data": rows[i:i + 300]}
        with mock.patch.object(C, "get", get):
            d = C.okx_days("X")
        self.assertEqual(len(d), n - 1)                          # bỏ nến chưa đóng
        self.assertEqual([k[0] for k in d], sorted(k[0] for k in d))
        self.assertEqual(d[0][4:], (1.5, 100.0, 50.0))
        self.assertEqual(C.M.indicators(d)["n"], [0] * (n - 1))  # không bịa ra mua hay bán ròng

    def test_okx_match_rejects_namesake(self):
        with mock.patch.object(C, "get", lambda u: {"data": [{"instId": "CRO-USDT", "last": "0.03"}, {"instId": "AI-USDT", "last": "9"}, {"instId": "CRO-USD", "last": "1"}]}):
            p = C.okx_prices()
        out, bad = C.match([coin("cro", p=.0301), coin("ai", p=.05)], p)
        self.assertEqual([c["id"] for c, _, _ in out], ["cro"])
        self.assertEqual(len(bad), 1)


if __name__ == "__main__":
    unittest.main()
