import unittest
import nguon as N

H = 3600


class TestNguon(unittest.TestCase):
    def chay(self, ops, loai, nhan, least=100):
        lich = lambda a, t0, t1: [x for x in ops if a in x[1:3] and t0 <= x[0] <= t1]
        return N.Lan(lich, lambda a: loai.get(a, "vi"), lambda a: a[0], least).xet(nhan)

    def test_mua_that(self):
        R = self.chay([(1000, "S", "a", 500)], {"S": "san"}, [("a", 0, 9999)])
        self.assertEqual([(r[2], r[3]) for r in R], [(500, {"san": 500})])

    def test_doi_vi_qua_san(self):
        """Ví b nạp vào sàn 480, ví a rút 500 cùng giờ: chỉ 20 là phần không ai bù."""
        R = self.chay([(1000, "S", "a", 500), (2000, "b", "S", 480)], {"S": "san"}, [("a", 0, 9999)])
        self.assertEqual(R[0][3], {"doi": 480, "san": 20})
        self.assertEqual(R[0][4], [["doi", "b", 480, 0], ["san", "S", 20, 0]])

    def test_khoan_nap_chi_dung_mot_lan(self):
        R = self.chay([(1000, "S", "a", 500), (1500, "S", "c", 500), (1200, "b", "S", 500)], {"S": "san"}, [("a", 0, 9999), ("c", 0, 9999)])
        self.assertEqual(sum(r[3].get("doi", 0) for r in R), 500)
        self.assertEqual(sum(r[3].get("san", 0) for r in R), 500)

    def test_nap_xa_gio_thi_khong_ghep(self):
        R = self.chay([(1000, "S", "a", 500), (1000 + 7 * H, "b", "S", 500)], {"S": "san"}, [("a", 0, 9999)])
        self.assertEqual(R[0][3], {"san": 500})

    def test_mo_khoa_di_vong_qua_san(self):
        """Hợp đồng dự án -> ví trung gian -> sàn -> ví khác -> ví lớn: vẫn phải nhận ra là hàng mở khóa."""
        ops = [(100, "M", "x", 900), (500, "x", "S", 900), (1500, "S", "y", 900), (4000, "y", "a", 900)]
        R = self.chay(ops, {"S": "san", "M": "mk"}, [("a", 0, 9999)])
        self.assertEqual(R[0][3], {"mk": 900})

    def test_phan_nam_san_tu_truoc(self):
        """Ví gửi chỉ vừa nhận 300 từ sàn, còn lại là coin cũ: phần cũ là 'vi'."""
        R = self.chay([(1000, "S", "y", 300), (4000, "y", "a", 900)], {"S": "san"}, [("a", 0, 9999)])
        self.assertEqual(R[0][3], {"san": 300, "vi": 600})

    def test_gui_di(self):
        """a gửi 300 cho ví nạp của sàn, 500 cho ví khác, 200 thẳng lên sàn: chỉ 500 là chuyển ví."""
        ops = [(10, "a", "n", 300), (900, "n", "S", 300), (20, "a", "b", 500), (30, "a", "S", 200)]
        lich = lambda a, t0, t1: [x for x in ops if a in x[1:3] and t0 <= x[0] <= t1]
        self.assertEqual(N.Lan(lich, lambda a: "san" if a == "S" else "vi", None, 100).di("a", 0, 99), 500)

    def test_gop_lenh(self):
        self.assertEqual(N.gop([(0, "S", "a", 1), (60, "S", "a", 2), (9999, "S", "a", 4)], "a", True), [[0, 60, "S", 3], [9999, 9999, "S", 4]])

    def test_tong_khong_doi(self):
        ops = [(100, "M", "x", 400), (500, "x", "S", 400), (900, "S", "y", 1000), (1300, "y", "a", 1700), (800, "b", "S", 250)]
        R = self.chay(ops, {"S": "san", "M": "mk"}, [("a", 0, 9999)])
        self.assertAlmostEqual(sum(R[0][3].values()), R[0][2])


if __name__ == "__main__":
    unittest.main()
