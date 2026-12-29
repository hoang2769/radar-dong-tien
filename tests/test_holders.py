import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import holders as H
import view as V

A = lambda n: "0x" + format(n, "040x")
EX = next(a.lower() for L in json.loads((H.ROOT / "exchange_wallets.json").read_text("utf-8")).values() for a in L)


class HoldersTest(unittest.TestCase):
    def test_kind(self):
        lab, code = {"fund": {A(9): "Quỹ"}, "other": {}}, {A(5): 0, A(6): 1, A(7): 0}
        k = lambda a: H.kind(a, {EX: "Sàn"}, lab, code, {A(7)})[0]
        self.assertEqual([k(EX), k(A(9)), k(A(5)), k(A(6)), k(A(7)), k(A(8))], ["san", "quy", "lon", "hd", "nhieu", "hd"])

    def test_compare(self):
        K = {"a": "lon", "b": "lon", "s": "san"}
        days = {90: {"a": 1, "b": 1}, 95: {"a": 2, "b": 1, "s": 5}, 100: {"a": 3, "b": .5, "s": 1}}
        w = H.compare(days, 100, K)                        # ngày 90 quá 7 ngày nên không dùng; ví sàn không tính
        self.assertEqual((w["n"], w["d"], w["up"], w["dn"]), (5, .5, 1, 1))
        self.assertIsNone(H.compare({100: {}}, 100, K))

    def run_once(self, sup=1000, price=1.0, code="0x"):
        top = [{"address": A(i + 100), "rawBalance": "10"} for i in range(30)] + [{"address": EX, "rawBalance": "100"}, {"address": A(0), "rawBalance": "500"}]
        get = lambda u: {"totalSupply": str(sup), "decimals": "0", "holdersCount": 77} if "TokenInfo" in u else {"holders": top}
        post = lambda url, b: [{"id": x["id"], "result": code} for x in b]
        d = Path(self.d.name)
        with mock.patch.object(H, "fetch", get), mock.patch.object(H, "STEP", 0):
            H.update([{"id": "x", "mc": 500, "p": price}], {"x": {"ethereum": A(1)}}, post, {"ethereum": "", "binance-smart-chain": ""}, d, d, lambda s: None)
        return json.loads((d / "holders.json").read_text("utf-8"))["t"]

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.d.cleanup()

    def test_update(self):
        x = self.run_once()["x"]                           # đã đốt một nửa, nên 10 token là 2%
        self.assertEqual((x["g"]["lon"], x["g"]["san"], x["t10"], x["n"], x["w"]), (60, 20, 36 + 2, 77, None))

    def test_other_chain(self):
        self.assertEqual(self.run_once(price=.1), {})      # trên chain này chỉ có một phần nhỏ vốn hóa

    def test_gem(self):
        t = {"mc": 1e8, "circ": 90, "vol": 5e6, "d30": 5}
        x = {"q": 70, "m": 2, "ph": "im", "qc": [[1, "Doanh thu", ""]]}
        self.assertEqual(V.gem(t, x, None), [1] * 8)
        self.assertEqual(V.gem(t | {"d30": 90}, x | {"ph": "xa"}, (10, 5))[4:], [0, 1, 0, 0])
        self.assertIsNone(V.gem(t | {"mc": 1e9}, x, None))


if __name__ == "__main__":
    unittest.main()
