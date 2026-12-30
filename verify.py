"""Tự kiểm số liệu sau mỗi lượt chạy: so với nguồn thứ hai, cộng lại các tổng, xem độ mới. Ghi web/data/verify.json.

  python3 verify.py        # kiểm lại bộ số đang có trong web/data

Coin có giá lệch quá 3% so với nơi đang khớp lệnh thật sẽ vào "hold", trang ghi "đang kiểm tra lại" và không đưa vào danh sách gợi ý.
Nguồn hỏng thì phép kiểm ghi ok = null (không kiểm được), không tính là đạt.
"""
import calendar, json, time
from statistics import median

DAY = 86400000
CG = "https://api.coingecko.com/api/v3"
OKX, GATE = "https://www.okx.com/api/v5", "https://api.gateio.ws/api/v4"
HOLD = 3          # lệch quá mức này (%) thì giữ lại
STALE = 20        # phút: giá cũ hơn mức này thì phải hỏi lại nguồn trước khi so
f0 = lambda x: float(x or 0)
off = lambda a, b: abs(a / b - 1) * 100
# Dải hợp lý của từng chỉ số nội tại (lớn hơn số đầu, không quá số sau). Ngoài dải là nguồn sai: view.py không chấm, trang ghi "chưa rõ".
FAIR = {"năm": (-50, 1000), "kỳ": (-100, 1000), "lưu hành": (0, 100.5), "mở khóa": (0, 100), "doanh thu": (-.01, 1e12),
        "tăng doanh thu": (-100, 1000), "tăng tiền gửi": (-100, 1000), "trả người giữ": (-.01, 100)}
fair = lambda k, x: FAIR[k][0] < x <= FAIR[k][1]


def supply_year(u):
    """Nguồn cung đổi bao nhiêu % trong một năm. None: chưa đủ dữ liệu. False: số ở nguồn vô lý nên chưa rõ.
    Nguồn hay nhảy nhầm một vài tuần rồi quay lại. Nếu quanh mốc một năm trước có tuần sụt trên một phần ba
    mà mốc lại lạc khỏi mức giữa của các tuần đó thì không tin. Chỉ tăng bậc (mở khóa thật) thì vẫn tin."""
    c, s = u.get("c") or [], u.get("s") or []
    y = c[3] if len(c) > 3 else None
    if y is None:
        return None
    if not fair("năm", y):
        return False
    w = s[:7] if len(s) >= 50 else []
    if any(b < a * 2 / 3 for a, b in zip(w, w[1:])):
        m = median(w)
        if m <= 0 or not 2 / 3 <= s[-1] / (1 + y / 100) / m <= 1.5:
            return False
    return y


def basics(t, u, r, today):
    """Mọi chỉ số nội tại của một coin: [(tên, có hợp lý không)]."""
    out = [("lưu hành", t["circ"])] if t.get("circ") is not None else []
    out += [("kỳ", x) for x in (u.get("c") or [])[:3] if x is not None]
    if t.get("mc") and t.get("p"):
        out += [("mở khóa", a * t["p"] / t["mc"] * 100) for d, a, _ in u.get("n") or [] if d >= today]
    if r:
        out += [("doanh thu", r[k]) for k in ("r", "r0") if r.get(k) is not None]
        if (r.get("r0") or 0) >= 5e4 and r["r"] >= 2e4:
            out.append(("tăng doanh thu", (r["r"] / r["r0"] - 1) * 100))
        if r.get("tvl0", 0) > 1e7:
            out.append(("tăng tiền gửi", (r["tvl"] / r["tvl0"] - 1) * 100))
        if "hr" in r and t.get("mc"):
            out.append(("trả người giữ", r["hr"] * 12 / t["mc"] * 100))
    y = supply_year(u)
    return [(k, fair(k, x)) for k, x in out] + ([] if y is None else [("năm", y is not False)])


# ---------- bảng giá các sàn, mỗi sàn một lượt gọi ----------
def spot(rows, name, last, vol, cut):
    """{mã: (giá, khối lượng USDT 24 giờ)}"""
    return {x[name].removesuffix(cut + "USDT"): (f0(x[last]), f0(x[vol])) for x in rows
            if x[name].endswith(cut + "USDT") and f0(x[last]) > 0}


