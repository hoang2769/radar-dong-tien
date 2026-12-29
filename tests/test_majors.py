import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import majors as M


class MajorsTest(unittest.TestCase):
    def test_ranks_never_look_ahead(self):
        a = [1, 2, 3, 4, 5, 0]
        self.assertEqual(M.ranks(a, 4, 2), [None, 100, 100, 100, 100, 0])
        self.assertEqual(M.ranks(a, 4, 2)[:4], M.ranks(a[:4], 4, 2))

    def test_after_groups_episodes(self):
        s = [10, 10, 50, 50, 50, 10, 50, 50]
        r = M.after(s, [1, 1, 2, 2, 2, 4, 2, 1], 0, 20, 1, 2)
        self.assertEqual((r["n"], r["ep"], r["med"], r["win"]), (3, 2, 0, 33))
        self.assertIsNone(M.after(s, [1] * 8, 90, 100, 1, 2))

    def test_table_starts_in_2018(self):
        t = M.table([10] * 4, [1, 100, 1, 2], 1, 1, ["2012-01-01", "2017-12-31", "2018-01-07", "2018-01-14"])
        self.assertEqual(t["all"]["n"], 1)
        self.assertEqual(t["b"][0]["med"], 100)

    def test_trend_sign(self):
        up, dn = [100 * 1.01 ** i for i in range(60)], [100 * .99 ** i for i in range(60)]
        self.assertGreater(M.trend(up, 4, 20)[-1], .9)
        self.assertLess(M.trend(dn, 4, 20)[-1], .1)
        self.assertEqual(M.trend([5] * 60, 4, 20)[-1], .5)

    def test_bitview_refuses_mismatched_days(self):
        def get(u, n):
            L = u.split("/series/")[1].split("/")[0].split(",")
            return {"columns": ["date", *L], "rows": [["2026-01-0" + ("2" if "e" in L else "1"), *range(len(L))]]}
        self.assertEqual(M.bitview(get, ["a", "b"], "day1", "x")[1], {"a": [0], "b": [1]})
        with self.assertRaises(RuntimeError):
            M.bitview(get, list("abcde"), "day1", "x")

    def test_failed_source_keeps_last_numbers(self):
        def get(*a):
            raise OSError("mất mạng")
        old = M.solnet
        M.solnet = get
        try:
            with tempfile.TemporaryDirectory() as d:
                d, w = Path(d), []
                (d / "majors.json").write_text(json.dumps({"at": {"sol": 1}, "sol": {"now": 5, "wp": [1]}}))
                M.update(get, d, d, w, lambda *_: None)
                r = json.loads((d / "majors.json").read_text())
        finally:
            M.solnet = old
        self.assertEqual((r["sol"]["now"], r["at"], len(w)), (5, {"sol": 1}, 1))

    def test_ages(self):
        X = {f"age_{a}_{k}": [1, None] for _, L in M.AGE for a in L for k in ("supply", "realized_price")} | {"age_1m_to_2m_supply": [3], "age_1m_to_2m_realized_price": [5]}
        r = M.ages(X)
        self.assertEqual((len(r), r[0], r[3]), (12, ["Dưới 1 ngày", 1, 1], ["1–3 tháng", 4, 4]))

    def test_ahead(self):
        up = [100 * 1.01 ** i for i in range(300)]         # tăng đều 1% mỗi ngày: luôn chạm +15% trước
        r = M.ahead(up, up)
        self.assertEqual((r["tr"], r["mv"], r["both"]["u"], r["both"]["ep"], r["both"]["n"]), (1, 0, 100, 1, 220))
        r = M.ahead([100.0] * 200 + [100, 90, 84], [100.0] * 203)
        self.assertEqual((r["tr"], r["all"]["d"] + r["all"]["f"], r["all"]["u"]), (0, 100, 0))


if __name__ == "__main__":
    unittest.main()
