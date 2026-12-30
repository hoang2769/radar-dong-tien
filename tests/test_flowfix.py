"""Nạp rút không bị cộng hai lần, và một ví gom không được tính như nhiều ví gom."""
import json, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import onchain as O
import view as V

BAN, PEPE = "0x" + "b1" * 20, "0x" + "c2" * 20
ME = "0x" + "77" * 20
EX = next(iter(next(iter(json.loads((O.ROOT / "exchange_wallets.json").read_text("utf-8")).values()))))


def token(i, p=3.0):
    return {"id": i, "s": i.upper(), "p": p, "mc": 1e7, "vol": 1e7}


class Chain:
    """Node giả: một lệnh rút 200.000 token ở khối `at`. Mỗi khối thật 12,1 giây nên giờ ước tính lệch dần, như trên mạng thật."""
    def __init__(self, at):
        self.head, self.logs = 1_000_000, [(at, BAN, EX, ME, 200_000)]

    def rpc(self, m, p):
        if m == "eth_getBlockByNumber":
            return {"number": hex(self.head), "timestamp": hex(int(1.7e9 + (self.head - 1_000_000) * 12.1))}
        if m == "eth_getTransactionCount":
            return "0x1"
        a, b, tp = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16), p[0]["topics"]
        ok = lambda t, x: t is None or O.pad(x) in t
        return [{"address": c, "topics": [O.TRANSFER, O.pad(f), O.pad(t)], "data": hex(x * 10 ** 18), "blockNumber": hex(n), "transactionHash": "0xt", "logIndex": "0x1"}
                for n, c, f, t, x in self.logs if a <= n <= b and c in [z.lower() for z in p[0]["address"]] and ok(tp[1], f) and (len(tp) < 3 or ok(tp[2], t))]

    def multicall(self, calls, *a):
        return [18 if d == "313ce567" else 10 ** 25 if d == "18160ddd" else 10 ** 22 for _, d in calls]


class Flow(unittest.TestCase):
    def run_once(self, ch, d, tokens):
        plat = {"ban": {"ethereum": BAN}, "pepe": {"ethereum": PEPE}}
        with mock.patch.multiple(O, rpc=ch.rpc, multicall=ch.multicall, is_contract=lambda L: [0] * len(L)), mock.patch.object(O.C, "flows", lambda *a: {}):
            return O.exchange_flows(tokens, plat, Path(d), [], lambda *a: None)

    def test_token_that_flickers_is_not_counted_twice(self):
        both, one = [token("ban"), token("pepe")], [token("pepe")]
        with tempfile.TemporaryDirectory() as d:
            ch = Chain(999_000)
            self.assertEqual(self.run_once(ch, d, both)["t"]["ban"]["o7"], 600_000)
            for tk in (one, both, one, both):                    # rớt khỏi danh sách rồi quay lại
                ch.head += 150
                r = self.run_once(ch, d, tk)
            self.assertEqual(r["t"]["ban"]["o7"], 600_000)
            self.assertEqual(sum(w[1] == "ban" for w in r["whales"]), 1)
            self.assertEqual([b[2] for b in r["buyers"]], [600_000])
            self.assertEqual(r["t"]["ban"]["w1"], [100, ME])

    def test_old_double_count_is_repaired(self):
        with tempfile.TemporaryDirectory() as d:
            ch = Chain(999_000)
            self.run_once(ch, d, [token("ban"), token("pepe")])
            f = Path(d) / "exflow.json"
            st = json.loads(f.read_text())                       # sổ do bản cũ ghi: lệnh bị đọc hai lần
            del st["upto"], st["since"]
            st["whales"].append([st["whales"][0][0] - 96, *st["whales"][0][1:]])
            for h in st["hours"].values():
                h["ban"][1] *= 2
            f.write_text(json.dumps(st))
            ch.head += 100
            r = self.run_once(ch, d, [token("ban"), token("pepe")])
            self.assertEqual(r["t"]["ban"]["o7"], 600_000)
            self.assertEqual(sum(w[1] == "ban" for w in r["whales"]), 1)
            self.assertEqual(r["wal"][ME]["o"], 600_000)

    def test_top_wallet(self):
        days = {"100": {"a|0x1": 900, "a|0x2": 100, "b|0x3": -50, "b|0x4": 10}, "50": {"a|0x2": 9999}}
        self.assertEqual(O.top_wallet(days, 93, {"a": 1000, "b": -40}), {"a": [90, "0x1"], "b": [125, "0x3"]})


class OneWallet(unittest.TestCase):
    T = {"id": "x", "p": 1.0, "mc": 1e8, "vol": 1e7, "sc": {"accum": 77}}
    PS = {"r7": 8, "sg": 3, "hi": 1, "new_lo": False, "dd": -40}

    def oc(self, i=0, o=1e6, **k):
        return {"flow": {"t": {"x": {"res": 5e6, "i7": i, "o7": o, **k}}, "cov7": 76}}

    def test_score_is_cut(self):
        many, one = self.oc(w1=[30, "0xa"]), self.oc(w1=[92, "0xa"])
        self.assertEqual(V.score(self.T, many, {}), [88, 77, 100, None])
        self.assertIsNone(V.lone(self.T, many, {}))
        self.assertEqual(V.score(self.T, one, {}), [66, 77, 54, None])
        w = V.lone(self.T, one, {})
        self.assertEqual((w["p"], w["w"], w["big"], w["old"]), (92, "0xa", 0, 88))
        self.assertIn("Một ví chiếm 92%", w["t"])

    def test_phase_needs_more_than_one_wallet(self):
        ph = lambda oc: V.accum(self.T, self.PS, oc, V.wallets(oc["flow"]), None)
        self.assertEqual(ph(self.oc(w1=[30, "0xa"]))[0], "keo")
        oc = self.oc(w1=[92, "0xa"])
        oc["flow"] |= {"wal": {"0xa": {"z": 1}}, "whales": [[1, "x", 0, 920_000, "Binance", "0xa", "0xt", "", ""]]}
        p, ev = ph(oc)
        self.assertEqual(p, "nhe")                               # lệnh của chính ví đó không được đếm thêm lần nữa
        self.assertIn("Một ví chiếm 92%", ev[0][1])

    def test_one_seller_is_still_a_risk(self):
        oc = self.oc(i=1e6, o=0, w1=[95, "0xa"])
        self.assertEqual(V.accum(self.T, self.PS, oc, V.wallets(oc["flow"]), None)[0], "xa")
        self.assertEqual(V.score(self.T, oc, {}), V.score(self.T, oc, {}, True))

    def test_fallback_uses_visible_orders_and_says_so(self):
        oc = self.oc()
        oc["flow"]["whales"] = [[1, "x", 0, 600_000, "Binance", "0xa", "0xt", "", ""], [2, "x", 0, 100_000, "Binance", "0xb", "0xu", "", ""]]
        self.assertEqual(V.one_wallet("x", oc["flow"]), [60, "0xa", 1])
        self.assertIn("lệnh lớn thấy được", V.lone(self.T, oc, {})["t"])


if __name__ == "__main__":
    unittest.main()
