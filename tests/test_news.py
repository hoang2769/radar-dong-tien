import json
import tempfile
import time
import unittest
from email.utils import formatdate
from pathlib import Path

import news as N


def tok(id, s, name, mc=5e9, **k):
    return {"id": id, "s": s, "name": name, "mc": mc, "pair": s + "USDT", **k}


T = [tok("bitcoin", "BTC", "Bitcoin", 1e12), tok("bitcoin-cash", "BCH", "Bitcoin Cash"), tok("ethereum", "ETH", "Ethereum", 3e11), tok("ether-fi", "ETHFI", "Ether.fi", 3e8),
     tok("near", "NEAR", "NEAR Protocol"), tok("harmony", "ONE", "Harmony", 1e8), tok("gas", "GAS", "Gas", 1e8), tok("solana", "SOL", "Solana", 8e10), tok("genius", "GENIUS", "Genius", 1e8),
     tok("flow", "FLOW", "Flow", 1e8), tok("avalanche-2", "AVAX", "Avalanche"), tok("aave", "AAVE", "Aave"), tok("ripple", "XRP", "XRP", 1e11), tok("lido-dao", "LDO", "Lido DAO", 5e8),
     tok("gensyn", "AI", "Gensyn", 1e8), tok("degen-base", "DEGEN", "Degen", 2e7, x="Gate"), tok("the-open-network", "GRAM", "Gram (prev. Toncoin)")]
LEX = N.lexicon(T)


def item(t, src="Cointelegraph", ts=1000, **k):
    return {"ts": ts, "t": t, "o": t, "u": f"https://x/{src}/{ts}", "src": src, "k": N.kind(t), "c": N.coins(t, LEX), "more": [], **k}


class Coins(unittest.TestCase):
    def test_common_words(self):
        for t in ("Prices are near the top", "One Year After the Crash", "Gas Fees Hit Record", "GAS prices fall", "Near Record High", "GENIUS Act passes Senate", "Avalanche of liquidations hits traders",
                  "Money Flow Into Funds", "New AI tools for traders", "In harmony with the law", "BITCOIN ETF NEWS TODAY NOW"):
            self.assertEqual(N.coins(t, LEX), [], t)

    def test_context(self):
        for t, c in (("Near Protocol raises funds", "near"), ("$NEAR jumps", "near"), ("Flow blockchain halts", "flow"), ("Harmony (ONE) relaunches", "harmony"), ("Avalanche upgrade lands", "avalanche-2"),
                     ("Lido plans vote", "lido-dao"), ("Ripple's bank plan", "ripple"), ("Solana’s big year", "solana")):
            self.assertEqual(N.coins(t, LEX), [c], t)

    def test_long_first(self):
        self.assertEqual(N.coins("Bitcoin Cash forks as Bitcoin rises", LEX), ["bitcoin-cash", "bitcoin"])
        self.assertEqual(N.coins("Ether.fi grows, Ether falls", LEX), ["ether-fi", "ethereum"])


class Kinds(unittest.TestCase):
    def test_kind(self):
        for t, k in (("Coinbase confirms exploit on Christmas", "hack"), ("Putin signs law requiring tax", "pl"), ("Bitcoin ETFs draw $282M", "etf"), ("Upbit to list two tokens", "ny"),
                     ("Bitcoin trades near $47K as US inflation fuels rate hike expectations", "vm"), ("Project X airdrop opens", "mk"), ("Lido plans governance vote", "da"), ("Bitcoin slips to $48.5K", "kh")):
            self.assertEqual(N.kind(t), k, t)

    def test_relevant(self):
        self.assertFalse(N.relevant("The Best AI Large Language Models of 2026", []))
        self.assertTrue(N.relevant("US Treasury finalizes rules for stablecoins", []))


