import unittest

import rank as R


class T(unittest.TestCase):
    def test_split_counts_seller_and_buyer(self):
        a = {f"w{i}": 1000 - i for i in range(100)}
        b = dict(a, w0=0, w99=5000)                        # một ví bán sạch, một ví mua vào: cả hai phải có mặt
        g, top = R.split(a, b, set(a))
        self.assertEqual(g[0], sum(b.values()) - sum(a.values()))
        self.assertEqual(top, ["w99", 5000 - 901])
        self.assertEqual(g[0], g[5] + g[6] + g[7])         # ba nhóm nhỏ cộng lại đúng bằng nhóm 1–100
        self.assertIsNone(g[1])                            # chưa có danh sách dài thì không bịa ra nhóm 101–200

    def test_split_skips_exchange(self):
        a = {f"w{i}": 1000 - i for i in range(100)}
        g, _ = R.split(a, dict(a, w0=9000, w1=998), set(a) - {"w0"})
        self.assertEqual(g[0], -1)

    def test_thousand(self):
        a = {f"w{i}": 5000 - i for i in range(1000)}
        g, _ = R.split(a, {k: v + 1 for k, v in a.items()}, set(a))
        self.assertEqual(g[:5], [100, 100, 100, 200, 500])

    def test_end_block(self):
        times, t = [], 0
        for i in range(5000):
            t += 12 if i % 97 else 36                      # có chỗ mất khối
            times.append(t)
        get = lambda n: times[n] if 0 <= n < len(times) else None
        for ts in (times[1234], times[1234] + 1, 30001):
            for guess in (0, 2500, 4999):
                n = R.end_block(ts, get, guess, 12)
                self.assertTrue(times[n] < ts <= times[n + 1])

    def test_chart_needs_hundred(self):
        for n, ok in ((20, False), (100, True)):
            a = {f"w{i}": 10 ** 6 - i for i in range(n)}
            g, top = R.split(a, dict(a, w3=2 * 10 ** 6), set(a))
            c = R.chart({str(d): [*g, top] for d in range(1, 9)}, a, {x: ("lon",) for x in a}, 10 ** 9, 0, 9)
            self.assertEqual(bool(c), ok)

    def test_merge(self):
        st = {"t": {"x": {"a": "0", "k": 100, "d": {"9": 1}}, "y": {"a": "0", "k": 1000, "d": {"9": 1}}}, "b": {}}
        R.merge(st, {"t": {i: {"a": "0", "k": 100, "d": {"7": 2, "8": 2}} for i in "xyz"}, "b": {"e": {"7": 1}}}, 0)
        self.assertEqual([len(st["t"][i]["d"]) for i in "xyz"], [3, 1, 2])   # y có danh sách dài hơn nên giữ nguyên

    def test_plan_newest_first(self):
        w = [""] * 1000
        T = {i: {"w": w, "d": {}} for i in "abc"} | {"d": {"w": w, "d": {str(d): 0 for d in range(1, 999)}}}
        L = list(R.plan(T, 1000))                          # d chỉ thiếu ngày 999: làm trước, không gộp với coin thiếu nhiều
        self.assertEqual(L[:3], [(["d"], 7), (["a", "b"], 7), (["c"], 7)])
        H = [h for _, h in L]
        self.assertEqual((H, set(H)), (sorted(H), {7, 30, 90, 180}))

    def test_need(self):
        self.assertEqual(R.need({"9": 1, "7": 0}, 10, 4), [8, 6])


class Clusters(unittest.TestCase):
    def test_find(self):
        a = {f"w{i}": 1e6 for i in range(20)}
        b = dict(a, w0=1e6 + 5000, w1=1e6 + 5010, w2=1e6 + 5020, w3=1e6 + 90, w4=1e6 - 700, w5=1e6 - 701)
        r = R.clusters(a, b, set(a))
        self.assertEqual(len(r), 1)                        # hai ví cùng giảm thì chưa phải cụm
        self.assertEqual(r[0][:2], [3, 15030.0])
        self.assertEqual(set(r[0][2]), {"w0", "w1", "w2"})
        self.assertEqual(R.clusters(a, b, set(a) - {"w1"}), [])   # ví sàn, hợp đồng không được tính
        s = R.clusters(b, a, set(a))
        self.assertEqual(s[0][:2], [3, -15030.0])

    def test_random(self):
        """Ví đổi ngẫu nhiên thì gần như không được ra cụm nào."""
        import random
        g, n = random.Random(7), 0
        for _ in range(60):
            a = {f"w{i}": 1e6 for i in range(1000)}
            b = {k: v + (g.choice((1, -1)) * 10 ** g.uniform(4, 6) if g.random() < .3 else 0) for k, v in a.items()}
            n += len(R.clusters(a, b, set(a)))
        self.assertLess(n, 12)

    def test_movers(self):
        a = {"a": 100, "b": 90, "c": 80, "d": 1, "e": None}
        b = {"a": 100, "b": 10, "c": 95, "d": 85, "e": 5}
        r = R.movers(a, b, {"b", "c", "d", "e"}, 3)
        self.assertEqual(r["r"], [["d", 84.0, 0, 3], ["c", 15.0, 3, 2], ["b", -80.0, 2, 0]])
        self.assertEqual(r["n"], [2, 1, 1, 0, 1, 1])       # c lên hạng, d mới vào, b rời top
        self.assertEqual(r["s"], [99.0, -80.0])
        self.assertEqual(R.moved({"d": 5, "k": 3, "w": {"1": r}}, 1)["w"]["1"]["s"], [9.9, -8.0])

    def test_packs(self):
        self.assertEqual(R.packs({"3": [[3, 5e18, ["x"]]], "2": 0, "1": []}, 18), [[1, []], [3, [[3, 5.0, ["x"]]]]])


if __name__ == "__main__":
    unittest.main()
