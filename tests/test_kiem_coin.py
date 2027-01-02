import unittest

import kiem_coin as K


class TestKiemCoin(unittest.TestCase):
    def test_trung(self):
        a, b = [100, 0, 50, "S", "v", "t1"], [340, 0, 49, "S", "v", "t1"]
        self.assertEqual(K.trung([a, b]), [("t1", 0, "v")])
        self.assertEqual(K.trung([a, [100, 0, 70, "S", "v", "t1"], [100, 1, 50, "S", "v", "t1"]]), [])   # một giao dịch nhiều chặng thì không phải trùng

    def test_nguoc(self):
        """Cá voi rút 9 mà sàn lại thêm coin: nói ngược nhau."""
        self.assertEqual(K.nguoc([[11, 20, 11]], [100, 101], 10, 1, 5), [[11, -9, 1]])
        self.assertEqual(K.nguoc([[11, 20, 11]], [100, 92], 10, 1, 5), [])
        self.assertEqual(K.nguoc([[11, 12, 11]], [100, 101], 10, 1, 5), [])              # lệch nhỏ thì bỏ qua

    def test_doi_vi(self):
        self.assertEqual(K.doi_vi([["a", -290, 1, 2], ["b", 280, 0, 3], ["c", 50, 5, 4]]), [("a", "b")])


if __name__ == "__main__":
    unittest.main()