class Loc(unittest.TestCase):
    def test_junk(self):
        bo = ("Bitcoin battles for $50K as US stocks fall", "CryptoQuant says bitcoin price could hit $99,000 in 2027", "Zcash nears $1K, heads for back-to-back annual gains", "Would Bitcoin survive a zombie apocalypse? Big Questions",
              "Best and worst crypto stocks of 2026", "Bitcoin price tests $49K as markets brace for Fed minutes", "Three ways crypto could deepen its ties with Wall Street", "XRP bulls eye $3", "Analysts say Solana is next", "Will Ether recover?", "Crypto's 2027 outlook: Bitcoin's recovery and stablecoins")
        giu = ("Bitcoin ETFs draw $53M in inflows on penultimate trading day of 2026", "Mt. Gox Wallets Move $1.66 Billion in Bitcoin", "Coinbase confirms $87.5M loss from Christmas Day exploit", "Vietnam grants first crypto exchange license to SCEX",
               "Strategy adds 2,500 BTC, but Bitcoin holdings per share fall 5%", "Bitcoin miner sells to $12 billion fund", "Tom Lee's Bitmine Hits 5% of Ethereum Supply With Latest ETH Purchase")
        self.assertEqual([t for t in bo if not N.JUNK.search(t)], [])
        self.assertEqual([t for t in giu if N.JUNK.search(t)], [])

    def test_fed(self):
        self.assertTrue(N.keep("Federal Reserve issues FOMC statement", "Fed", []))
        self.assertFalse(N.keep("Minutes of the Board's discount rate meetings on October 19", "Fed", []))
        self.assertFalse(N.keep("SEC Approves 2027 PCAOB Budget and Accounting Support Fee", "SEC", []))

    def test_server_same_rules(self):
        """Đoạn hướng dẫn dịch ở máy chủ phải giống ở đây, và máy chủ đọc đúng các báo này."""
        w = (Path(N.__file__).parent / "maychu/worker.js").read_text("utf-8")
        self.assertIn(N.PROMPT, w)
        self.assertIn(N.CHECK, w)
        for n, u in N.FEEDS:
            self.assertIn(f"['{n}', '{u}'", w)


class Merge(unittest.TestCase):
    def test_same_story(self):
        a = item("Aave approves up to $63M to settle Kelp exploit debt", ts=1000)
        b = item("Aave to settle $63M Kelp exploit debt after vote", "Decrypt", 5000)
        r = N.merge([b, a])
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["ts"], r[0]["src"], r[0]["more"][0][0]), (1000, "Decrypt", "Cointelegraph"))     # giờ của báo đăng trước, tiêu đề của báo chắc hơn
        self.assertIn(["2 báo cùng đưa", 25], N.score(r[0], {})[1])

    def test_different(self):
        L = [item("Bitcoin ETFs draw $282M on Christmas Eve", "CoinDesk"), item("Bitcoin ETFs extend recovery with $449M", "Decrypt", 2000), item("Old story about Aave hack", "The Block", 3000), item("Bitcoin slips below $48K", "SEC", 4000)]
        self.assertEqual(len(N.merge(L)), 4)

    def test_weak_alone_is_dropped(self):
        """Cointelegraph đưa một mình thì không hiện."""
        self.assertEqual(N.merge([item("Aave approves up to $63M to settle Kelp exploit debt")]), [])

    def test_notices_never_merge(self):
        r = N.merge([item("OKX to delist ACE spot trading pairs", "OKX", 1, on=0), item("Bitget to delist ACE spot trading pairs", "Bitget", 2, on=0)])
        self.assertEqual(len(r), 2)


class Score(unittest.TestCase):
    def test_sum(self):
        s, w = N.score(item("Aave approves up to $63M to settle Kelp exploit debt"), {"aave": 5e9})
        self.assertEqual(s, 30 + 10 + 10)
        self.assertEqual(s, sum(p for _, p in w))
        self.assertEqual(N.score(item("Bitcoin slips"), {"bitcoin": 1e12})[0], 20)
        self.assertEqual(N.score(item("Top 10 crypto assets", ru=1), {})[0], 0)


