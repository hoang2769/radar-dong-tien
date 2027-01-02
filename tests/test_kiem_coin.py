import unittest

import kiem_coin as K


class TestKiemCoin(unittest.TestCase):
    def test_trung(self):
        a, b = [100, 0, 50, "S", "v", "t1"], [340, 0, 49, "S", "v", "t1"]
        self.assertEqual(K.trung([a, b]), [("t1", 0, "v")])
        self.assertEqual(K.trung([a, [100, 0, 70, "S", "v", "t1"], [100, 1, 50, "S", "v", "t1"]]), [])   # một giao dịch nhiều chặng thì không phải trùng

    def test_co_that(self):
        ad = lambda c: "0x" + c * 40
        log = lambda a, b, v: {"address": "0xt", "topics": [K.SO.TRANSFER, "0x" + "0" * 24 + a * 40, "0x" + "0" * 24 + b * 40], "data": hex(v)}
        san, rut, nap = {ad("e"): "S"}, [1, 0, 100, "S", ad("a"), "tx"], [1, 1, 100, "S", ad("9"), "tx"]
        ok = lambda r, *L: K.co_that(r, L, "0xt", san, 2, 1)
        self.assertTrue(ok(rut, log("e", "a", 52)))
        self.assertFalse(ok(rut, log("e", "b", 50)))             # sang ví khác
        self.assertFalse(ok(rut, log("a", "e", 50)))             # ngược chiều
        self.assertFalse(ok(rut, log("e", "a", 90)))             # sai lượng
        self.assertTrue(ok(nap, log("b", "e", 50)))              # nạp qua ví nạp nên bên gửi không phải ví gốc

    def test_doi_vi(self):
        self.assertEqual(K.doi_vi([["a", -290, 1, 2], ["b", 280, 0, 3], ["c", 50, 5, 4]]), [("a", "b")])


if __name__ == "__main__":
    unittest.main()
