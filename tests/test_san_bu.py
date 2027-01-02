import unittest

import gom as G
import holders as HD
import san_bu as B
import wallets as W


class TestSanBu(unittest.TestCase):
    def test_bu_bang_doc_lai_tu_dau(self):
        """Sổ cũ cộng phần bù phải đúng bằng sổ đọc lại từ đầu với danh sách mới."""
        import random
        R = random.Random(3)
        V = list("abcdefgh")
        rows = [(3600 * R.randrange(9), "x", *R.sample(V, 2), R.randrange(1, 50)) for _ in range(400)]
        cu, moi = {"a", "b"}, {"a", "b", "c", "d"}
        so = lambda own: B.bu_lenh(rows, set(), own)
        st = {"hours": {h: {i: list(x) for i, x in d.items()} for h, d in so(cu).items()}, "days": {}, "upto": {"x": 1}}
        B.cong(st, B.bu_lenh(rows, cu, moi))
        self.assertEqual(st["hours"], so(moi))

    def test_goi_dung_danh_sach_dang_dung(self):
        """Đổi danh sách ví sàn mà quên làm gói bù mới thì bài thử này báo."""
        import gzip
        import json
        G_ = json.loads(gzip.decompress(B.GOI.read_bytes()))
        san = set(HD.names()["san"])
        self.assertEqual(G_["toi"], B.chu_ky(san))
        self.assertEqual(G_["tu"], B.chu_ky(san - set(G_["them"])))

    def test_khong_co_goi_thi_bat_dau_lai(self):
        st = {"hours": {"0": {"x": [1, 2]}}, "days": {"2027-01-01": {"x": 1}}, "whales": [], "wallets": {}, "seg": [[0, 1]], "upto": {"x": 1}, "since": {}, "book": {}, "last": 5, "san": "khac"}
        B.chuyen(st, {"0xa"}, None, lambda s: None)
        self.assertEqual((st["hours"], st["days"], st["upto"], st["seg"], st["san"]), ({}, {}, {}, [], B.chu_ky({"0xa"})))

    def test_mot_lan(self):
        r = lambda t, usd, tx="t1": [t, "x", 0, usd, "S", "v", tx]
        self.assertEqual(W.mot_lan([r(100, 50), r(100, 70), r(340, 49), r(500, 9, "t2")]), [r(100, 50), r(100, 70), r(500, 9, "t2")])

    def test_sach(self):
        r = lambda t, usd, w="v": [t, 0, usd, "S", w, "t1", 1, 0]
        self.assertEqual(G.sach({"1": [r(100, 50), r(340, 49), r(100, 5, "san")], "2": []}, {"san"}), {"1": [r(100, 50)], "2": []})

    def test_doi_vi(self):
        """Ví a chuyển gần hết sang b: tổng hai bên chỉ còn phần không phải dời ví."""
        m = {"d": 9, "w": {"7": {"r": [["b", 280, 0, 5], ["c", 20, 3, 2], ["a", -290, 1, 9]], "n": [2, 1, 0, 0, 0, 0], "s": [300, -290]}}}
        self.assertTrue(G.doi_vi(m, {"d": 9, "tong": {"7": [20, 0, 1, 0]}, "dv": {"7": {"a": -400, "b": 280, "c": -3}}}))
        w = m["w"]["7"]
        self.assertEqual(([x[4:] for x in w["r"]], w["s"], w["n"][:2]), ([[280, 0], [0, 0], [-290, 0]], [20, 0], [1, 0]))
        self.assertFalse(G.doi_vi({"d": 10, "w": {"7": {}}}, {"d": 9, "tong": {"7": []}}))
        m = {"d": 9, "w": {"7": {"r": [["b", 100, 0, 5]], "n": [1, 0], "s": [100, 0]}}}
        G.doi_vi(m, {"d": 9, "tong": {"7": [20, 0, 1, 0]}, "dv": {"7": {}}, "mk": {"7": {"b": 80}}})
        self.assertEqual(m["w"]["7"]["r"][0][4:], [80, 1])

    def test_tong_ky(self):
        """a dời sạch sang b; c mua 20; d bán 10 mà không dời; e nhận dời 5 nhưng vẫn bớt."""
        import soi
        self.assertEqual(soi.tong_ky({"a": 290, "d": 30, "e": 9}, {"b": 290, "c": 20, "d": 20, "e": 8}, "abcde", {"a": -290, "b": 290, "e": 5}), [20, -11, 1, 2])

    def test_phan_mua_tru_doi_vi(self):
        """Ví nhận coin từ ví khác thì phần mua bằng 0; ví mua thật giữ phần mua; kỳ chưa soi để trống."""
        import soi
        g = [[0, 0, 0] for _ in soi.RK.GR]
        s = {"d": 9, "G": {"9": g}, "S7": {}, "S": {}, "san": [1] * 31, "mo": [], "ke": None, "dv": {"7": {"a": 30}, "30": {"a": 30}}, "mk": {"7": {}, "30": {"b": 5}}}
        o = {"w": {}, "l": [["a", 0, 0, 0, 3, [[3, 3], [3, 3], [3, 3]]], ["b", 0, 0, 0, 1, [None, [1, 1], None]]]}
        soi.ghep({"d0": 9, "g": []}, s, o, 1000, None, None)
        self.assertEqual([z[5] for z in o["l"]], [[[3, 0], [3, 0], [3, None]], [None, [1, .5], None]])

    def test_biet(self):
        b = G.biet({"khoa": ["k"], "stake": ["s"], "nghi": ["n"], "da": ["d"], "san_lon": "Coinbase"})
        self.assertEqual({a: x[0] for a, x in b.items()}, {"n": "nhieu", "s": "hd", "d": "hd", "k": "hd"})


if __name__ == "__main__":
    unittest.main()
