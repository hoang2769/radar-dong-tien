import base64, gzip, json, tempfile, threading, time, unittest
from pathlib import Path

import chup as C


class Phep(unittest.TestCase):
    def test_nhan(self):
        self.assertEqual([C.label(x) for x in ("Binance-Cold 2", "UPbit", "Ripple", "Tezos Foundation Baker 1", "chrislarsen", "", None, "Gate.io 2", "Black Hole Address(1)")],
                         ["san", "san", "hd", "hd", "", "", "", "san", "hd"])

    def test_chi_ghi_khi_doi(self):
        o = {}
        C.put(o, 10, {"a": 100, "b": 50})
        C.put(o, 11, {"a": 100, "b": 70})
        self.assertEqual(o["w"], {"a": [10, 100.0], "b": [10, 50.0, 11, 70.0]})
        a, b = C.pair(o, 11)
        self.assertEqual((a, b), ({"a": 100, "b": 50}, {"a": 100, "b": 70}))

    def test_vi_moi_va_vi_roi_danh_sach(self):
        """Ví mới vào chỉ tính phần vượt mức cuối danh sách hôm trước; ví rời danh sách chỉ tính tới mức cuối hôm nay."""
        o = {}
        C.put(o, 10, {"a": 100, "b": 50, "c": 20}, 3)
        C.put(o, 11, {"a": 100, "d": 90, "c": 25}, 3)
        a, b = C.pair(o, 11)
        self.assertEqual((a["d"], b["d"]), (20, 90))
        self.assertEqual((a["b"], b["b"]), (50, 25))
        o = {}
        C.put(o, 10, {"a": 100, "b": 50})
        C.put(o, 11, {"a": 100, "b": 50, "e": 10})
        a, b = C.pair(o, 11)
        self.assertEqual(a["e"], b["e"])                   # nhỏ hơn mức cuối hôm trước: không coi là mua

    def test_nhom_va_khoan_lon(self):
        a = {f"w{i}": 1000 - i for i in range(100)}
        b = {**a, "w0": 1500, "w1": 999 + 40, "w2": 0, "w3": 997 - 10}
        r = C.day(a, b, set(a) - {"w2"}, 200)
        self.assertEqual((r["n"][0], r["x"][0], r["t"], r["bl"]), (30, 500, ["w1", 40], [[500, "w0"]]))
        self.assertIsNone(r["n"][1])                       # chưa đủ 200 ví thì để trống

    def test_thieu_ngay_thi_trong(self):
        W = lambda k: {f"w{i}": 5000 - i + (k if i == 5 else 0) for i in range(1000)}
        o = {}
        for d, k in ((100, 0), (101, 7), (103, 9), (104, 12), (105, 12)):
            C.put(o, d, W(k))
        C.settle(o, 1e9, 106)
        self.assertEqual({d: r["n"][0] for d, r in o["R"].items()}, {"101": 7, "104": 3, "105": 0})
        c = C.chart(o, 1e9, {"s": "x"})
        self.assertEqual((c["d0"], c["g"][0]["n"]), (101, [7, None, None, 3, 0]))
        self.assertEqual(o["D"], [105])                    # chỉ giữ lần chụp cuối để ngày mai trừ
        C.put(o, 106, W(20))
        C.settle(o, 1e9, 107)
        self.assertEqual(o["R"]["106"]["n"][0], 8)

    def test_chua_du_ngay(self):
        o = {}
        C.put(o, 100, {f"w{i}": 5000 - i for i in range(1000)})
        C.settle(o, 1e9, 101)
        self.assertEqual(C.chart(o, 1e9, {}), {"w": [101, 1000]})

    def test_vi_chua_ro_loai_thi_khong_cong(self):
        self.assertEqual((C.kind({"ask": 1, "k": {"a": ""}}, "a"), C.kind({"ask": 1}, "b"), C.kind({}, "b")), ("", "?", ""))


