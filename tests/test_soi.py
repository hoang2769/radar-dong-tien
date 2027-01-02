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

    def test_doi_lon_bat_vi_da_ban_sach(self):
        self.assertEqual(S.doi_lon([(1, "a", "b", 60), (2, "a", "c", 50), (3, "b", "c", 55)], 100), ["a", "c"])

    def test_hang_di(self):
        """Kho M nhả 100: 90 qua ví trung gian lên sàn, 10 về ví dự án. Lệnh của người khác trong ví trung gian không bị cộng lẫn."""
        K = S.Kho({})
        K.them(1, [(D + 10, "M", "t", 60), (D + 20, "t", "X", 60), (D + 30, "M", "t", 30), (D + 40, "M", "p", 10)], 0)
        K.them(2, [(2 * D + 5, "t", "X", 31), (2 * D + 6, "X", "z", 90)], 0)
        self.assertEqual(S.hang_di(K, {"M"}, {"X": "Sàn X"}, {"p"}, 1), {"Sàn X": 90, "da": 10})
        K = S.Kho({})
        K.them(1, [(D + 10, "M", "t", 60)], 0)
        self.assertEqual(S.hang_di(K, {"M"}, {"X": "Sàn X"}, {"p"}, 1), {"": 60})

    def test_ai_giu_du_tong(self):
        B = {"s": 30, "a": 20, "b": 10, "c": 1}
        x = S.ai_giu(B, 100, lambda a: "san" if a == "s" else "vi", 3)
        self.assertEqual(x, {"san": [30, 1], "vi": [30, 2], "nho": [40, 0]})
        self.assertEqual(sum(v for v, _ in x.values()), 100)

    def test_kho(self):
        K = S.Kho({})
        rows = [(2 * D + 5, "s", "a", 100), (2 * D + 5, "s", "a", 100), (2 * D + 9, "a", "b", 40), (2 * D + 7, "a", "b", 1)]
        K.them(2, rows, 10)
        self.assertEqual(K("a", 2 * D, 2 * D + 8), [(2 * D + 5, "s", "a", 100)] * 2)     # hai lệnh trùng hệt vẫn là hai lệnh
        self.assertEqual(len(K("a", 0, 9 * D)), 3)                                       # lệnh nhỏ không nhớ
        M = {1: {"a": 0, "b": 0}, 2: {"a": 159, "b": 41}}
        self.assertEqual(S.lech(rows, M, 2, 1e6), [])
        self.assertEqual(S.lech(rows[1:], M, 2, 1e6), [("a", -100)])                     # thiếu một lệnh là thấy ngay

    def test_doc_lenh(self):
        hoi = []

        class Nut:
            def ask(self, m, p):
                hoi.append((int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)))
                b = hoi[-1][0]
                w = lambda x: "0x" + x.rjust(64, "0")
                return [{"blockNumber": hex(b), "topics": [S.TRANSFER, w("aa"), w("bb")], "data": hex(5 * 10 ** 18)}]
        R = S.doc_lenh(Nut(), "t", 1000, 1249, 0, 2500, 1e18)
        self.assertEqual(sorted(hoi), [(1000, 1099), (1100, 1199), (1200, 1249)])        # không sót, không trùng khối
        self.assertEqual([(r[0], r[3]) for r in R], [(0, 5), (1000, 5), (2000, 5)])
        self.assertEqual(R[0][2], "0x" + "bb".rjust(40, "0"))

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
            A = [*c["khoa"], *c["stake"], *c["nghi"], *c["ten"], *c["da"]]
            self.assertIn(c["quy"], c["da"])
            for _, v, _, _, di in c["mo"]:
                self.assertEqual(sum(di.values()), v)                 # biết hết hàng đi đâu
            self.assertEqual(len(A), len(set(A)))
            self.assertTrue(all(len(a) == 42 and a == a.lower() for a in A))
            self.assertFalse([a for a in [*c["khoa"], *c["stake"], *c["nghi"], *c["da"]] if a in own])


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
