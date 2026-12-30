import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import alerts as A

SYM = {"NEAR", "BTC", "PEPE"}
R = {"tokens": [{"id": "near", "s": "NEAR", "p": 1.8, "mc": 1e9, "st": "x"}, {"id": "bitcoin", "s": "BTC", "p": 80000, "mc": 1e12, "st": "x"}]}


class T(unittest.TestCase):
    def test_orders(self):
        P, W, bad = A.orders("/lenh\nNEAR mua 2,1 cat 1.85\nbtc short 90.000,5 cắt 95000\nABC mua 1 cat 2\ntheo BTC, PEPE LA", SYM)
        self.assertEqual(P, [{"s": "NEAR", "d": 1, "e": 2.1, "sl": 1.85}, {"s": "BTC", "d": -1, "e": 90000.5, "sl": 95000}])
        self.assertEqual((W, bad), (["BTC", "PEPE"], ["ABC mua 1 cat 2"]))
        self.assertEqual(A.orders("/lenh", SYM), ([], [], []))

    def test_only_owner(self):
        m = lambda c, x: {"message": {"chat": {"id": c}, "text": x}}
        self.assertIsNone(A.inbox([m(2, "/lenh\nNEAR mua 2 cat 1")], 1, SYM))
        self.assertIsNone(A.inbox([m(1, "chào")], 1, SYM))
        self.assertEqual(len(A.inbox([m(1, "/lenh\nNEAR mua 2 cat 1"), m(1, "/lenh")], "1", SYM)[0]), 0)      # tin sau thay tin trước

    def test_held(self):
        k = lambda *p: [x[0][:2] for x in A.held([dict(zip(("s", "d", "e", "sl"), q)) for q in p], R)]
        self.assertEqual(k(("NEAR", 1, 2.1, 1.85)), ["xs"])
        self.assertEqual(k(("BTC", -1, 90000, 95000)), ["xt"])
        self.assertEqual(k(("NEAR", 1, 1.7, 1.6), ("NEAR", 1, 1.5, 1.5), ("LA", 1, 1, 2)), [])

    def test_coin_on_hold_is_not_suggested(self):
        """Coin số chưa khớp: không báo tín hiệu, không nằm trong bản tóm tắt, nhưng lệnh thật vẫn được canh cắt lỗ."""
        r = {"tokens": [{"id": "near", "s": "NEAR", "p": 1.8, "mc": 1e9, "st": "Tăng", "d1": 12}, {"id": "bitcoin", "s": "BTC", "p": 80000, "mc": 1e12, "st": "x", "d1": 1}]}
        f = {"i": 9e6, "o": 0, "res": 2e7}
        oc = {"flow": {"t": {"near": f, "bitcoin": f}}, "view": {"ls": {"bc": ["near", "bitcoin"], "tot": ["near"]}, "tk": {"near": {"bc": ["gom", 4, 0, 6, [["san", 1, "rút"]]]}}}}
        keys = lambda o: [k for k, _ in A.events(r, o, {"NEAR"}, {"near": "Giảm"}, 0)]
        self.assertEqual(keys(oc), ["fnearTrue", "fbitcoinTrue", "pnearTrue", "gneargom", "snearTăng"])
        oc["verify"] = {"hold": ["near"]}
        self.assertEqual(keys(oc), ["fbitcoinTrue", "hnear"])
        b = A.brief(r, oc, {"NEAR"})
        self.assertIn("Bằng chứng nghiêng về gom: BTC", b)
        self.assertNotIn("Dự án tốt", b)
        self.assertIn("NEAR đang kiểm tra lại", b)
        self.assertEqual(len(A.held([{"s": "NEAR", "d": 1, "e": 2.1, "sl": 1.85}], r)), 1)

    def test_main_round_trip(self):
        """Gửi /lenh, chạy một lượt: bot xác nhận, báo thủng cắt lỗ, ghi nhớ lệnh; lượt sau không báo lại."""
        sent, ups = [], [{"update_id": 7, "message": {"chat": {"id": 5, "type": "private"}, "text": "/lenh\nNEAR mua 2.1 cat 1.85"}}]

        class Rs:
            def __init__(s, r): s.r = r
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s, *a): return json.dumps({"result": s.r}).encode()

        def op(q, timeout=0):
            b = json.loads(q.data)
            if q.full_url.endswith("getUpdates"):
                return Rs([u for u in ups if u["update_id"] >= b.get("offset", 0)])
            sent.append(b["text"])
            return Rs({})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(A, "ROOT", pathlib.Path(d)), mock.patch.object(A, "STATE", pathlib.Path(d) / "c/a.json"), \
                mock.patch("urllib.request.urlopen", op), mock.patch.dict(os.environ, {"TELEGRAM_TOKEN": "x", "TELEGRAM_CHAT": "", "WATCH": ""}):
            (pathlib.Path(d) / "web/data").mkdir(parents=True)
            (pathlib.Path(d) / "web/data/radar.json").write_text(json.dumps(R | {"tokens": [t | {"d1": 1} for t in R["tokens"]]}))
            self.assertEqual(A.main(), 0)
            self.assertTrue(any("Đã nhận 1 lệnh" in x for x in sent) and any("thủng cắt lỗ 1.85" in x for x in sent), sent)
            n = len(sent)
            self.assertEqual(A.main(), 0)
            self.assertEqual(sent[n:], [])


if __name__ == "__main__":
    unittest.main()
