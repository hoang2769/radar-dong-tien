import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
import nhanh as N

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)


def goi(files):
    t = io.BytesIO()
    with tarfile.open(fileobj=t, mode="w") as x:
        for k, v in files.items():
            i = tarfile.TarInfo(k)
            i.size = len(v)
            x.addfile(i, io.BytesIO(v))
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as x:
        x.writestr("artifact.tar", t.getvalue())
    return z.getvalue()


class Nhanh(unittest.TestCase):
    def test_only_interface_files(self):
        self.assertTrue(N.chi_giao_dien(["web/app.js", "TIEN-DO.md", "web/bai/a.json"]))
        for f in (["web/app.js", "collect.py"], ["web/app.js", ".github/workflows/web.yml"], ["web/data/radar.json"], ["tests/x.py"], ["TIEN-DO.md"], [], ["web/a"] * 300):
            self.assertFalse(N.chi_giao_dien(f), f[:2])

    def test_picks_fresh_main_build(self):
        a = lambda h, br="main", ex=False: {"expired": ex, "created_at": f"2027-01-01T{h:02}:30:00Z", "workflow_run": {"head_branch": br}}
        self.assertEqual(N.chon([a(10), a(11), a(11, "nhap"), a(11, ex=True)], NOW), a(11))
        self.assertIsNone(N.chon([a(9)], NOW))
        self.assertIsNone(N.chon([a(11, "nhap")], NOW))

    def test_unpack_keeps_only_data(self):
        good = {f"./data/{f}": b"{}" for f in N.CAN}
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "web" / "data"
            out.mkdir(parents=True)
            (out / "cu.json").write_text("1")
            N.bung(goi({**good, "./data/gom/near.json": b"[1]", "./app.js": b"cu", "./data/../../xau": b"x"}), out)
            self.assertEqual(json.loads((out / "gom" / "near.json").read_text()), [1])
            self.assertEqual(sorted(p.name for p in Path(d).rglob("*") if p.is_file()), sorted([*N.CAN, "near.json"]))
            with self.assertRaises(FileNotFoundError):
                N.bung(goi({"./data/radar.json": b"{}"}), out)
            self.assertTrue((out / "gom" / "near.json").exists())      # bản hỏng không được xóa bản đang có


if __name__ == "__main__":
    unittest.main()