class Nguon(unittest.TestCase):
    def test_xrp_nhay_qua_ngay_dung_yen(self):
        S, n = {100: 5, 300: 8}, []                        # sổ cái đổi: số dư

        def ask(u, q, **k):
            i = q["params"][0]["ledger_index"]
            n.append(i)
            p = max((s for s in S if s <= i), default=None)
            return {"result": {"error": "actNotFound"} if p is None else {"account_data": {"Balance": S[p] * 1e6, "PreviousTxnLgrSeq": p}}}
        old, C.ask = C.ask, ask
        try:
            r = C.Xrp().one("a", {d: d * 50 for d in range(1, 11)})
        finally:
            C.ask = old
        self.assertEqual(r, {1: 0, **{d: 5 for d in range(2, 6)}, **{d: 8 for d in range(6, 11)}})
        self.assertEqual(len(n), 3)

    def test_xrp_vi_da_xoa(self):
        """Chủ xóa ví thì các ngày trước đó vẫn phải có số dư, không phải 0."""
        def ask(u, q, **k):
            i = q["params"][0]["ledger_index"]
            return {"result": {"account_data": {"Balance": (9 if i >= 200 else 4) * 1e6, "PreviousTxnLgrSeq": 200 if i >= 200 else 10}} if i < 330 else {"error": "actNotFound"}}
        old, C.ask = C.ask, ask
        try:
            r = C.Xrp().one("a", {d: d * 50 for d in range(1, 11)})
        finally:
            C.ask = old
        self.assertEqual(r, {**{d: 4 for d in (1, 2, 3)}, **{d: 9 for d in (4, 5, 6)}, **{d: 0 for d in (7, 8, 9, 10)}})

    def test_nhan_hop_dong(self):
        """Hợp đồng và ví sàn có tên được tách khỏi ví riêng, số dư đổi đúng đơn vị."""
        A = {"multiversx": [{"address": "erd1" + "q" * 15 + "zz", "balance": "5" + "0" * 18}, {"address": "erd1abc", "balance": "3" + "0" * 18, "assets": {"name": "Exchange: UPbit"}}, {"address": "erd1rieng", "balance": "2" + "0" * 18}],
             "stx": {"results": [{"address": "SP1.quy", "balance": "7000000"}, {"address": "SP2", "balance": "4000000"}]},
             "rich-list": {"richList": {"entities": [{"identity": "J" + "A" * 55 + "VKHO"}, {"identity": "B" * 60}]}}, "balances/": {"balance": {"balance": "9"}}}
        old, C.ask, C.nghi, n = C.ask, lambda u, *a, **k: next(v for q, v in A.items() if q in u), lambda *a: None, C.nghi
        try:
            r = {}
            for k, f in (("egld", C.egld), ("stx", C.stx), ("qubic", C.qubic)):
                o = {}
                L = f(o, threading.Event())[0]
                r[k] = [(v, C.kind(o, a)) for a, v in L.items()]
        finally:
            C.ask, C.nghi = old, n
        self.assertEqual(r, {"egld": [(5, "hd"), (3, "san"), (2, "")], "stx": [(7, "hd"), (4, "")], "qubic": [(9, "hd"), (9, "")]})

    def test_hong_giua_chung_khong_mat_so_cu(self):
        with tempfile.TemporaryDirectory() as t:
            j = C.Job(Path(t), seed=False)
            j.st["kaspa"] = {"D": [1], "w": {"a": [1, 5]}}

            def f(o):
                o["w"].clear()
                raise ValueError("đứt")
            j.guard("kaspa", f)
            self.assertEqual((j.st["kaspa"]["w"], len(j.err)), ({"a": [1, 5]}, 1))

    def test_solana(self):
        """Đọc danh sách từng trang, dừng giữa chừng rồi đọc tiếp; cộng theo chủ ví; ví mới vào danh sách không bị coi là mua."""
        own = lambda k: C.to58(k.to_bytes(32, "big"))
        X = [(f"t{k}", own(k + 1), 10 ** 6 + k) for k in range(3000)] + [("t0b", own(1), 5 * 10 ** 6), ("rong", own(9999), 0)]
        bal, calls = {a: v for a, _, v in X}, []
        with tempfile.TemporaryDirectory() as t:
            j = C.Job(Path(t), seed=False)
            s = C.Sol(j, "khoa")

            def rpc(u, m, p):
                if m == "getProgramAccountsV2":
                    k = int(p[1].get("paginationKey", 0))
                    calls.append(k)
                    if k == 1000 and len(calls) == 2:
                        j.stop.set()                       # hết giờ lượt chạy
                    A = [{"pubkey": a, "account": {"data": [base64.b64encode(C.un58(w) + v.to_bytes(8, "little")).decode(), "base64"]}} for a, w, v in X[k:k + 1000]]
                    return {"accounts": A, "paginationKey": str(k + 1000) if A else None}
                o = p[1]["dataSlice"]["offset"]
                if o == 36:                                # tổng cung
                    return {"value": [{"data": [base64.b64encode((10 ** 11).to_bytes(8, "little")).decode(), ""], "owner": ""}]}
                return {"value": [{"data": [base64.b64encode(b"\x02" if o == 44 else bal[a].to_bytes(8, "little")).decode(), ""], "owner": "Tokenkeg"} for a in p[0]]}
            s.rpc, s.t = rpc, 0
            i = "jupiter-exchange-solana"
            s.scan(i)
            self.assertNotIn("m", j.st[i])
            self.assertEqual(j.st[i]["sc"]["n"], 2000)
            j.stop.clear()
            s.scan(i)
            o = j.st[i]
            self.assertEqual((o["dec"], o["hn"], calls), (2, 3002, [0, 1000, 2000, 3000, 4000]))
            self.assertNotIn("sc", o)
            self.assertEqual(len({w for _, w in o["m"]}), 1300)
            self.assertIn(["t0b", own(1)], o["m"])
            s.day(i, 100)
            o, w = j.st[i], own(3000)
            self.assertEqual(o["w"][w], [100, (10 ** 6 + 2999) / 100])
            self.assertEqual(o["sup"], 10 ** 9)
            bal["t2999"] += 700
            o["w"].pop(own(2999))                          # coi như ví vừa vào danh sách
            s.day(i, 101)
            a, b = C.pair(j.st[i], 101)
            self.assertAlmostEqual(b[w] - a[w], 7)
            self.assertEqual(sum(abs(b[x] - a[x]) > 1e-6 for x in a), 1)
            self.assertEqual(j.err, [])

    def test_vi_dung_dau_nhieu_coin(self):
        st = {i: {"m": [["t", "chung"], ["t2", i], ["t3", "san"]], "k": {"san": "san", "cu": "nh"}} for i in list(C.SOL)[:C.MANY]}
        C.many(st)
        o = st[list(C.SOL)[0]]
        self.assertEqual(o["k"], {"san": "san", "chung": "nh"})
        self.assertEqual(C.kind(o, "chung"), "nh")

    def test_doc_do_thi_lan_sau_doc_tiep(self):
        """QUBIC bị chặn giữa chừng: số đã hỏi được giữ lại, lần sau không hỏi lại từ đầu."""
        A, n, hong = [f"{'B' * 58}{k:02d}" for k in range(5)], [], [True]

        def ask(u, *a, **k):
            if "rich-list" in u:
                return {"richList": {"entities": [{"identity": x} for x in A] if "page=1&" in u else []}}
            if len(n) == 3 and hong[0]:
                raise OSError("429")
            n.append(u[-60:])
            return {"balance": {"balance": "7"}}
        old, C.ask, C.nghi, ng = C.ask, ask, lambda *a: None, C.nghi
        try:
            with tempfile.TemporaryDirectory() as t:
                j, r = C.Job(Path(t), seed=False), []
                j.guard("qubic-network", lambda o: r.append(C.qubic(o, j.stop)))
                hong[0] = False
                j.guard("qubic-network", lambda o: r.append(C.qubic(o, j.stop)))
                self.assertEqual((n, r[0][0], "tam" in j.st["qubic-network"]), (A, dict.fromkeys(A, 7), False))
        finally:
            C.ask, C.nghi = old, ng

    def test_polkadot(self):
        """Địa chỉ đổi qua lại đúng, kho của mạng bị tách ra, số dư gồm cả phần đang giữ."""
        a = "13UVJyLnbVp9RBZYFwFGyDvVd1y27Tt8tkntv6Q7JVPhFsTB"
        s = {p[0]: p for p in C.PAST}["polkadot"][1]()
        self.assertEqual((s.name(s.pub(a).hex()), s.pub(a)[:4]), (a, b"modl"))
        b = s.name("11" * 32)
        le = lambda v: int(v * 10 ** 10).to_bytes(16, "little").hex()
        s.rpc = lambda m, p: "0xabc" if m == "chain_getFinalizedHead" else [{"changes": [[s.key(x), "0x" + "00" * 16 + le(v) + le(2) + "00" * 32] for x, v in ((a, 5), (b, 3))]}]
        o = {"big": [a, b]}
        self.assertEqual((s.wallets(o), C.kind(o, a), C.kind(o, b)), ({a: 7, b: 5}, "hd", ""))

    def test_khong_doc_lui_khi_thieu_danh_sach_cu(self):
        """Coin có mốc "tu" chỉ đọc từ ngày đó, vì danh sách hôm nay thiếu ví đã bán hết."""
        with tempfile.TemporaryDirectory() as t:
            j, got = C.Job(Path(t), seed=False), []
            hom = int(time.time() // C.DAY)
            j.st["x"] = {"R": {"1": {"n": [1]}}, "tu": hom - 3}
            old, C.past = C.past, lambda o, src, days, stop: got.extend(days)
            try:
                j.olds("x", object, 180)
            finally:
                C.past = old
            self.assertTrue(got and min(got) == hom - 3, got)

    def test_ban_dung_lai_thay_mot_lan(self):
        """Bộ dựng sẵn có số bản cao hơn thì thay ngày cũ đúng một lần; ngày web tự đọc sau đó giữ nguyên."""
        goc = C.Path
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            (p / "chup_seed.json.gz").write_bytes(gzip.compress(json.dumps({"x": {"v": 2, "ex": {"b": [12, 7]}, "R": {"11": "moi", "12": "moi"}}}).encode()))
            (p / "vi_san.json").write_text("[]")
            (p / "chup.json").write_text(json.dumps({"x": {"w": {"a": [12, 5]}, "R": {"10": "cu", "11": "cu", "12": "cu", "13": "web"}}}))
            C.Path = lambda f: p / "chup.py"
            try:
                j = C.Job(p)
                self.assertEqual(j.st["x"], {"w": {"a": [12, 5], "b": [12, 7]}, "v": 2, "R": {"11": "moi", "12": "moi", "13": "web"}})
                j.st["x"]["R"]["12"] = "web"
                (p / "chup.json").write_text(json.dumps(j.st))
                self.assertEqual(C.Job(p).st["x"]["R"]["12"], "web")
            finally:
                C.Path = goc

    def test_duong_cong(self):
        """Ví thường nằm trên đường cong, ví của chương trình thì không."""
        self.assertTrue(C.curve("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"))
        self.assertFalse(C.curve("5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1"))       # Raydium
        self.assertEqual(C.to58(C.un58("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM")), "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM")

    def test_bnb(self):
        with tempfile.TemporaryDirectory() as t:
            c = C.Bsc(Path(t), None, None, None)
            c.th.start()
            o, day = c.st.setdefault("x", {"a": "0x"}), int(time.time() // 86400)
            for d in range(day - 4, day):
                C.exact(o, d, {f"w{i}": 10 ** 6 - i + (d * 100 if i == 3 else 0) for i in range(1000)})
            D, QC = {"x": {}, "e": {1: 1}}, {}
            c.fill({"x": {"c": "binance-smart-chain", "mine": set}, "e": {"c": "ethereum"}}, D, QC, lambda s: None)
            self.assertEqual([D["x"][str(d)][0] for d in range(day - 3, day)], [100] * 3)
            self.assertEqual((QC["x"][1]["w"]["1"]["r"][0][:2], D["e"]), (["w3", 100.0], {1: 1}))
            self.assertTrue(json.loads((Path(t) / "chup_bsc.json").read_text())["x"]["R"])


if __name__ == "__main__":
    unittest.main()