class Notices(unittest.TestCase):
    def test_kind(self):
        for t, on in (("OKX to delist ZENT, DEGEN and SCR spot trading pairs", 0), ("OKX to list AI/USDT (Gensyn) for spot trading", 1), ("[Initial listing] Bitget to list STRATO (STRATO) in the RWA zone", 1),
                      ("OKX to support ZIL crypto migration", None), ("Announcement on Bitget Crypto Loans coin delisting", None), ("Bitget spot copy trade now supports rBHE/USDT", None),
                      ("Bitget Spot Margin Announcement on Suspension of ONT/USDT Margin Trading Services", None), ("PUMPUSDC now launched for futures trading and trading bots", None),
                      ("Notice of Delisting 3 Spot Trading Pairs on December 31, 2026", 0)):
            self.assertIs(N.notice("x", t), on, t)

    def test_symbols(self):
        self.assertEqual([s for s, _ in N.symbols("OKX to delist ZENT, DEGEN and SCR spot trading pairs")], ["ZENT", "DEGEN", "SCR"])
        self.assertEqual(N.symbols("OKX to list AI/USDT (Gensyn) for spot trading"), [("AI", "Gensyn")])
        self.assertEqual(N.by_symbol([("AI", "Gensyn")], T), ["gensyn"])
        self.assertEqual(N.by_symbol([("AI", "Sleepless")], T), [])               # trùng mã nhưng là coin khác
        self.assertEqual(N.vi_notice("Bitget", "Notice of Delisting 3 Spot Trading Pairs on December 31, 2026", 0, []), "Bitget hủy 3 cặp giao dịch spot ngày 31/12/2026")

    def test_binance_diff(self):
        state = {f"C{i}": f"C{i}USDT" for i in range(300)}

        def get(u):
            if "exchangeInfo" not in u:
                raise OSError
            return json.dumps({"symbols": [{"baseAsset": b, "symbol": s, "quoteAsset": "USDT", "status": "TRADING"} for b, s in state.items()]})
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(N.notices(get, d, {})[0], [])                        # lần đầu chỉ ghi mốc
            state["NEW"] = "NEWUSDT"
            gone = state.pop("C5")
            L = N.notices(get, d, {})[0]
            self.assertEqual([(x["sy"], x["on"]) for x in L], [(["NEW"], 1)])     # C5 mới vắng, chưa kết luận
            self.assertEqual(L[0]["u"], "https://www.binance.com/en/trade/NEW_USDT")
            f = d / "news_ex.json"
            st = json.loads(f.read_text("utf-8"))
            st["off"]["C5"] -= 7 * 3600
            f.write_text(json.dumps(st), "utf-8")
            self.assertEqual([(x["sy"], x["on"]) for x in N.notices(get, d, {})[0]][-1], (["C5"], 0))
            self.assertEqual(gone, "C5USDT")


class Numbers(unittest.TestCase):
    def test_numbers(self):
        ok = (("Bitcoin slips to $48.5K", "Bitcoin giảm xuống 48.500 USD"), ("Must Pay $100M for $1.2B merger", "Phải trả 100 triệu USD cho vụ 1,2 tỷ USD"), ("cap falls 6.6%", "vốn hóa giảm 6,6%"),
              ("shut down five months after", "đóng cửa sau 5 tháng"), ("plans January vote", "bỏ phiếu tháng 1"), ("Drops Below $48,000", "xuống dưới 48.000 USD"), ("listings in H2 2027", "niêm yết nửa cuối 2027"))
        for a, b in ok:
            self.assertTrue(N.same_numbers(a, b), b)
        for a, b in (("Bitcoin slips to $48.5K", "Bitcoin giảm xuống 45.800 USD"), ("draw $282M", "hút 282 tỷ USD"), ("Bitcoin rises", "Bitcoin tăng 5%"), ("losses top $3 million", "thiệt hại lớn")):
            self.assertFalse(N.same_numbers(a, b), b)

    def test_clean(self):
        t = "Aave approves up to $63M to settle Kelp debt"
        v = N.clean(t, {"vi": "Aave duyệt chi tới 63 triệu USD để trả nợ Kelp", "why": "Người gửi tiền ở Aave nên xem khoản chi này lấy từ quỹ nào", "en": "Aave depositors may check which fund pays."})
        self.assertTrue(v["why"])
        self.assertEqual(N.clean(t, {"vi": "Aave duyệt chi 63 triệu USD trả nợ Kelp", "why": "Giá AAVE sẽ tăng 20% vì Vitalik vừa mua thêm"})["why"], "")
        self.assertIsNone(N.clean(t, {"vi": "aave duyệt chi 63 triệu USD để trả nợ kelp"}))      # tên riêng bị viết thường
        self.assertIsNone(N.clean(t, {"vi": "Aave duyệt chi 36 triệu USD để trả nợ Kelp"}))


