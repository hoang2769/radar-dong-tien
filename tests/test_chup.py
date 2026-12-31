import json, tempfile, threading, time, unittest
from pathlib import Path

import chup as C


class Phep(unittest.TestCase):
    def test_nhan(self):
        self.assertEqual([C.label(x) for x in ("Binance-Cold 2", "UPbit", "Ripple", "Tezos Foundation Baker 1", "chrislarsen", "", None, "Gate.io 2", "Black Hole Address(1)")],
                         ["san", "san", "hd", "hd", "", "", "", "san", "hd"])

    def test_chi_ghi_khi_doi(self):
        o = {}
        C.put(o, 10, {"a": 100, "b": 50})
        C.put(o, 11, {"a": 100, "b": 70})
        self.assertEqual(o["w"], {"a": [10, 100.0], "b": [10, 50.0, 11, 70.0]})
        a, b = C.pair(o, 11)
        self.assertEqual((a, b), ({"a": 100, "b": 50}, {"a": 100, "b": 70}))

    def test_vi_moi_va_vi_roi_danh_sach(self):
        """Ví mới vào chỉ tính phần vượt mức cuối danh sách hôm trước; ví rời danh sách chỉ tính tới mức cuối hôm nay."""
        o = {}
        C.put(o, 10, {"a": 100, "b": 50, "c": 20}, 3)
        C.put(o, 11, {"a": 100, "d": 90, "c": 25}, 3)
        a, b = C.pair(o, 11)
        self.assertEqual((a["d"], b["d"]), (20, 90))
        self.assertEqual((a["b"], b["b"]), (50, 25))
        o = {}
        C.put(o, 10, {"a": 100, "b": 50})
        C.put(o, 11, {"a": 100, "b": 50, "e": 10})
        a, b = C.pair(o, 11)
        self.assertEqual(a["e"], b["e"])                   # nhỏ hơn mức cuối hôm trước: không coi là mua

    def test_nhom_va_khoan_lon(self):
        a = {f"w{i}": 1000 - i for i in range(100)}
        b = {**a, "w0": 1500, "w1": 999 + 40, "w2": 0, "w3": 997 - 10}
        r = C.day(a, b, set(a) - {"w2"}, 200)
        self.assertEqual((r["n"][0], r["x"][0], r["t"], r["bl"]), (30, 500, ["w1", 40], [[500, "w0"]]))
        self.assertIsNone(r["n"][1])                       # chưa đủ 200 ví thì để trống

    def test_thieu_ngay_thi_trong(self):
        W = lambda k: {f"w{i}": 5000 - i + (k if i == 5 else 0) for i in range(1000)}
        o = {}
        for d, k in ((100, 0), (101, 7), (103, 9), (104, 12), (105, 12)):
            C.put(o, d, W(k))
        C.settle(o, 1e9, 106)
        self.assertEqual({d: r["n"][0] for d, r in o["R"].items()}, {"101": 7, "104": 3, "105": 0})
        c = C.chart(o, 1e9, {"s": "x"})
        self.assertEqual((c["d0"], c["g"][0]["n"]), (101, [7, None, None, 3, 0]))
        self.assertEqual(o["D"], [105])                    # chỉ giữ lần chụp cuối để ngày mai trừ
        C.put(o, 106, W(20))
        C.settle(o, 1e9, 107)
        self.assertEqual(o["R"]["106"]["n"][0], 8)

    def test_chua_du_ngay(self):
        o = {}
        C.put(o, 100, {f"w{i}": 5000 - i for i in range(1000)})
        C.settle(o, 1e9, 101)
        self.assertEqual(C.chart(o, 1e9, {}), {"w": [101, 1000]})

    def test_vi_chua_ro_loai_thi_khong_cong(self):
        self.assertEqual((C.kind({"ask": 1, "k": {"a": ""}}, "a"), C.kind({"ask": 1}, "b"), C.kind({}, "b")), ("", "?", ""))


class Nguon(unittest.TestCase):
    def test_xrp_nhay_qua_ngay_dung_yen(self):
        S, n = {100: 5, 300: 8}, []                        # sổ cái đổi: số dư

        def ask(u, q, **k):
            i = q["params"][0]["ledger_index"]
            n.append(i)
            p = max((s for s in S if s <= i), default=None)
            return {"result": {"error": "actNotFound"} if p is None else {"account_data": {"Balance": S[p] * 1e6, "PreviousTxnLgrSeq": p}}}
        old, C.ask = C.ask, ask
        try:
            r = C.Xrp().one("a", {d: d * 50 for d in range(1, 11)})
        finally:
            C.ask = old
        self.assertEqual(r, {1: 0, **{d: 5 for d in range(2, 6)}, **{d: 8 for d in range(6, 11)}})
        self.assertEqual(len(n), 3)

    def test_hong_giua_chung_khong_mat_so_cu(self):
        with tempfile.TemporaryDirectory() as t:
            j = C.Job(Path(t), seed=False)
            j.st["kaspa"] = {"D": [1], "w": {"a": [1, 5]}}

            def f(o):
                o["w"].clear()
                raise ValueError("đứt")
            j.guard("kaspa", f)
            self.assertEqual((j.st["kaspa"]["w"], len(j.err)), ({"a": [1, 5]}, 1))

    def test_bnb(self):
        with tempfile.TemporaryDirectory() as t:
            c = C.Bsc(Path(t), None, None, None)
            c.th.start()
            o, day = c.st.setdefault("x", {"a": "0x"}), int(time.time() // 86400)
            for d in range(day - 4, day):
                C.exact(o, d, {f"w{i}": 10 ** 6 - i + (d * 100 if i == 3 else 0) for i in range(1000)})
            D, QC = {"x": {}, "e": {1: 1}}, {}
            c.fill({"x": {"c": "binance-smart-chain", "mine": set}, "e": {"c": "ethereum"}}, D, QC, lambda s: None)
            self.assertEqual([D["x"][str(d)][0] for d in range(day - 3, day)], [100] * 3)
            self.assertEqual((QC["x"][1]["w"]["1"]["r"][0][:2], D["e"]), (["w3", 100.0], {1: 1}))
            self.assertTrue(json.loads((Path(t) / "chup_bsc.json").read_text())["x"]["R"])


if __name__ == "__main__":
    unittest.main()
