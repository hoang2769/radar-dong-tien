import json
import tempfile
import unittest
from pathlib import Path

import lichsu as L

D = L.DAY


def gia(**kw):
    return {"bitcoin": 100.0, **{f"c{i}": 10.0 for i in range(60)}, **kw}


class So(unittest.TestCase):
    def chay(self, txt, snap, now, lists, g):
        moi = L.buoc(L.doc(txt)[0], snap, now, lists, g, {})
        if any("k" in r for r in moi):
            snap[str(now)] = dict(g)
        return L.noi_them(txt, moi)

    def test_ghi_va_cham(self):
        s, G, X = {}, {"gom": ["a"]}, {"bx": ["b"]}
        t0 = 20000 * D + 500
        t = self.chay("", s, t0, G | X, gia(a=10, b=10))
        r = L.doc(t)[0]
        self.assertEqual([("luat" in x, x.get("i")) for x in r], [(True, None), (False, "a"), (False, "b")])
        self.assertEqual(self.chay(t, s, t0 + D - 1, G | X, gia(a=12, b=8)), t)        # chưa đủ 24 giờ, còn trong danh sách: không ghi gì
        t2 = self.chay(t, s, t0 + D + 600, G, gia(a=12, b=8))
        self.assertTrue(t2.startswith(t))
        k = L.doc(t2)[0][3:]
        self.assertEqual([(x["r"], x["d"], x["x"], x["m"]) for x in k], [(2, 1, 20.0, 0.0), (3, 1, -20.0, 0.0)])
        st = L.thong_ke(L.doc(t2)[0])
        self.assertEqual(st["gom"]["1"][:3], [1, 100, 20.0])
        self.assertEqual(st["bx"]["1"][:3], [1, 100, -20.0])                             # báo yếu, coin kém thị trường: đúng
        self.assertEqual(self.chay(t2, s, t0 + D + 1200, G, gia(a=99, b=8)), t2)        # đã chấm thì không chấm lại

    def test_led_giu_chieu_that(self):
        s, t0 = {}, 20000 * D
        t = self.chay("", s, t0, {"bx": ["b"]}, gia(b=10))
        t = self.chay(t, s, t0 + 7 * D, {}, gia(b=8))
        self.assertEqual(L.led(L.doc(t)[0])["bx"]["7"], [1, -20.0, 0])                   # không lần nào hơn thị trường

    def test_tre_mat_va_ghi_lai(self):
        s, t0, G = {}, 20000 * D, {"gom": ["a"]}
        t = self.chay("", s, t0, G, gia(a=10))
        g = gia(a=11)
        del g["a"]
        self.assertEqual(self.chay(t, s, t0 + D + 60, {}, g), t)                          # tạm thiếu giá thì chờ
        t1 = self.chay(t, s, t0 + D + 4 * 3600, {}, g)
        self.assertEqual(L.doc(t1)[0][-1]["vi"], "mat")
        t2 = self.chay(t, s, t0 + D + 4 * 3600, {}, gia(a=11))
        self.assertEqual(L.doc(t2)[0][-1]["vi"], "tre")
        self.assertEqual(L.thong_ke(L.doc(t2)[0])["gom"]["1"][0::5], [0, 1])              # thiếu giá vẫn được đếm ra ngoài
        t3 = self.chay(t2, s, t0 + 30 * D, G, gia(a=11))
        self.assertEqual(sum("k" in r for r in L.doc(t3)[0]), 2)

    def test_sua_la_lo(self):
        t = self.chay("", {}, 20000 * D, {"gom": ["a", "c1", "c2"]}, gia(a=10))
        for hong in (t.replace('"p":10.0', '"p":9.0', 1), "".join(t.splitlines(True)[:2] + t.splitlines(True)[3:])):
            self.assertNotEqual(hong, t)
            with self.assertRaises(L.Hong):
                L.doc(hong)

    def test_doi_luat(self):
        s, t0 = {}, 20000 * D
        t = self.chay("", s, t0, {"gom": ["a"], "bp": ["a"]}, gia(a=10))
        t = self.chay(t, s, t0 + D, {}, gia(a=11))
        cu = dict(L.LUAT)
        try:
            L.LUAT["gom"] += 1
            t = self.chay(t, s, t0 + D + 60, {}, gia(a=11))
            st = L.thong_ke(L.doc(t)[0])
        finally:
            L.LUAT.clear()
            L.LUAT.update(cu)
        self.assertEqual((st["gom"]["n"], st["gom"]["1"][0], st["bp"]["n"], st["bp"]["1"][0]), (0, 0, 1, 1))
        self.assertEqual(sum("k" in r for r in L.doc(t)[0]), 2)                          # dòng cũ vẫn còn trong sổ

    def test_mo_so(self):
        a = self.chay("", {}, 20000 * D, {"gom": ["a"]}, gia(a=10))
        b = self.chay(a, {}, 20040 * D, {"gom": ["c1"]}, gia(a=10))                       # sang tháng khác
        khac = self.chay("", {}, 20001 * D, {"gom": ["c2"]}, gia())
        self.assertEqual("".join(x for _, x in sorted(L.chia(b).items())), b)

        def web(w, g):
            F = {}
            for goc, x in ((L.WEB + "so/", w), (L.GIT, g)):
                if x:
                    F[goc + "muc-luc.json"] = json.dumps(sorted(L.chia(x)))
                    F.update({f"{goc}{m}.txt": y for m, y in L.chia(x).items()})
            return F.get
        with tempfile.TemporaryDirectory() as d:
            c = Path(d)
            self.assertEqual(L.mo(c, web(None, None)), ("", []))
            self.assertEqual(L.mo(c, web(None, b))[0], b)                                 # mất hết thì lấy lại từ GitHub
            (c / "so.txt").write_text(b, "utf-8")
            self.assertEqual(L.mo(c, web(a, a))[0], b)                                    # bản chưa đăng kịp mà nối tiếp thì giữ
            (c / "so.txt").write_text(khac, "utf-8")
            self.assertEqual(L.mo(c, web(a, a))[0], a)                                    # lệch với bản đã công bố thì theo bản công bố
            with self.assertRaises(L.Hong):
                L.mo(c, web(a, khac))

            def loi(u):
                raise OSError("mạng")
            with self.assertRaises(OSError):
                L.mo(c, loi)

    def test_sao(self):
        a = self.chay("", {}, 20000 * D, {"gom": ["a"]}, gia(a=10))
        b = self.chay(a, {}, 20040 * D, {"gom": ["c1"]}, gia(a=10))
        khac = self.chay("", {}, 20001 * D, {"gom": ["c2"]}, gia())
        with tempfile.TemporaryDirectory() as d:
            def ghi(ten, x):
                p = Path(d) / ten
                p.mkdir()
                for m, y in L.chia(x).items():
                    (p / f"{m}.txt").write_text(y, "utf-8")
                (p / "muc-luc.json").write_text(json.dumps(sorted(L.chia(x))), "utf-8")
                return p
            dich = Path(d) / "dich"
            dich.mkdir()
            A, B, K = ghi("a", a), ghi("b", b), ghi("k", khac)
            L.sao(A, dich)
            self.assertEqual(L.sao(B, dich), b.count("\n"))
            for x in (A, K):                                                              # bản ngắn hơn hay khác đi đều bị từ chối
                with self.assertRaises(L.Hong):
                    L.sao(x, dich)


if __name__ == "__main__":
    unittest.main()
