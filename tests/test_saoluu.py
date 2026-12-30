import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import sao_luu as S


class SaoLuu(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.d = Path(self._t.name)
        self.c = self.d / "cache"
        self.c.mkdir()

    def tearDown(self):
        self._t.cleanup()

    def kho(self):
        """Kho giả: nhận lệnh gh, trả lời như GitHub."""
        K = {"r": None, "a": {}}

        def tai(u, raw=False):
            if raw:
                return K["a"].get(u.rsplit("/", 1)[1])
            return K["r"] and {"body": K["r"]["body"], "assets": [{"name": n, "browser_download_url": "https://x/" + n} for n in K["a"]]}

        def gh(*a, vao=None):
            if a[1] == "create":
                K["r"] = {"body": "mới"}
            elif a[1] == "upload":
                K["a"][Path(a[3]).name] = Path(a[3]).read_bytes()
            elif a[1] == "edit":
                K["r"]["body"] = vao
            elif a[1] == "delete-asset":
                del K["a"][a[3]]
        return K, tai, gh

    def test_vong_doi(self):
        K, tai, gh = self.kho()
        self.assertEqual(S.lay(self.c, tai), [])                                # chưa có gói nào thì chạy bình thường
        (self.c / "alerts.json").write_text('{"rieng":1}')
        for k in range(20):
            (self.c / "etf.json").write_text(json.dumps(list(range(k + 1))))
            (self.c / "gom.json").write_text('{"a":1}')
            ngay = f"2027-01-{k + 5:02d}"
            S.goi(self.c, self.d / ngay, ngay)
            S.dang(self.d / ngay, tai, gh)
        self.assertEqual(sorted(K["a"]), [f"sl-2027-01-{x:02d}.tar.gz" for x in (5, *range(11, 25))])   # 14 ngày gần nhất và gói đầu tháng
        self.assertEqual(list(S.ban(tai)), [n[3:13] for n in sorted(K["a"])])
        self.assertNotIn("alerts.json", S.doc(K["a"]["sl-2027-01-24.tar.gz"]))
        (self.c / "etf.json").unlink()
        (self.c / "gom.json").write_text('{"a":')                               # hỏng giữa chừng
        (self.c / "rank.json").write_text('{"moi":1}')
        self.assertEqual(S.lay(self.c, tai), ["etf.json", "gom.json"])
        self.assertEqual(json.loads((self.c / "etf.json").read_text()), list(range(20)))
        self.assertEqual((self.c / "rank.json").read_text(), '{"moi":1}')       # tệp đang tốt thì không đụng

    def test_khong_tai_duoc_thi_dung(self):
        K, tai, gh = self.kho()
        (self.c / "etf.json").write_text("[1]")
        S.goi(self.c, self.d / "g", "2027-01-05")
        S.dang(self.d / "g", tai, gh)
        (self.c / "etf.json").unlink()
        K["a"]["sl-2027-01-05.tar.gz"] = b"khac"
        with self.assertRaises(S.Hong):
            S.lay(self.c, tai)
        self.assertFalse((self.c / "etf.json").exists())

    def test_nhac(self):
        x = lambda n: {"f": {"etf.json": n, "gom.json": 10}}
        self.assertEqual(S.nhac({}, "2027-01-05"), [])
        self.assertEqual(S.nhac({"2027-01-04": x(100), "2027-01-05": x(90)}, "2027-01-06"), [])
        self.assertEqual(len(S.nhac({"2027-01-04": x(100), "2027-01-05": x(40)}, "2027-01-08")), 2)


if __name__ == "__main__":
    unittest.main()
