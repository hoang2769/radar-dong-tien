import json
import tempfile
import threading
import unittest
from pathlib import Path
import near as N

T = N.START + 60


class Near(unittest.TestCase):
    def test_flow_ignores_staking_reward(self):
        # gửi 100 vào bể: số dư giảm 100, tiền gửi cộng lại 100, ròng 0
        self.assertEqual(N.flows({T - 9: 500, T - 2: 400}, [((T - 2) * N.DAY + 5, "DEPOSIT_AND_STAKE", 100)], T - 3, T), {})
        self.assertEqual(N.flows({T - 9: 500, T - 1: 650}, [], T - 3, T), {T - 1: 150})
        self.assertEqual(N.flows({T - 9: 500, T - 1: 700}, [((T - 1) * N.DAY, "WITHDRAW_ALL", 200)], T - 3, T), {})

    def test_first_row_is_not_a_buy(self):
        self.assertEqual(N.flows({T - 1: 900}, [], T - 3, T), {})

    def test_reader_retries_and_pages(self):
        seen = []

        def call(u, b=None):
            seen.append(u)
            if len(seen) == 1:
                raise N.urllib.error.HTTPError(u, 429, "", {}, None)
            if "balance" in u:
                n = int(u.split("=")[-1])
                return {"data": [{"date": str(N.date.fromordinal(N.E0.toordinal() + T - i)), "amount": str((1000 - 5 * i) * 10 ** 24), "amount_staked": "0"} for i in range(n)]}
            old = "next" in u
            return {"data": [{"block_timestamp": str((T - (40 if old else 1)) * N.DAY * 10 ** 9), "type": "STAKE", "amount": "1"}], "meta": {"next_page": None if old else "x"}}
        r = N.Reader(threading.Event(), call, 0, 0).wallet("a", T - 30, T)
        self.assertEqual((len(r), set(r.values())), (31, {5.0}))
        self.assertEqual(sum("limit=100" in u for u in seen), 1)
        self.assertTrue(seen[-1].endswith("&next=x"))

    def state(self, late=0):
        W = [[f"w{i}", 1000 - i] for i in range(200)]
        return {"l": {"t": T, "w": W}, "f": {a: {"t": T - 1 - (i < late), "d": {str(T - 1): 10, **({str(T - 3): 6000} if i == 0 else {})}} for i, (a, _) in enumerate(W)}}

    def test_chart_groups_and_large_moves(self):
        r = N.chart(self.state(), 1e7, T)
        self.assertEqual([g["n"][-1] for g in r["g"]], [1000, 1000])
        self.assertEqual((r["g"][0]["x"][-3], r["g"][0]["n"][-3]), (6000, 0))
        self.assertEqual(r["bl"], [[T - 3, 6000, "w0"]])
        self.assertEqual((r["stk"][0], len(r["t"]), len(r["g"][0]["n"])), (200, 60, 60))

    def test_lower_groups_wait_for_their_wallets(self):
        s = self.state()
        s["l"]["w"] += [[f"v{i}", 500 - i] for i in range(800)]
        self.assertEqual([g["k"] for g in N.chart(s, 1e7, T)["g"]], [[1, 100], [101, 200]])       # chưa đọc ví nào của nhóm sau
        s["f"].update({f"v{i}": {"t": T - 1 - (i < 60), "d": {str(T - 1): 1, str(T - 2): 2}} for i in range(300)})
        r = N.chart(s, 1e7, T)
        self.assertEqual([g["k"] for g in r["g"]], [[1, 100], [101, 200], [201, 500]])
        self.assertEqual((r["g"][2]["n"][-2:], r["g"][0]["n"][-1]), ([600, None], 1000))           # ngày cuối mới có 80% số ví
        self.assertEqual(r["stk"][0], 500)

    def test_unfinished_day_is_hidden(self):
        self.assertEqual(len(N.chart(self.state(11), 1e7, T)["g"][0]["n"]), 59)
        self.assertEqual(len(N.chart(self.state(9), 1e7, T)["g"][0]["n"]), 60)
        self.assertEqual(N.chart({"l": {"t": T, "w": []}, "f": {}}, 1e7, T), {})

    def test_core_wallets_are_read_before_the_list(self):
        seen, old = [], (N.stakers, N.Reader)
        try:
            N.stakers = lambda stop, part: seen.append("list") or [[f"{'w' if i < 200 else 'v'}{i}", 2000 - i] for i in range(1000)]
            N.Reader = type("R", (), {"__init__": lambda s, stop: None, "wallet": lambda s, a, lo, hi: seen.append(a[0]) or {}})
            with tempfile.TemporaryDirectory() as d:
                j = N.Job(Path(d), seed=False)
                j.st = {"l": {"t": 0, "w": [[f"w{i}", 1000 - i] for i in range(200)]}, "f": {}}
                j.run()
        finally:
            N.stakers, N.Reader = old
        self.assertEqual(seen, ["w"] * 200 + ["list"] + ["v"] * 800)
        self.assertEqual(len(j.st["f"]), 1000)

    def test_list_resumes_and_skips_pools_without_a_list(self):
        import base64
        stop, asked, part, old = threading.Event(), [], {}, N.TOP
        V = [f"p{i}" for i in range(60)]

        def call(u, b):
            q = b["params"]
            if b["method"] == "validators":
                return {"result": {"current_validators": [{"account_id": v} for v in V]}}
            p, x = q["account_id"], json.loads(base64.b64decode(q["args_base64"]))
            asked.append(p)
            if len(asked) == 41:
                stop.set()
            if q["method_name"] == "get_number_of_accounts":
                return {"result": {"result": list(b"600")}}
            if p == "p3":
                return {"result": {"error": "MethodResolveError(MethodNotFound)"}}
            i = x["from_index"]
            return {"result": {"result": list(json.dumps([{"account_id": f"a{k}", "staked_balance": str((1000 - k) * 10 ** 24), "unstaked_balance": "0"} for k in range(i, min(600, i + 500))]).encode())}}
        N.TOP = 200
        try:
            with self.assertRaises(InterruptedError):
                N.stakers(stop, call, part, 0, 0)
            done = len(part["d"])
            self.assertTrue(5 < done < 20)
            stop.clear()
            first = set(part["d"])
            n = len(asked)
            L = N.stakers(stop, call, part, 0, 0)
            self.assertFalse(first & set(asked[n:]))                      # bể đã xong không hỏi lại
            self.assertEqual((L[0], len(L)), (["a0", 59000], 200))        # 59 bể có danh sách, bể p3 bỏ qua
        finally:
            N.TOP = old

    def test_finish_writes_and_keeps_other_data(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "gom").mkdir()
            (d / "gom" / "near.json").write_text('{"x":[[1,2]]}')
            (d / "gom.json").write_text('{"h":{"chainlink":[0,1,0,180]},"t":{}}')
            j = N.Job(d, seed=False)
            j.st, j.run = self.state(), lambda: None
            j.th = threading.Thread(target=j.run)
            j.start().finish(1e7, d, lambda s: None)
            g = json.loads((d / "gom" / "near.json").read_text())
            h = json.loads((d / "gom.json").read_text())["h"]
            self.assertEqual((g["x"], "r" in g, h["near"][3] > 5, h["chainlink"][3]), ([[1, 2]], True, True, 180))


if __name__ == "__main__":
    unittest.main()
