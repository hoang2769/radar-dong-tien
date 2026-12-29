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

    def test_moves(self):
        a, b = {"a": 10, "b": 5, "c": 4, "d": 3}, {"b": 12, "a": 9, "e": 6, "c": 4}
        M = H.moves(a, b)                                  # d rời danh sách: hôm nay không quá 4, nên không kết luận là đã bán
        self.assertEqual((M["b"], M["a"], M["d"], M["e"]), ((7, 2, 1), (-1, 1, 2), (0, 4, None), (3 - 0, None, 3)))
        self.assertEqual(H.by_rank({"x": (1, 5, 4), "y": (2, 25, 28), "s": (9, 1, 1), "z": (-1, 80, None)}, {"x": "lon", "y": "lon", "z": "lon", "s": "san"}), [1, 2, 0, -1])
        self.assertEqual(H.moves({"a": 3, "b": 1}, {"a": 3})["a"][0], 0)   # độ dài khác nhau thì cắt về bằng nhau

    def test_groups(self):
        K = dict.fromkeys("abcdefg", "lon") | {"s": "san"}
        M = {"a": (.1, 1, 1), "b": (.101, 2, 2), "c": (.102, 3, 3), "s": (.1, 4, 4), "d": (.5, 5, 5), "e": (-.1, 6, 6), "f": (-.1, 7, 7)}
        self.assertEqual(H.groups(M, K), [[3, .303]])

    def test_history(self):
        st = {"t": {"x": {"c": "ethereum", "t": time.time(), "top": [[A(i + 100), 2 - i / 100 + (i == 0)] for i in range(30)],
                          "d": {"99": {A(i + 100)[2:14]: 2 - i / 100 for i in range(30)}, "100": {A(i + 100)[2:14] + ("" if i else ""): 2 - i / 100 for i in range(30)}}}},
              "code": {"ethereum": {A(i + 100): 0 for i in range(30)}}}
        x = H.table(st, 100, [{"id": "x"}])["t"]["x"]
        self.assertEqual((x["f"], x["mv"], x["cl"]), ([[100, 1, 0, 0, 0, 0]], [], []))
        self.assertEqual(len(H.table(st, 100, [{"id": "x"}])["t"]["x"]["f"]), 1)   # chạy lại trong ngày không ghi trùng

    def test_score(self):
        t = {"id": "x", "mc": 1e8, "sc": {"accum": 80}}
        oc = {"flow": {"t": {"x": {"res": 5e6, "o7": 5e5, "i7": 0}}}}
        self.assertEqual(V.score(t, oc, {}), [90, 80, 100, None])
        self.assertIsNone(V.score(t, {}, {}))              # một phần thì không chấm
        self.assertEqual(V.score(t, oc, {"x": {"w": {"n": 5, "d": -.5}}})[3], 0)

    def run_once(self, sup=1000, price=1.0, code="0x"):
        top = [{"address": A(i + 100), "rawBalance": "10"} for i in range(30)] + [{"address": EX, "rawBalance": "100"}, {"address": A(0), "rawBalance": "500"}]
        get = lambda u: {"holdersCount": 77} if "TokenInfo" in u else {"holders": top}
        post = lambda url, b: [{"id": x["id"], "result": code if x["method"] == "eth_getCode" else hex(sup) if x["params"][0]["data"] == "0x18160ddd" else "0x0"} for x in b]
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
        self.assertEqual((x["g"]["lon"], x["g"]["san"], x["t10"], x["n"], x["w"]), (60, 20, 36 + 2, None, None))

    def test_address_and_cache(self):
        self.run_once()
        J = json.loads((Path(self.d.name) / "holders.json").read_text("utf-8"))
        self.assertEqual((J["a"], "san" in json.loads((Path(self.d.name) / "labels.json").read_text("utf-8"))), ({"x": ["ethereum", A(1)]}, True))

    def test_other_chain(self):
        self.assertEqual(self.run_once(price=.1), {})      # trên chain này chỉ có một phần nhỏ vốn hóa, không tốn lượt hỏi nào

    def test_gem(self):
        t = {"mc": 1e8, "circ": 90, "vol": 5e6, "d30": 5}
        x = {"q": 70, "m": 2, "ph": "im", "qc": [[1, "Doanh thu", ""]]}
        self.assertEqual(V.gem(t, x, None), [1] * 8)
        self.assertEqual(V.gem(t | {"d30": 90}, x | {"ph": "xa"}, (10, 5))[4:], [0, 1, 0, 0])
        self.assertIsNone(V.gem(t | {"mc": 1e9}, x, None))
        self.assertEqual(V.gem(t, x | {"qc": [[None, "Doanh thu", "Là đồng tiền"]]}, None)[1], 0)   # DASH, ETC không xét doanh thu


if __name__ == "__main__":
    unittest.main()
