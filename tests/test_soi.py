import json
import unittest
from pathlib import Path

import gom as G
import soi as S

D = 86400


class TestSoi(unittest.TestCase):
    def test_nhan(self):
        M = {1: {"a": 5, "b": 9}, 2: {"a": 205, "b": 300, "c": 150}}
        self.assertEqual(S.nhan(M, [2], {"a", "c"}, 100), [("a", 2 * D, 3 * D - 1), ("c", 2 * D, 3 * D - 1)])

    def test_con_lai(self):
        """Ví a nhận 300 nhưng cuối kỳ chỉ còn thêm 150: mỗi loại tính một nửa. Ví b đã chuyển hết đi thì không tính."""
        R = [[10, "a", 100, {"mk": 100}, []], [20, "a", 200, {"san": 200}, []], [5, "b", 50, {"vi": 50}, []]]
        self.assertEqual(S.con_lai(R, {"a": 50, "b": 7}, {"a": 200, "b": 7}), [["a", 150, {"mk": 50, "san": 100}, 20]])

    def test_tru_hai_dau(self):
        """a nhận 100 từ b: a trừ 100, b cộng lại 100, tổng nhóm không đổi."""
        M = {1: {"a": 0, "b": 500}, 2: {"a": 100, "b": 400}}
        X = S.tru([[2 * D + 9, "a", 100, {"vi": 100}, [["vi", "b", 100, 2 * D]]]], M, [2], {"a", "b"})
        self.assertEqual(X[2], {"a": [0, 100], "b": [0, -100]})
        g = S.nhom(M, [2], {"a", "b"}, X)[2][0]
        self.assertEqual(g, [0, 0, 0])

    def test_tru_khong_qua_muc_doi(self):
        """Ví nhận 100 rồi chuyển đi 70 trong ngày: chỉ trừ 30."""
        M = {1: {"a": 0}, 2: {"a": 30}}
        self.assertEqual(S.tru([[2 * D, "a", 100, {"mk": 100}, [["mk", "M", 100, 2 * D]]]], M, [2], {"a"})[2]["a"], [30, 0])

    def test_gui_thang_tru_ca_chieu_ra(self):
        """b gửi 100 thẳng cho ví ngoài nhóm: không tính là bán. Khoản a nhận từ b đã nằm trong đó, không trừ hai lần."""
        M = {1: {"a": 0, "b": 500}, 2: {"a": 60, "b": 400}}
        X = S.tru([[2 * D, "a", 60, {"vi": 60}, [["vi", "b", 60, 2 * D]]]], M, [2], {"a", "b"}, {(2, "b"): 100})
        self.assertEqual(X[2], {"a": [0, 60], "b": [0, -100]})

    def test_ky_sau(self):
        self.assertIsNone(S.ky_sau([[1, 5], [80, 5]]))
        self.assertEqual(S.ky_sau([[0, 1], [79, 1], [190, 1], [260, 1]]), [330, 371])

    def test_ai_giu_du_tong(self):
        B = {"s": 30, "a": 20, "b": 10, "c": 1}
        x = S.ai_giu(B, 100, lambda a: "san" if a == "s" else "vi", 3)
        self.assertEqual(x, {"san": [30, 1], "vi": [30, 2], "nho": [40, 0]})
        self.assertEqual(sum(v for v, _ in x.values()), 100)

    def test_lich_va_doi_chieu(self):
        ops = [{"timestamp": 2 * D + 50 - k, "from": "0xS", "to": "0xA", "value": str(10 ** 18), "type": "transfer"} for k in range(2)]
        hoi = []

        def fetch(u):
            hoi.append(u)
            het = f"timestamp={2 * D + 49}" in u             # trang sau rỗng thì mới là hết
            return {"operations": [] if het else [*ops, ops[1], {**ops[1], "type": "approve"}]}
        L = S.Lich({}, "t", 1e18, 9e99, fetch, 100)
        S.HD.STEP, cu = 0, S.HD.STEP
        try:
            M = {1: {"0xa": 1}, 2: {"0xa": 4}}
            self.assertEqual(S.lech(L, "0xa", 2, M), 0)      # hai lệnh trùng hệt trong một giây vẫn tính đủ
            self.assertEqual(S.lech(L, "0xa", 2, M), 0)
            self.assertEqual(len(hoi), 2)                    # lần sau không hỏi lại
        finally:
            S.HD.STEP = cu
        with self.assertRaises(S.Het):
            S.Lich({}, "t", 1, 0, fetch, 100)("0xa", 0, 9)

    def test_trang_ngan_van_doc_tiep(self):
        """Xin 1000 dòng mà nguồn chỉ trả 2 dòng mỗi trang: vẫn phải đọc tới hết."""
        ops = [{"timestamp": 50 - k, "from": "0xS", "to": "0xA", "value": "1", "type": "transfer"} for k in range(9)]

        def fetch(u):
            t = int(u.split("timestamp=")[1].split("&")[0])
            return {"operations": [x for x in ops if x["timestamp"] <= t][:2] if t > 42 else []}
        S.HD.STEP, cu = 0, S.HD.STEP
        try:
            self.assertEqual(len(S.Lich({}, "t", 1, 9e99, fetch, 1000)("0xa", 0, 60)), 9)
        finally:
            S.HD.STEP = cu

    def test_ghep(self):
        x = {"d0": 99, "g": [{"k": (1, 100), "n": [5, 90, None]}]}
        s = {"d": 101, "G": {"100": [[100, 60, 30]], "101": [[7, 0, 0]]}, "S": {"mk": 60, "san": 10}, "S7": {}, "san": [50] * 30 + [40], "mo": [], "ke": None}
        o = {"w": {"30": {}, "90": {}}, "ln": [100, [1, 1, 1], [None] * 3, 4]}
        S.ghep(x, s, o, 1000, lambda p: p, G.verdict)
        self.assertEqual(x["g"][0]["n"], [5, 10, 7])
        self.assertEqual((x["g"][0]["tru"], x["ad"]), ([[1, 60, 30]], 100))
        self.assertEqual((o["w"]["30"]["g"], o["w"]["30"]["ex"], "90" in o["w"]), (1.7, -1, False))
        self.assertEqual(o["ln"][2], [5, 4, None])

    def test_cau_hinh(self):
        """Mỗi ví chỉ nằm trong một nhóm, và không ví nào của dự án bị coi là ví sàn."""
        own = S.HD.names()["san"]
        for c in json.loads(Path(S.__file__).with_name("soi.json").read_text("utf-8")).values():
            A = [*c["khoa"], *c["stake"], *c["nghi"], *c["ten"]]
            self.assertEqual(len(A), len(set(A)))
            self.assertTrue(all(len(a) == 42 and a == a.lower() for a in A))
            self.assertFalse([a for a in [*c["khoa"], *c["stake"], *c["nghi"]] if a in own])


class TestMocSan(unittest.TestCase):
    def test_moc(self):
        st = {}
        G.moc_san(st, {"x": {"a": 1}, "y": {"b": .01}}, 10)
        self.assertEqual(st["exi"], {"x": 10})
        G.moc_san(st, {"x": {"a": 1.4}, "y": {"b": .01}}, 11)      # số dư đổi, danh sách không đổi: vẫn so được
        self.assertEqual(st["exi"], {"x": 10})
        G.moc_san(st, {"x": {"a": 1.4, "c": .5}, "y": {}}, 12)
        self.assertEqual(st["exi"], {"x": 12})


if __name__ == "__main__":
    unittest.main()
