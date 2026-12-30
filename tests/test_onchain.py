import json, os, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import alerts as A
import onchain as O
import wallets as W

H = 3600


def log(a, b, amount, i=0, tx="0xaa"):
    return {"topics": ["0xddf", O.pad(a), O.pad(b)], "transactionHash": tx, "logIndex": hex(i), "address": "0xT0K".lower(),
            "data": hex(amount), "blockNumber": "0x10"}


class Onchain(unittest.TestCase):
    ex1, ex2, me = "0x" + "1" * 40, "0x" + "2" * 40, "0x" + "3" * 40

    def test_fold_direction_and_internal(self):
        own, info = {O.pad(self.ex1): "A", O.pad(self.ex2): "B"}, {"0xt0k": ("tok", "TOK", 2)}
        r = O.fold([log(self.me, self.ex1, 500, 1), log(self.ex2, self.me, 300, 2), log(self.ex1, self.ex2, 999, 3),
                    log(self.me, self.ex1, 500, 1)], own, info)   # dòng cuối trùng dòng đầu
        self.assertEqual([(x["in"], x["x"], x["ex"], x["w"]) for x in r], [(True, 5, "A", self.me), (False, 3, "B", self.me)])

    def test_summarize_window(self):
        now = 1000 * H
        s = O.summarize({str(now - 2 * H): {"t": [10, 4]}, str(now - 30 * H): {"t": [100, 0]}}, now, {"t": 2}, 24)
        self.assertEqual(s, {"t": [20, 8]})

    def test_multicall_layout(self):
        d = O.encode_calls([(self.me, "70a08231" + "0" * 64)] * 2)
        self.assertTrue(d.startswith("0x82ad56cb") and (len(d) - 10) % 64 == 0)
        w = lambda x: format(x, "064x")
        ok = w(1) + w(64) + w(32) + w(77)
        bad = w(0) + w(64) + w(0)
        self.assertEqual(O.decode_calls("0x" + w(32) + w(2) + w(64) + w(64 + len(ok) // 2) + ok + bad), [77, None])

    def test_max_pain(self):
        self.assertEqual(O.max_pain([(100, "C", 10), (200, "P", 1)]), 100)
        self.assertEqual(O.max_pain([(100, "C", 1), (200, "P", 10)]), 200)

    def test_trace_back_to_sender(self):
        dep, own, info = "0x" + "4" * 40, {O.pad(self.ex1): "A", O.pad(self.ex2): "B"}, {"0xt0k": ("tok", "TOK", 2)}
        rows = O.fold([log(dep, self.ex1, 500)], own, info)
        W.trace(rows, [log(self.me, dep, 500)], own, info)
        self.assertEqual(rows[0]["src"], self.me)
        rows = O.fold([log(dep, self.ex1, 500)], own, info)
        W.trace(rows, [log(self.ex2, dep, 500)], own, info)
        self.assertEqual((rows[0].get("src"), rows[0]["from"]), (None, "B"))
        late = dict(log(self.me, dep, 500), blockNumber="0x99")        # gửi sau khi sàn gom thì không tính
        rows = O.fold([log(dep, self.ex1, 500)], own, info)
        W.trace(rows, [late], own, info)
        self.assertNotIn("src", rows[0])

    def test_book_and_mm(self):
        r = lambda inn, ex, day: {"id": "t", "in": inn, "x": 1e5, "ex": ex, "w": "w", "t": day * 86400, "b": 1}
        book = {}
        W.record(book, [r(k % 2 == 0, "AB"[k % 2], 100) for k in range(12)], {"t": 1})
        s = W.stats(book["w"])
        self.assertEqual((s["i"], s["o"], s["ni"], s["no"], s["t"]), (6e5, 6e5, 6, 6, {"t": 0}))
        self.assertTrue(W.looks_mm(s))
        self.assertFalse(W.looks_mm({**s, "x": ["A"]}))
        self.assertFalse(W.looks_mm({**s, "i": 1e5}))
        self.assertEqual(W.prune(book, 200), {})
        self.assertEqual([W.size(x) for x in (9e5, 1e6, 5e7)], [0, 1, 2])

    def test_notable_scales_with_volume(self):
        self.assertTrue(O.notable("ethereum", 3e5, 1e10))
        self.assertFalse(O.notable("x", 1e5, 1e8))          # 0,1% khối lượng
        self.assertTrue(O.notable("x", 1e5, 5e6))           # 2% khối lượng
        self.assertFalse(O.notable("x", 4e4, 1e5))          # quá nhỏ
        self.assertFalse(O.notable("x", 1e5, None))
        self.assertFalse(O.notable("tether", 1e6, 1e6))

    def test_hung_host_is_skipped(self):
        import collect as C
        n = [0]
        def slow(*a, **k):
            n[0] += 1
            raise TimeoutError("treo")
        keep, sleep, C.urllib.request.urlopen, C.time.sleep = C.urllib.request.urlopen, C.time.sleep, slow, lambda s: None
        try:
            for _ in range(3):
                self.assertRaises(TimeoutError, C.get, "https://treo.test/x")
        finally:
            C.urllib.request.urlopen, C.time.sleep = keep, sleep
            C.HUNG.clear()
        self.assertEqual(n[0], 2)

    def test_supply_unlocks(self):
        import supply as U, calendar
        d0 = calendar.timegm((2026, 1, 1, 0, 0, 0)) // 86400
        s, v = [], 1000.0
        for d in range(d0, d0 + 330):
            if time.gmtime(d * 86400).tm_mday == 14:
                v += 10
            s.append([d, v])
        k = U.steps(s)
        self.assertEqual(len(k), 11)
        day, amt, n = U.upcoming(k, s[-1][0])[0]
        self.assertEqual((time.strftime("%d/%m", time.gmtime(day * 86400)), round(amt), n), ("14/12", 10, 11))
        bt = U.backtest([s])
        self.assertEqual((bt["n"], bt["err"]), (bt["hit"], 0))
        # Mở khóa mỗi 14 ngày: kỳ kế tiếp phải cách đúng 14 ngày, không trôi theo tháng
        w = [[d, 1000.0 + 5 * ((d - d0) // 14)] for d in range(d0, d0 + 200)]
        last = U.steps(w)[-1][0]
        self.assertEqual([x[0] for x in U.upcoming(U.steps(w), w[-1][0])], [last + 14, last + 28])
        # Số nhảy lên rồi về lại là nhiễu; nhảy một lần thì không dự kiến
        self.assertEqual(U.steps([[1, 100], [2, 110], [3, 100]]), [])
        self.assertEqual(U.upcoming(U.steps([[1, 100], [2, 110], [9, 110]]), 9), [])

    def test_unlock_alert_once(self):
        now = time.time()
        r = {"tokens": [{"id": "a", "s": "AAA", "p": 1, "mc": 1e8, "st": "x"}]}
        oc = {"unlock": {"t": {"a": {"n": [[int(now // 86400) + 1, 2e6, 5]]}}}}
        e = A.events(r, oc, set(), {}, now)
        self.assertIn("2,0% lượng lưu hành", e[0][1])
        self.assertEqual(A.pick(e, {e[0][0]: now - 86400}, now), [])

    def lab_run(self, n, coins=20):
        """Dữ liệu ngẫu nhiên cố định, chạy phòng thử tới nến thứ n."""
        import lab as L, random
        g, D, t0 = random.Random(7), {}, 1767225600000        # 1/1/2026 UTC
        for c in L.COINS[:coins]:
            p, B = 100.0, []
            for i in range(900):
                o, p = p, p * (1 + g.gauss(0, .02))
                B.append([t0 + i * L.H4, o, max(o, p) * 1.004, min(o, p) * .996, p, 1])
            D[c] = B
        I = {c: L.indicators(B[:n], {b[0]: .0001 for b in B}) for c, B in D.items()}
        st = L.fresh()
        for i in range(L.WARM, n):
            L.step(st, I, {c: i for c in I}, t0 + i * L.H4, {}, 1)
        return L, st

    def test_lab_accounting(self):
        L, st = self.lab_run(900)
        self.assertGreater(len(st["trades"]), 50)
        for k in L.ORDER:                                     # vốn = vốn đầu + tổng lãi lỗ từng lệnh
            self.assertAlmostEqual(st["s"][k]["eq"], L.START + sum(x["p"] for x in st["trades"] if x["k"] == k), delta=2)
        for x in st["trades"]:
            if x["end"] == "Cắt lỗ" and "src" not in x:       # chạm cắt lỗ thì mất ít nhất 1R, cộng phí
                self.assertLess(x["R"], -.9)
            self.assertLess(x["t"], x["t1"])
        r = L.report(st | {"live": 0}, 0)
        self.assertEqual(r["s"]["rand"]["v"], "ctrl")

    def test_lab_no_lookahead(self):
        """Biết thêm tương lai không được làm đổi lệnh đã ghi."""
        L, a = self.lab_run(700)
        _, b = self.lab_run(900)
        self.assertEqual(a["trades"], b["trades"][:len(a["trades"])])

    def test_lab_verdict(self):
        import lab as L
        g, z = {"n": 50, "R": .2}, {"n": 0}
        v = lambda b, lv, old: L.verdict("break", b, [g, g], lv, 0, old)
        self.assertEqual(v(g, z, {"n": 500, "R": .3, "ci": .2}), "hope")
        self.assertEqual(v(g, z, {"n": 500, "R": .1, "ci": .2}), "watch")      # lãi chưa vượt sai số
        self.assertEqual(v(g, z, {"n": 500, "R": -.1, "ci": .2}), "drop")
        self.assertEqual(v(g, z, None), "watch")                               # chưa thử được trên giai đoạn cũ
        self.assertEqual(v(g, {"n": 25, "R": .1}, {"n": 500, "R": .3, "ci": .2}), "ok")

    def test_lab_costs(self):
        import lab as L
        st = L.fresh()
        L.enter(st, "break", "BTC", 10 * L.H4, 100.0, (1, 90.0, None, None, "x"), "up", 1)
        p = st["s"]["break"]["pos"][0]
        self.assertAlmostEqual(p["r"], 100, delta=.5)                    # mất 1% vốn nếu chạm cắt lỗ
        L.close(st, "break", p, 11 * L.H4, 100.0, "thử")
        cost = p["q"] * 100 * 2 * (L.FEE + L.SLIP["BTC"])
        self.assertAlmostEqual(st["trades"][0]["p"], -cost, delta=.02)   # giá đứng yên thì lỗ đúng phí và trượt giá

    def test_lab_half_and_upgrade(self):
        import lab as L
        st = L.fresh()
        L.enter(st, "swing", "BTC", 10 * L.H4, 100.0, (1, 90.0, None, None, "x"), "up", 1)
        p = st["s"]["swing"]["pos"][0]
        q, e = p["q"], p["e"]
        L.half(p, 110.0)
        L.close(st, "swing", p, 40 * L.H4, 120.0, "thử")
        s = 1 - L.SLIP["BTC"]
        want = q / 2 * (110 * s - e) + q / 2 * (120 * s - e) - L.FEE * (q * e + q / 2 * (110 + 120) * s)
        self.assertAlmostEqual(st["trades"][0]["p"], want, delta=.02)
        # Sổ cũ có 10 cách: nâng cấp giữ nguyên lệnh cũ, thêm đủ cách mới
        seed, old = L.fresh(), L.fresh()
        seed["curve"], old["curve"] = {"1": list(range(len(L.ORDER)))}, {"1": [5] * 10, "2": [6] * 10}
        old["s"] = {k: old["s"][k] for k in L.ORDER[:10]}
        old["days"] = [{"d": 1, "p": [1.0] * 10}]
        L.upgrade(old, seed)
        self.assertEqual(old["curve"], {"1": [5] * 10 + list(range(10, len(L.ORDER))), "2": [6] * 10 + list(range(10, len(L.ORDER)))})
        self.assertEqual([len(old["days"][0]["p"]), list(old["s"])], [len(L.ORDER), L.ORDER])

    def test_liq_bins(self):
        """Long cháy phía dưới, short cháy phía trên; số nằm sai phía bị bỏ nhưng vẫn tính vào tổng."""
        import onchain as O
        r = O.liq_bins([["BTC", 2, 90.0], ["BTC", 1, 90.2], ["BTC", -3, 110.5], ["BTC", 5, 120.0], ["BTC", -1, None], ["XX", 1, 5.0]],
                       {"BTC": (100.0, 5e6, 40)})
        self.assertEqual(list(r), ["BTC"])
        b = r["BTC"]
        self.assertEqual((b["l"], b["s"], b["n"]), (800, 400, 5))
        self.assertEqual(b["b"], {-10: round(2 * 90 + 90.2), 10: round(3 * 110.5)})

    def test_hl_hist(self):
        """Sổ long short: mở, đóng, đảo chiều; ví chỉ có ở một lần đọc thì bỏ; cách quá lâu hoặc sang ngày mới thì không cộng sai."""
        import onchain as O
        mark = {"BTC": (100.0, 5e6, 40)}
        a, b = {"x": {"BTC": 2}, "y": {"BTC": -5}, "z": {"BTC": 9}}, {"x": {"BTC": -3}, "y": {"BTC": -4}, "moi": {"BTC": 50}}
        self.assertEqual(O.hl_moves(a, b, mark), {"BTC": [0, 200, 300, 100]})
        self.assertEqual(O.hl_moves({"x": {"BTC": 1}}, {"x": {}}, mark), {"BTC": [0, 100, 0, 0]})
        B, d = {"BTC": {"l": 2e6, "s": 1e6}}, 20000 * 86400
        st = O.hl_hist({}, d + 100, a, B, mark)
        self.assertEqual(st["d"]["20000"]["BTC"], [2e6, 1e6, 2, 1, 0, 0, 0, 0])
        st = O.hl_hist(json.loads(json.dumps(st)), d + 3700, b, B, mark)
        self.assertEqual(st["d"]["20000"]["BTC"][2:], [1, 2, 0, 200, 300, 100])
        st = O.hl_hist(st, d + 7300, a, B, mark)
        self.assertEqual(st["d"]["20000"]["BTC"][4:], [200, 200, 400, 400])
        st = O.hl_hist(st, d + 86400 + 7300, b, B, mark)
        self.assertEqual((st["d"]["20001"]["BTC"][4:], len(st["d"]), st["t0"]), ([0, 0, 0, 0], 2, d + 100))

    def test_wallets_are_unique(self):
        L = [a for v in json.loads((O.ROOT / "exchange_wallets.json").read_text("utf-8")).values() for a in v]
        self.assertEqual(len(L), len(set(L)))
        self.assertTrue(all(len(a) == 42 and a == a.lower() for a in L))


def sample():
    r = {"tokens": [{"id": "bitcoin", "s": "BTC", "st": "Tăng", "d1": 1.0}, {"id": "chainlink", "s": "LINK", "st": "Giảm", "d1": -9.0}]}
    o = {"flow": {"whales": [[int(time.time()) - 60, "chainlink", 1, 6e6, "Binance", "0xw", "0xt"], [int(time.time()) - 60, "tether", 1, 6e6, "OKX", "0xw", "0xs"]],
                  "t": {"chainlink": {"res": 1e8, "i": 9e6, "o": 1e6}, "tether": {"res": 1e9, "i": 1, "o": 0}}}}
    return r, o


class Chains(unittest.TestCase):
    def test_net_and_reset(self):
        import chains as C
        now, S = 1e6 * 1.0, []
        for h, x in enumerate([100, 110, 104, 50, 52]):         # quãng 104 -> 50 là sàn đổi ví
            S = C.add(S, now + h * 3600, {"a": "k"}, {"a": x})
        i, o, cov = C.net(S, "a", now + 4 * 3600, 24)
        self.assertEqual((i, o, cov), (12, 6, 4))
        S = C.add(S, now + 5 * 3600, {"a": "khac"}, {"a": 900})  # đổi danh sách ví: không so với số cũ
        self.assertEqual(C.net(S, "a", now + 5 * 3600, 24), (0, 0, 0))

    def test_flows(self):
        import chains as C, tempfile
        from pathlib import Path
        T = [{"id": "a", "p": 1, "mc": 1000}, {"id": "b", "p": 1, "mc": 1000}, {"id": "c", "p": 1, "mc": 1e6}]
        A = lambda n: "0x" + str(n) * 40
        plat = {"a": {"base": A(1)}, "b": {"base": A(2), "arbitrum-one": A(3)}, "c": {"base": A(4)}}
        dead = set()

        def post(url, body):
            if any(d in url for d in dead):
                raise OSError("hỏng")
            return {"result": body["params"][0]["data"]}
        dec = lambda calls: [0 if d == "313ce567" else 100 for _, d in calls]
        with tempfile.TemporaryDirectory() as d:
            run = lambda w: C.flows(T, plat, set(), [A(8), A(9)], post, lambda b: b, dec, "m", Path(d), w, lambda s: 0)
            r = run([])
            self.assertEqual({k: (x["sh"], x["ch"]) for k, x in r.items()}, {"a": (20, "Base"), "b": (40, "Base")})   # c quá ít trên sàn
            dead.add("arbitrum")
            w = []
            self.assertEqual(set(run(w)), {"a"})                # một chain hỏng: token nằm ở đó không bị tính là rút
            self.assertEqual(len(w), 1)


class Alerts(unittest.TestCase):
    def test_events(self):
        r, o = sample()
        k = [x[0] for x in A.events(r, o, {"LINK"}, {"chainlink": "Tăng"}, time.time() - 600)]
        self.assertEqual(k, ["w0xtchainlink", "fchainlinkTrue", "pchainlinkFalse", "schainlinkGiảm"])   # USDT 6 triệu chưa đủ lớn
        a = "0x" + "a" * 40
        o["flow"]["whales"] = [[int(time.time()), "chainlink", 1, 3e5, "Binance", "0xdep", "0xt", a, ""]]
        o["flow"]["wal"] = {a: {"n": "Quỹ X", "k": "fund", "b": 1, "z": 0}}
        ev = lambda w: [x for k, x in A.events(r, o, w, {}, 0) if k[0] == "w"]
        self.assertEqual(ev(set()), [])                       # quỹ nhưng dưới 1 triệu
        self.assertIn("Quỹ X", ev({a.upper()})[0])            # ví được theo dõi
        o["flow"]["whales"] = []
        self.assertEqual(A.events(r, o, set(), {}, time.time())[0][0], "fchainlinkTrue")

    def test_cooldown(self):
        self.assertEqual(A.pick([("a", 1), ("b", 2)], {"a": 1e6}, 1e6 + 100), [("b", 2)])
        self.assertEqual(len(A.pick([("a", 1)], {"a": 1e6}, 1e6 + A.COOL + 1)), 1)

    def test_no_token_does_nothing(self):
        with mock.patch.dict(os.environ, {"TELEGRAM_TOKEN": ""}):
            self.assertEqual(A.main(), 0)

    def test_send(self):
        got = []

        class S(BaseHTTPRequestHandler):
            def do_POST(self):
                b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got.append((self.path, b))
                res = [{"message": {"chat": {"id": -5, "type": "group"}}}, {"message": {"chat": {"id": 42, "type": "private"}}}] if "getUpdates" in self.path else {}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "result": res}).encode())

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), S)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "web/data").mkdir(parents=True)
            r, o = sample()
            (d / "web/data/radar.json").write_text(json.dumps(r))
            (d / "web/data/onchain.json").write_text(json.dumps(o))
            env = {"TELEGRAM_TOKEN": "x", "TELEGRAM_CHAT": "", "WATCH": "link btc", "TELEGRAM_API": f"http://127.0.0.1:{srv.server_port}"}
            with mock.patch.dict(os.environ, env), mock.patch.object(A, "ROOT", d), mock.patch.object(A, "STATE", d / "cache/a.json"):
                self.assertEqual(A.main(), 0)
                n = len(got)
                self.assertEqual([p.split("/")[-1] for p, _ in got], ["getUpdates", "sendMessage", "sendMessage"])
                self.assertEqual(got[1][1]["chat_id"], 42)
                self.assertIn("LINK", got[2][1]["text"])
                self.assertIn("Đang theo dõi: BTC", got[1][1]["text"])
                self.assertEqual(A.main(), 0)          # chạy lại ngay: không gửi trùng việc đã báo
                self.assertFalse([b for p, b in got[n:] if "🐋" in b.get("text", "")])
        srv.shutdown()


if __name__ == "__main__":
    unittest.main()
