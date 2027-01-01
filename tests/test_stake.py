import base64, contextlib, io, json, tempfile, unittest
from pathlib import Path
from unittest import mock

import chup as C
import stake as S

A = lambda o, sol: {"account": {"data": [base64.b64encode(bytes([o]) * 32).decode(), "base64"], "lamports": int(sol * 1e9)}}


class Stake(unittest.TestCase):
    def rpc(self, hong=()):
        def f(m, p):
            if m == "getVoteAccounts":
                return {"current": [{"votePubkey": "v1", "activatedStake": int(70e9)}], "delinquent": [{"votePubkey": "v0", "activatedStake": 0}]}
            v = p[1]["filters"][1]["memcmp"]["bytes"]
            if v in hong:
                raise RuntimeError("hỏng")
            return {"v1": [A(1, 50), A(1, 10), A(2, 10)], "cu": [A(2, 3)]}[v]
        return f

    def test_cong_theo_chu_va_nho_validator_cu(self):
        t = 20819 * S.DAY + 600
        with mock.patch.object(S, "rpc", self.rpc()):
            x = S.scan({"v": {"cu": 20818, "xa": 20700}}, t, 0)
        self.assertEqual((x["d"], sorted(x["w"].values()), x["tot"], x["v"]), (20818, [13, 60], 73, {"cu": 20818, "v1": 20819}))

    def test_thieu_mot_validator_thi_bo(self):
        with mock.patch.object(S, "rpc", self.rpc({"cu"})), self.assertRaises(RuntimeError):
            S.scan({"v": {"cu": 20818}}, 20819 * S.DAY, 0)

    def test_tong_khong_khop_thi_bo(self):
        with mock.patch.object(S, "rpc", lambda m, p: {"current": [{"votePubkey": "v1", "activatedStake": int(1e12)}], "delinquent": []} if m == "getVoteAccounts" else [A(1, 5)]), self.assertRaises(RuntimeError):
            S.scan({}, 20819 * S.DAY, 0)

    def test_chi_chup_sau_nua_dem_mot_lan(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "sol.json"
            f.write_text(json.dumps({"d": 20818}))
            for t, r in ((20819 * S.DAY + 60, 0), (20820 * S.DAY + 60, 1), (20820 * S.DAY + 4 * 3600, 0)):
                b = io.StringIO()
                with mock.patch.object(S, "F", f), mock.patch.object(S.time, "time", lambda: t), contextlib.redirect_stdout(b):
                    S.main("can")
                self.assertEqual(b.getvalue().strip(), f"stake={r}")

    def test_bo_lai_stake(self):
        a = {f"w{i}": 1000.0 + i for i in range(100)}
        b = {w: v * 1.0003 for w, v in a.items()}
        b.update(w0=a["w0"], w1=a["w1"] * 1.0003 + 50, w2=a["w2"] * .5)
        r = C.bolai(a, b)
        self.assertEqual((r["w0"], r["w9"]), (a["w0"], a["w9"]))          # đứng yên, kể cả chỗ không có lãi
        self.assertAlmostEqual(r["w1"] - a["w1"], 50, 3)
        self.assertLess(r["w2"] - a["w2"], -500)

    def test_dua_vao_so_vi(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "cache").mkdir()
            j = C.Job(Path(d) / "cache", seed=False)
            for k in range(5):
                j.stake({"d": 100 + k, "w": {f"w{i}": (1000 + i) * 1.0003 ** k + (k * 20 if i == 1100 else 0) for i in range(1200)}, "k": {"w1199": "san"}})
            j.stake({"d": 104, "w": {"x": 1}, "k": {}})                    # cùng ngày: không ghi đè
            o = j.st["solana"]
            C.settle(o, 1e7, 105)
            self.assertEqual(sorted(o["R"]), ["101", "102", "103", "104"])
            self.assertAlmostEqual(sum(o["R"]["104"]["n"]), 20, 1)
            r = C.chart(o, 1e7, C.INFO["solana"])
            self.assertEqual((r["nb"]["sk"], r["nb"]["e"], len(r["g"][0]["n"])), (1, 1, 4))


if __name__ == "__main__":
    unittest.main()