VENUES = {
    "Binance": lambda get: spot(get("https://data-api.binance.vision/api/v3/ticker/24hr", 3), "symbol", "lastPrice", "quoteVolume", ""),
    "OKX": lambda get: spot(get(f"{OKX}/market/tickers?instType=SPOT", 3)["data"], "instId", "last", "volCcy24h", "-"),
    "Gate": lambda get: spot(get(f"{GATE}/spot/tickers", 3), "currency_pair", "last", "quote_volume", "_"),
    "KuCoin": lambda get: spot(get("https://api.kucoin.com/api/v1/market/allTickers", 3)["data"]["ticker"], "symbol", "last", "volValue", "-"),
    "Bitget": lambda get: spot(get("https://api.bitget.com/api/v2/spot/market/tickers", 3)["data"], "symbol", "lastPr", "usdtVolume", ""),
}


def quotes(t, tables, now=None):
    """Giá và khối lượng của một token ở từng sàn. Sàn trùng ký hiệu nhưng giá lệch trên 20% là coin khác,
    trừ sàn đang lấy nến: sàn đó luôn được tính, lệch bao nhiêu cũng phải thấy."""
    own, out, now = t.get("x") or "Binance", {}, now or t["p"]
    for v, tb in tables.items():
        if v == own and t.get("pair"):
            p, q = tb.get(t["pair"].removesuffix("USDT"), (0, 0))
            p /= t.get("mul") or 1
        else:
            p, q = tb.get(t["s"], (0, 0))
        if p and (v == own or now and off(p, now) <= 20):
            out[v] = (p, q)
    return out


def middle(q):
    """Giá giữa của các sàn tính theo khối lượng, để cặp gần như không ai mua bán không kéo lệch kết quả."""
    L, half = sorted(q.values()), sum(x[1] for x in q.values()) / 2
    for p, v in L:
        half -= v
        if half <= 0:
            return p


def deviation(p, q):
    """Lệch (%) giữa giá đang hiện và giá giữa của các sàn."""
    return off(p, middle(q)) if p and q else None


# ---------- kết quả ----------
def row(i, ten, ds, lim, src, note="", share=.02):
    """ds: danh sách độ lệch (%). Đạt khi không quá 2% số mục vượt ngưỡng lim. Không có mục nào thì là không kiểm được."""
    ds = [d for d in ds if d is not None]
    bad = sum(d > lim for d in ds)
    return {"id": i, "ten": ten, "ok": None if not ds else bad <= share * len(ds), "n": len(ds), "bad": bad, "lim": lim,
            "med": round(median(ds), 2) if ds else None, "max": round(max(ds), 2) if ds else None,
            "src": src, "at": int(time.time() * 1000), "note": note}


def prices(tokens, tables, fresh, stale):
    """So giá từng coin. fresh(ids) hỏi lại CoinGecko {id: giá}. Lệch thì hỏi lại rồi mới kết luận,
    vì giá có thể đã chạy trong lúc máy đang tải các phần khác."""
    Q = {t["id"]: quotes(t, tables) for t in tokens}
    P = {t["id"]: t["p"] for t in tokens}
    ask = [i for i in P if Q[i] and (stale or deviation(P[i], Q[i]) > HOLD)]
    new = {}
    if ask:
        try:
            new = fresh(ask)
        except Exception:
            if stale:                                       # giá cũ mà không hỏi lại được thì so sẽ ra lệch giả
                return {}, {}, Q
    P |= new
    Q |= {t["id"]: quotes(t, tables, P[t["id"]]) for t in tokens if t["id"] in new}
    dev = {i: d for i in P if (d := deviation(P[i], Q[i])) is not None}
    return dev, {i: f"Giá lệch {d:.1f}% giữa CoinGecko và sàn".replace(".", ",") for i, d in dev.items() if d > HOLD}, Q


def history(t, s, day):
    """Mức tăng giảm 7 và 30 ngày của CoinGecko có khớp nến của sàn không. Trả về độ lệch (%) lớn nhất."""
    out = []
    for k, n in (("d7", 7), ("d30", 30)):
        g, i = t.get(k), len(s["c"]) - n                    # phần tử cuối là ngày đã đóng gần nhất
        w = [x for x in s["c"][max(i - 2, 0):i + 2] if x] if i > 0 else []
        if g is None or g <= -100 or not w or not t["p"]:
            continue
        was = t["p"] / (1 + g / 100)
        out.append(max(0, (min(w) / was - 1) * 100, (was / max(w) - 1) * 100))
    return max(out) if out else None


def etf_gaps(E):
    """Quỹ ETF: tổng lũy kế hôm nay trừ hôm trước phải đúng bằng dòng tiền của phiên. Lệch tính bằng % của phiên, bỏ qua dưới 1.000 đô."""
    out = []
    for L in E.values():
        for a, b in zip(L, L[1:]):
            if None not in (a[3], b[3], b[1]):
                d = abs(b[3] - a[3] - b[1])
                out.append(0 if d < 1000 else d / max(abs(b[1]), 1) * 100)
    return out