class Update(unittest.TestCase):
    def test_all(self):
        now = int(time.time()) - 7200
        rss = ("<rss><channel><item><title>Aave approves $63M to settle Kelp exploit debt</title><link>https://a.b/1?utm=1</link><pubDate>%s</pubDate></item>"
               "<item><title>Aave ad</title><link>https://a.b/press-release/2</link><pubDate>%s</pubDate></item><item><title>Aave bad</title><link>javascript:alert(1)</link><pubDate>%s</pubDate></item></channel></rss>") % ((formatdate(now),) * 3)

        def get(u):
            if "decrypt.co" in u:
                return rss.encode()
            if "ticker/price" in u:
                return json.dumps([{"symbol": "AAVEUSDT", "price": "102"}, {"symbol": "BTCUSDT", "price": "99"}])
            if "klines" in u:
                return json.dumps([[int(u.split("startTime=")[1]), "100", "1", "1", "1", "1"]])
            raise OSError
        calls = []

        def call(req, wait):
            calls.append(req.full_url)
            if "models?" in req.full_url:
                return json.dumps({"models": [{"name": "models/abc-9.1-flash", "supportedGenerationMethods": ["generateContent"]}]})
            check = b"grounded" in req.data
            out = [{"id": 0, "same": True, "grounded": True}] if check else [{"id": 0, "vi": "Aave duyệt 63 triệu USD trả nợ vụ Kelp", "why": "", "en": ""}]
            return json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]})
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "out").mkdir()
            o = N.update(T, d, d / "out", [], lambda *a: None, get, "")                   # không có khóa: tiêu đề gốc
            self.assertEqual(len(o["items"]), 1)
            x = o["items"][0]
            self.assertNotIn("vi", x)
            may = {"tin": [{"u": "https://a.b/1", "ts": now, "t": x["o"], "src": "Decrypt", "vi": "Aave duyệt 63 triệu USD trả nợ vụ Kelp"}, {"u": "https://a.b/3", "ts": now - 99, "t": "Aave fixes outage", "src": "The Block", "vi": "Aave sửa lỗi 5 lần"}, {"u": "javascript:1", "ts": now, "t": "x", "src": "Fed"}], "src": {"The Block": {"ok": now * 1000}}}
            lan = []
            N.may(d, lambda *a: None, lambda req, wait: lan.append(1) or json.dumps({**may, "dich": int(len(lan) < 3)}), nap=0)
            self.assertEqual(len(lan), 3)                                                      # chờ máy chủ dịch xong mới lấy
            N._done.clear()
            r = {q["u"]: q for q in N.update(T, d, d / "out", [], lambda *a: None, get, "")["items"]}
            self.assertEqual(r["https://a.b/1"]["vi"], "Aave duyệt 63 triệu USD trả nợ vụ Kelp")
            self.assertEqual((len(r), "vi" in r["https://a.b/3"]), (2, False))                 # bản dịch bịa con số thì không dùng
            (d / "news_vi.json").unlink()
            (d / "news_may.json").unlink()
            self.assertEqual((x["u"], x["r"]["aave"], x["b"]), ("https://a.b/1", [100.0, 102.0, 2.0], -1.0))
            it = [item(x["o"])]
            for k in range(2):
                N.translate(it, {}, "k", d, lambda *a: None, call, nap=0)
            self.assertEqual(it[0]["vi"], "Aave duyệt 63 triệu USD trả nợ vụ Kelp")
            self.assertEqual(len(calls), 3)                                       # lần hai lấy từ kho, không gọi lại
            self.assertEqual(N.by_coin(T, N.pull(get, d))["aave"][0], [now, x["o"], "https://a.b/1", "Decrypt"])


if __name__ == "__main__":
    unittest.main()