def shares(data, oc, holders):
    """Mọi tỷ lệ phần trăm của một tổng phải nằm trong 0 đến 100. Trả về phần vượt."""
    v = [(data.get("global") or {}).get(k) for k in ("btc", "eth")]
    v += [x.get("sh") for x in ((oc.get("flow") or {}).get("t") or {}).values()]
    for h in (holders.get("t") or {}).values():
        v += [sum((h.get("g") or {}).values()), h.get("t10")]
    return [max(0, x - 100, -x) for x in v if x is not None]


def ages(data, oc, mj, ul, hd, nw, now):
    """Mỗi bộ dữ liệu: [tên, lúc lấy (ms) hoặc None, tuổi cho phép (giờ)]."""
    at, oat, D = data.get("at") or {}, oc.get("at") or {}, lambda d: d * DAY if d else None
    etf = [L[-1][0] for L in (data.get("etf") or {}).values() if L]
    fl = oc.get("flow") or {}
    mb = mj.get("btc") or {}
    bd = calendar.timegm(time.strptime(mb["d0"], "%Y-%m-%d")) * 1000 + len(mb["d"]["p"]) * DAY if mb.get("d0") and (mb.get("d") or {}).get("p") else None
    return [["Giá và vốn hóa", data.get("built"), 6],
            ["Nến ngày của sàn", data["day"] + DAY if data.get("day") else None, 30],
            ["Funding và hợp đồng mở", (data.get("fut") or {}).get("at"), 6],
            ["Quỹ ETF, phiên gần nhất", calendar.timegm(time.strptime(max(etf), "%Y-%m-%d")) * 1000 + DAY if etf else None, 96],
            ["Stablecoin", at.get("stable"), 24], ["Sàn phi tập trung", at.get("dex"), 24],
            ["Nạp rút sàn và cá voi", fl.get("at"), 6], ["Quyền chọn", oat.get("opt"), 24],
            ["Vị thế Hyperliquid", oat.get("hl"), 24], ["Bản đồ thanh lý", oat.get("liq"), 24],
            ["Doanh thu dự án", oat.get("fund"), 24], ["Tài sản sàn báo cáo", oat.get("cex"), 24],
            ["Onchain Bitcoin", bd, 72], ["Lịch mở khóa", D(ul.get("day")), 72],
            ["Ví nắm giữ", D(hd.get("day")), 72], ["Tin tức", nw.get("at"), 6]]


def table(rows, now):
    return [{"ten": n, "at": a, "lim": h, "ok": None if not a else now - a <= h * 3600000} for n, a, h in rows]


def check(data, read, get, now=None, supply=None):
    """Chạy hết các phép kiểm. read(tên tệp) đọc web/data. supply: {id: lượng lưu hành}. Phép nào lỗi thì ghi không kiểm được, phép khác vẫn chạy."""
    now, C, hold = now or int(time.time() * 1000), [], {}
    T, oc, tables, dead, sup = data["tokens"], read("onchain.json"), {}, [], dict(supply or {})

    def run(i, ten, src, fn):
        try:
            C.append(fn())
        except Exception as e:
            C.append(row(i, ten, [], 0, src, f"Không kiểm được: {type(e).__name__}"))

    for v, fn in VENUES.items():
        try:
            tables[v] = fn(get)
        except Exception:
            dead.append(v)
    gone = f"Không tải được bảng giá {', '.join(dead)}." if dead else ""
    names = ["CoinGecko", *tables]
    stale = now - data["built"] > STALE * 60000

    def fresh(ids):
        L = [c for i in range(0, len(ids), 250) for c in get(f"{CG}/coins/markets?vs_currency=usd&per_page=250&ids=" + ",".join(ids[i:i + 250]), 5)]
        sup.update({c["id"]: c["circulating_supply"] for c in L if c.get("circulating_supply")})
        return {c["id"]: c["current_price"] for c in L if c.get("current_price")}
    Q = {}

    def gia():
        nonlocal Q
        dev, why, Q = prices(T, tables, fresh, stale)
        hold.update(why)
        miss = len(T) - len(dev)
        return row("gia", "Giá từng coin", list(dev.values()), HOLD, names,
                   " ".join(x for x in (f"{miss} coin không có giá thứ hai để so." if miss else "", gone) if x))
    run("gia", "Giá từng coin", names, gia)

    def btc():
        L = [tables[v]["BTC"][0] for v in ("Binance", "OKX", "Gate", "KuCoin", "Bitget") if "BTC" in tables.get(v, {})]
        s = ["Coinbase", *(v for v in tables if "BTC" in tables[v])]
        try:
            L.append(f0(get("https://api.exchange.coinbase.com/products/BTC-USD/ticker", 3)["price"]))
        except Exception:
            s = s[1:]
        m = median(L) if len(L) >= 3 else None
        return row("btc", "Giá Bitcoin ở nhiều sàn", [off(x, m) for x in L] if m else [], .5, s, "" if m else "Cần ít nhất 3 nguồn.", 0)
    run("btc", "Giá Bitcoin ở nhiều sàn", ["Coinbase"], btc)

    def vol():
        d = [max(0, (sum(x[1] for x in Q[t["id"]].values()) / t["vol"] - 1) * 100) for t in T if t.get("vol") and Q.get(t["id"])]
        return row("vol", "Khối lượng 24 giờ", d, 25, names, "Cộng các sàn tải được không được lớn hơn tổng cả thị trường.")
    run("vol", "Khối lượng 24 giờ", names, vol)
    run("mc", "Vốn hóa bằng giá nhân lượng lưu hành", ["CoinGecko"], lambda: row(
        "mc", "Vốn hóa bằng giá nhân lượng lưu hành", [off(t["p"] * sup[t["id"]], t["mc"]) for t in T if sup.get(t["id"]) and t.get("mc") and t.get("p")],
        3, ["CoinGecko"], "Tính lại từ cùng một nguồn."))

    def past():
        S, d = read("series.json"), {}
        for t in T:
            if t["id"] in S and (x := history(t, S[t["id"]], data["day"])) is not None:
                d[t["id"]] = x
        for i, x in d.items():
            if x > 25:
                hold.setdefault(i, "Lịch sử giá trên sàn không khớp CoinGecko")
        return row("past", "Tăng giảm 7 và 30 ngày", list(d.values()), 10, ["CoinGecko", "Nến ngày của sàn"])
    run("past", "Tăng giảm 7 và 30 ngày", ["CoinGecko", "Nến ngày của sàn"], past)

    fut = data.get("fut") or {}
    oi = {x["name"]: x["oi"] for x in fut.get("oi") or []}
    gate = []

    def moi():
        d, s = [], ["CoinGecko"]
        try:
            d.append(off(oi["OKX"], sum(f0(x["oiUsd"]) for x in get(f"{OKX}/public/open-interest?instType=SWAP", 3)["data"])))
            s.append("OKX")
        except Exception:
            pass
        try:
            gate.extend(get(f"{GATE}/futures/usdt/contracts", 3))
            # position_size đếm một phía, giống cách các sàn khác công bố
            d.append(off(oi["Gate"], sum(f0(x["position_size"]) * f0(x["quanto_multiplier"]) * f0(x["mark_price"]) for x in gate)))
            s.append("Gate")
        except Exception:
            pass
        return row("oi", "Hợp đồng mở", d, 15, s, "So tổng của từng sàn với số chính sàn đó công bố.", 0)
    run("oi", "Hợp đồng mở", ["CoinGecko", "OKX", "Gate"], moi)

    def fund():
        G = {x["name"].removesuffix("_USDT"): f0(x["funding_rate"]) * 100 for x in gate}
        d = [abs(p["f"] - G[p["s"]]) for p in fut.get("perps") or [] if p["oi"] >= 2e7 and p.get("f") is not None and p["s"] in G]
        return row("fund", "Funding", d, .05, ["CoinGecko, 5 sàn", "Gate"], "Lệch tính bằng điểm phần trăm mỗi kỳ. Mỗi sàn có funding riêng nên lệch nhỏ là bình thường.", .1)
    run("fund", "Funding", ["CoinGecko", "Gate"], fund)

    E = data.get("etf") or {}
    run("etf", "Dòng tiền ETF cộng đúng lũy kế", ["SoSoValue"], lambda: row(
        "etf", "Dòng tiền ETF cộng đúng lũy kế", etf_gaps(E), 1, ["SoSoValue"], "Chỉ có tổng của ngày, chưa có số từng quỹ để cộng lại.", 0))

    def stable():
        c = [x for x in get(f"{CG}/coins/markets?vs_currency=usd&category=stablecoins&per_page=250", 5) if x.get("market_cap")]
        return row("stable", "Tổng stablecoin", [off(data["stable"]["now"], sum(x["market_cap"] for x in c))], 5, ["DefiLlama", "CoinGecko"], "", 0)
    run("stable", "Tổng stablecoin", ["DefiLlama", "CoinGecko"], stable)

    def mvrv():
        a, b = (oc.get("cycle") or {}).get("btc") or {}, read("majors.json").get("btc") or {}
        d0 = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%d")) // 86400
        A = {d0(a["t0"]) + i: x for i, x in enumerate(a["mvrv"])}
        B = {d0(b["d0"]) + i: x for i, x in enumerate(b["d"]["mvrv"])}
        k = sorted(k for k in set(A) & set(B) if A[k] and B[k])[-90:]
        return row("mvrv", "MVRV của Bitcoin, 90 ngày", [off(A[i], B[i]) for i in k], 5, ["Coin Metrics", "Bitview"])
    run("mvrv", "MVRV của Bitcoin, 90 ngày", ["Coin Metrics", "Bitview"], mvrv)
    run("pc", "Tỷ lệ không vượt 100%", ["Tính lại"], lambda: row(
        "pc", "Tỷ lệ không vượt 100%", shares(data, oc, read("holders.json")), .5, ["Tính lại"], "Gồm phần nằm trên sàn, nhóm ví nắm giữ, tỷ trọng BTC và ETH.", 0))

    def noitai():
        U, F, B = read("unlock.json").get("t") or {}, oc.get("fund") or {}, []
        for t in T:
            B += [(t["s"], ok) for _, ok in basics(t, U.get(t["id"]) or {}, F.get(t["id"]), now // DAY)]
        bad = sorted({s for s, ok in B if not ok})
        r = row("noitai", "Chỉ số nội tại nằm trong khoảng hợp lý", [0 if ok else 1 for _, ok in B], 0, ["CoinGecko", "DefiLlama"],
                f"Số vô lý đã bỏ, không chấm điểm: {', '.join(bad)}." if bad else "")
        return r | {"lim": None, "med": None, "max": None}      # đếm đúng sai, không có độ lệch
    run("noitai", "Chỉ số nội tại nằm trong khoảng hợp lý", ["CoinGecko", "DefiLlama"], noitai)
    A = table(ages(data, oc, read("majors.json"), read("unlock.json"), read("holders.json"), read("news.json"), now), now)
    late = [x["ten"] for x in A if x["ok"] is False]
    none = [x["ten"] for x in A if x["ok"] is None]
    C.append({"id": "age", "ten": "Dữ liệu còn mới", "ok": not late and not none, "n": len(A), "bad": len(late) + len(none), "lim": None, "med": None, "max": None,
              "src": ["Giờ lấy của từng phần"], "at": now, "note": " ".join(x for x in (f"Quá hạn: {', '.join(late)}." if late else "", f"Chưa có giờ lấy: {', '.join(none)}." if none else "") if x)})
    return {"at": now, "c": C, "hold": sorted(hold), "why": hold, "age": A}


def update(data, get, cache, out, warn, say):
    say("Tự kiểm số liệu với nguồn thứ hai")

    def read(name):
        f = out / name
        return json.loads(f.read_text("utf-8")) if f.exists() else {}
    sup = {}
    for f in cache.glob("markets*.json"):                  # đúng bản vừa dùng để tính, bản của hôm khác thì bỏ
        if abs(f.stat().st_mtime * 1000 - data["built"]) < 3 * 3600000:
            sup |= {c["id"]: c["circulating_supply"] for c in json.loads(f.read_text("utf-8")) if c.get("circulating_supply")}
    r = check(data, read, get, supply=sup)
    tmp = out / "verify.json.tmp"
    tmp.write_text(json.dumps(r, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8")
    tmp.replace(out / "verify.json")
    for c in r["c"]:
        if c["ok"] is not True:
            warn.append(f"Tự kiểm, {c['ten']}: " + ("không kiểm được. " if c["ok"] is None else f"{c['bad']}/{c['n']} mục vượt ngưỡng. ") + c["note"])
    if r["hold"]:
        warn.append(f"Giữ lại {len(r['hold'])} coin vì số chưa khớp: " + ", ".join(r["hold"][:20]))
    return r


if __name__ == "__main__":
    import collect as K
    W = []
    R = update(json.loads((K.OUT / "radar.json").read_text("utf-8")), K.get, K.CACHE, K.OUT, W, K.say)
    for c in R["c"]:
        print({True: "ĐẠT ", False: "LỆCH", None: "????"}[c["ok"]], c["ten"], {k: c[k] for k in ("n", "bad", "lim", "med", "max", "src", "note")})
    print("Giữ lại:", R["why"])
    print("Quá hạn hoặc thiếu:", [(a["ten"], a["ok"]) for a in R["age"] if not a["ok"]])
