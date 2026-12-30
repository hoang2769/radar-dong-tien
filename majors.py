"""Chỉ số onchain sâu của Bitcoin, Ethereum và Solana. Kết quả: web/data/majors.json.

Bitcoin: Bitview (bitview.space, CC BY 4.0) tính sẵn từ node Bitcoin, không cần khóa.
Ethereum: Coin Metrics bản cộng đồng, ultrasound.money, DefiLlama.
Solana: RPC công khai, Coin Metrics (giá), DefiLlama. Không có giá vốn vì không nguồn miễn phí nào tính.
Mọi mức đắt rẻ đều so với chính 4 năm gần nhất tính tới thời điểm đó, nên phần thử lại không nhìn trước tương lai.
"""
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from statistics import mean, median

BV = "https://bitview.space/api/series/"
CM = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?frequency=1d&page_size=10000"
FRESH = 3 * 3600
# Tên ngắn: mã trên Bitview
WEEK = {"p": "price_close", "mvrv": "mvrv", "nupl": "nupl", "rp": "realized_price", "tmm": "true_market_mean", "sthp": "sth_realized_price",
        "lthp": "lth_realized_price", "ma200": "price_sma_200w", "sthm": "sth_mvrv", "puell": "puell_multiple", "rr": "reserve_risk", "rhodl": "rhodl_ratio",
        "mayer": "mayer_multiple", "prof": "supply_in_profit_share", "lths": "lth_supply", "old": "age_over_1y_supply_share", "cap": "realized_cap",
        "bal": "balanced_price", "dlt": "delta_price", "cvdd": "cvdd", "term": "terminal_price"}
DAYS = {"p": "price_close", "rp": "realized_price", "tmm": "true_market_mean", "sthp": "sth_realized_price", "lthp": "lth_realized_price", "ma200": "price_sma_200w",
        "sopr": "adjusted_sopr_24h", "ssopr": "sth_sopr_24h", "lsopr": "lth_sopr_24h", "lths": "lth_supply", "sths": "sth_supply", "prof": "supply_in_profit_share",
        "gain": "realized_profit_sum_24h", "loss": "realized_loss_sum_24h", "cap": "realized_cap", "cdd": "coindays_destroyed", "hash": "hashrate_sma_1m",
        "mvrv": "mvrv", "nupl": "nupl", "sthm": "sth_mvrv", "puell": "puell_multiple", "rr": "reserve_risk", "rhodl": "rhodl_ratio", "mayer": "mayer_multiple",
        "bal": "balanced_price", "dlt": "delta_price", "cvdd": "cvdd", "term": "terminal_price"}
# Tuổi coin: từ lần chuyển gần nhất tới nay
AGE = [["Dưới 1 ngày", ["1h_to_1d"]], ["1–7 ngày", ["1d_to_1w"]], ["1–4 tuần", ["1w_to_1m"]], ["1–3 tháng", ["1m_to_2m", "2m_to_3m"]],
       ["3–6 tháng", ["3m_to_4m", "4m_to_5m", "5m_to_6m"]], ["6–12 tháng", ["6m_to_9m", "9m_to_1y"]], ["1–2 năm", ["1y_to_18m", "18m_to_2y"]], ["2–3 năm", ["2y_to_3y"]],
       ["3–5 năm", ["3y_to_4y", "4y_to_5y"]], ["5–7 năm", ["5y_to_6y", "6y_to_7y"]], ["7–10 năm", ["7y_to_8y", "8y_to_10y"]], ["Trên 10 năm", ["10y_to_12y", "12y_to_15y", "over_15y"]]]
CB = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95]
# Nhóm ví theo số BTC đang giữ. Nhóm trên 10.000 BTC phần lớn là ví lạnh của sàn và quỹ
COH = [["Dưới 1 BTC", ["balance_1m_to_10m_sats_supply", "balance_10m_to_100m_sats_supply"]], ["1–10 BTC", ["balance_1_to_10_btc_supply"]],
       ["10–100 BTC", ["balance_10_to_100_btc_supply"]], ["100–1k BTC", ["balance_100_to_1k_btc_supply"]],
       ["1k–10k BTC", ["balance_1k_to_10k_btc_supply"]], ["Trên 10k BTC", ["balance_10k_to_100k_btc_supply", "balance_over_100k_btc_supply"]]]
SCORE = {"btc": ("mvrv", "sthm", "mayer", "puell", "rr", "rhodl", "prof"), "eth": ("mvrv", "mayer", "r200", "dd"), "sol": ("mayer", "r200", "dd")}


def rnd(x, n=5):
    return None if x is None else float(f"{x:.{n}g}")


def ranks(a, win, least):
    """Giá trị mỗi kỳ cao hơn bao nhiêu phần trăm của `win` kỳ gần nhất, chỉ nhìn về trước."""
    out = []
    for i, x in enumerate(a):
        w = [y for y in a[max(0, i - win + 1):i + 1] if y is not None]
        out.append(None if x is None or len(w) < least else sum(y < x for y in w) / max(1, len(w) - 1) * 100)
    return out


def blend(cols, least=3):
    out = []
    for r in zip(*cols):
        v = [x for x in r if x is not None]
        out.append(mean(v) if len(v) >= min(least, len(cols)) else None)
    return out


def after(score, p, lo, hi, n, gap):
    """Sau những lần điểm nằm trong [lo, hi], giá đi thế nào sau n kỳ. Các kỳ cách nhau dưới `gap` gộp thành một đợt."""
    I = [i for i, x in enumerate(score) if x is not None and lo <= x <= hi and i + n < len(p) and p[i] and p[i + n]]
    if not I:
        return None
    r = [(p[i + n] / p[i] - 1) * 100 for i in I]
    return {"n": len(I), "ep": 1 + sum(b - a > gap for a, b in zip(I, I[1:])), "med": round(median(r), 1), "win": round(sum(x > 0 for x in r) / len(r) * 100), "lo": round(min(r), 1), "hi": round(max(r), 1)}


def table(score, p, n, gap, dates):
    """Bảng năm mức điểm và mức chung của mọi kỳ có điểm. Chỉ tính từ 2018 vì những năm đầu giá tăng quá mạnh, làm đẹp mọi kết quả."""
    k = next((i for i, d in enumerate(dates) if d >= "2018"), len(dates))
    score, p = score[k:], p[k:]
    return {"b": [after(score, p, a, b, n, gap) for a, b in ((0, 20), (20.0001, 40), (40.0001, 60), (60.0001, 80), (80.0001, 100))], "all": after(score, p, 0, 100, n, gap)}


def trend(sup, back, win):
    """Điểm tích lũy 0–1 của một nhóm ví: 0,5 là đứng yên, 1 là gom mạnh nhất năm qua, 0 là xả mạnh nhất năm qua.
    Cùng ý tưởng với Accumulation Trend Score của Glassnode nhưng tính theo nhóm cỡ ví, không phải từng chủ ví."""
    d = [None if i < back or not sup[i - back] else sup[i] / sup[i - back] - 1 for i in range(len(sup))]
    out = []
    for i, x in enumerate(d):
        w = sorted(abs(y) for y in d[max(0, i - win + 1):i + 1] if y is not None)
        if x is None or len(w) < win // 2:
            out.append(None)
            continue
        top = w[int(len(w) * .9)] or 1e-12
        out.append(.5 + .5 * max(-1, min(1, x / top)))
    return out


def sma(a, n):
    out, s = [], 0
    for i, x in enumerate(a):
        s += x
        if i >= n:
            s -= a[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def price_model(p):
    """Các chỉ số chỉ cần giá ngày: so với trung bình 200 ngày, 200 tuần, và mức rơi từ đỉnh."""
    a, b, top, dd = sma(p, 200), sma(p, 1400), 0, []
    for x in p:
        top = max(top, x)
        dd.append((x / top - 1) * 100)
    r = lambda m: [x / y if y else None for x, y in zip(p, m)]
    return {"mayer": r(a), "r200": r(b), "dd": dd, "ma200": b}


def bitview(get, names, index, start):
    """Nhiều chuỗi cùng lúc. Mỗi lượt hỏi 4 chuỗi để không vượt giới hạn của máy chủ."""
    out, dates = {}, None
    parts = [names[k:k + 4] for k in range(0, len(names), 4)]
    with ThreadPoolExecutor(3) as ex:
        got = list(ex.map(lambda L: get(f"{BV}{','.join(L)}/{index}/table?start={start}", 2), parts))
    for L, j in zip(parts, got):
        c = j["columns"]
        d = [r[c.index("date")] for r in j["rows"]]
        if dates is None:
            dates = d
        n = min(len(dates), len(d))
        if dates[:n] != d[:n]:
            raise RuntimeError("Bitview trả ngày không khớp")
        dates = dates[:n]
        for s in L:
            out[s] = [r[c.index(s)] for r in j["rows"]]
    return dates, {s: v[:len(dates)] for s, v in out.items()}


def ahead(p, rp, x=.15, n=30, ma=50):
    """Trong những ngày trước đây giống hôm nay, giá đóng cửa chạm +x hay −x trước trong n ngày tới.
    Giống nhau xét bằng hai thứ: giá trên hay dưới trung bình `ma` ngày, và giá so với giá vốn chung (dưới 1,1; 1,1–2,4; trên 2,4)."""
    def state(i):
        m = p[i] / rp[i]
        return p[i] > mean(p[i - ma + 1:i + 1]), 0 if m < 1.1 else 1 if m <= 2.4 else 2

    def first(i):
        for y in p[i + 1:i + n + 1]:
            if y >= p[i] * (1 + x):
                return "u"
            if y <= p[i] * (1 - x):
                return "d"
        return "f"

    def count(I):
        if not I:
            return None
        F, r = [first(i) for i in I], sorted((p[i + n] / p[i] - 1) * 100 for i in I)
        ep = 1 + sum(b - a > n for a, b in zip(I, I[1:]))   # các ngày cách nhau dưới n ngày là cùng một đợt
        return {**{k: round(F.count(k) / len(F) * 100) for k in "udf"}, "n": len(I), "ep": ep, "med": rnd(r[len(r) // 2], 3), "lo": rnd(r[len(r) // 10], 3), "hi": rnd(r[-1 - len(r) // 10], 3)}
    I, now = range(ma, len(p) - n), state(len(p) - 1)
    S = {i: state(i) for i in I}
    return {"x": x * 100, "days": n, "p": p[-1], "tr": int(now[0]), "mv": now[1], "all": count(list(I)),
            "both": count([i for i in I if S[i] == now]), "one": count([i for i in I if S[i][0] == now[0]])}


def ages(X):
    """Mỗi nhóm tuổi: [tên, số BTC, giá vốn trung bình]. Gộp nhiều chuỗi thì cân theo số coin."""
    out, v = [], lambda a, k: next((y for y in reversed(X[f"age_{a}_{k}"]) if y is not None), 0)
    for n, L in AGE:
        s = sum(v(a, "supply") for a in L)
        out.append([n, rnd(s), rnd(sum(v(a, "supply") * v(a, "realized_price") for a in L) / s) if s else None])
    return out


def btc(get):
    coh = [x for _, L in COH for x in L]
    wd, W = bitview(get, list(dict.fromkeys([*WEEK.values(), *coh])), "week1", "2012-01-01")
    dd, X = bitview(get, list(dict.fromkeys([*DAYS.values(), *coh])), "day1", (date.today() - timedelta(days=800)).isoformat())
    _, C = bitview(get, [f"cost_basis_by_coin_{'median' if k == 50 else f'p{k}'}" for k in CB], "day1", (date.today() - timedelta(days=2)).isoformat())
    w, d = {k: W[s] for k, s in WEEK.items()}, {k: X[s] for k, s in DAYS.items()}
    if not w["p"][-1] or len(wd) < 700 or len(dd) < 700:
        raise RuntimeError("Bitview trả thiếu")
    now = time.strftime("%Y-%m-%d", time.gmtime())
    done = -1 if dd[-1] == now else None                   # bỏ ngày chưa xong ở các chỉ số tính trọn ngày
    out = {"wd": wd, "w": {k: [rnd(x) for x in v] for k, v in w.items()}, "d0": dd[0], "d": {k: [rnd(x, 6) for x in v[:done]] for k, v in d.items()}}
    R = {k: ranks(w[k], 208, 156) for k in SCORE["btc"]}
    # Hôm nay: so giá trị ngày mới nhất với 208 tuần gần nhất
    cur = {k: sum(y < d[k][-1] for y in w[k][-208:] if y is not None) / 207 * 100 if k in d and d[k][-1] is not None else R[k][-1] for k in SCORE["btc"]}
    s = blend(list(R.values()), 4)
    out |= {"score": [rnd(x, 3) for x in s], "now": round(min(100, mean(min(100, x) for x in cur.values()))), "rk": {k: round(min(100, x)) for k, x in cur.items()},
            "bt": table(s, w["p"], 52, 8, wd), "ibt": {k: table(r, w["p"], 52, 8, wd) for k, r in R.items()}, "cb": [[k, rnd(v[-1])] for k, v in zip(CB, C.values())]}
    _, L = bitview(get, [DAYS["p"], DAYS["rp"]], "day1", "2014-10-01")
    Q = [(a, b) for a, b in zip(L[DAYS["p"]], L[DAYS["rp"]]) if a and b][:done]
    out["sc"] = {"from": "2014-10-01", **ahead([a for a, _ in Q], [b for _, b in Q])}
    _, A = bitview(get, [f"age_{a}_{k}" for _, L in AGE for a in L for k in ("realized_price", "supply")], "day1", (date.today() - timedelta(days=2)).isoformat())
    out["age"] = ages(A)
    # Nhóm ví
    add = lambda D, L: [sum(z) for z in zip(*(D[x] for x in L))]
    G, T, wt = [], [], []
    for n, L in COH:
        a, b = add(X, L), add(W, L)
        G.append({"n": n, "now": rnd(a[-1], 7), "d30": rnd(a[-1] - a[-31], 4), "d90": rnd(a[-1] - a[-91], 4), "t": [rnd(x, 3) for x in trend(a, 30, 365)[-364:]],
                  "ch": [rnd(y - x, 5) for x, y in zip(a[:done], a[1:done])][-371:]})   # đổi mỗi ngày, bỏ ngày chưa xong; ngày cuối là d0 + số ngày của d
        T.append(trend(b, 4, 52))
        wt.append(b)
    mix = lambda t, s: [None if any(x[i] is None for x in t) else sum(x[i] * y[i] for x, y in zip(t, s)) / sum(y[i] for y in s) for i in range(len(t[0]))]
    ds = [add(X, L)[-364:] for _, L in COH]
    week = mix(T[:5], wt[:5])
    pct = [None if x is None else x * 100 for x in week]
    out["coh"] = {"t1": dd[-1], "g": G, "all": [rnd(x, 3) for x in mix([g["t"] for g in G[:5]], ds[:5])], "w": [rnd(x, 3) for x in week], "bt13": table(pct, w["p"], 13, 4, wd), "bt52": table(pct, w["p"], 52, 8, wd)}
    return out


def coinmetrics(get, asset, metrics, start):
    rows = get(f"{CM}&assets={asset}&metrics={','.join(metrics)}&start_time={start}", 2)["data"]
    rows = [r for r in rows if r.get("PriceUSD")]
    f = lambda r, m: float(r[m]) if r.get(m) is not None else None
    return [r["time"][:10] for r in rows], {m: [f(r, m) for r in rows] for m in metrics}


def chain(get, name):
    """Stablecoin, TVL, khối lượng DEX và phí của một chain, theo tuần trong 3 năm."""
    q, r, wk = lambda f: get(f, 2), {}, lambda a: [rnd(x) for x in a[-1092:][::-7][::-1]]
    r["st"] = wk([sum((x.get("totalCirculatingUSD") or {}).values()) for x in q(f"https://stablecoins.llama.fi/stablecoincharts/{name}")])
    r["tvl"] = wk([x["tvl"] for x in q(f"https://api.llama.fi/v2/historicalChainTvl/{name}")])
    for k, u in (("dex", "dexs"), ("fee", "fees")):
        a = [x[1] or 0 for x in q(f"https://api.llama.fi/overview/{u}/{name}?excludeTotalDataChartBreakdown=true")["totalDataChart"]][:-1]
        r[k] = [rnd(sum(a[i - 7:i])) for i in range(len(a), 6, -7)][:156][::-1]
    return r


def position(p, M, keys, days):
    """Điểm chu kỳ theo tuần từ các chuỗi ngày. Tuần lấy mỗi 7 ngày tính lùi từ hôm nay."""
    wk = lambda a: a[::-7][::-1]
    W, wp, wd = {k: wk(M[k]) for k in keys}, wk(p), wk(days)
    R = {k: ranks(v, 208, 104) for k, v in W.items()}
    s = blend(list(R.values()))
    return {"score": [rnd(x, 3) for x in s], "wp": [rnd(x) for x in wp], "wd": wd, "now": None if s[-1] is None else round(s[-1]), "rk": {k: None if r[-1] is None else round(r[-1]) for k, r in R.items()},
            "bt": table(s, wp, 52, 8, wd), "ibt": {k: table(r, wp, 52, 8, wd) for k, r in R.items()}}


def eth(get):
    ds, X = coinmetrics(get, "eth", ["PriceUSD", "CapMVRVCur", "SplyCur", "SplyExNtv", "FlowInExNtv", "FlowOutExNtv", "FeeTotNtv", "AdrActCnt", "TxCnt", "AdrBalCnt"], "2015-08-10")
    p, m = X["PriceUSD"], X["CapMVRVCur"]
    M = price_model(p) | {"mvrv": m}
    o = position(p, M, SCORE["eth"], ds)
    tail = lambda a, n=800: [rnd(x, 6) for x in a[-n:]]
    ss = [x for x in X["SplyCur"] if x is not None]   # dòng của hôm nay có thể chưa có số
    o |= {"last": ds[-1], "d": {"p": tail(p), "mvrv": tail(m), "rp": tail([x / y if y else None for x, y in zip(p, m)]), "ma200": tail(M["ma200"]), "ex": tail(X["SplyExNtv"]),
          "net": tail([a - b if a is not None and b is not None else None for a, b in zip(X["FlowInExNtv"], X["FlowOutExNtv"])], 400), "fee": tail(X["FeeTotNtv"], 400), "adr": tail(X["AdrActCnt"], 400), "tx": tail(X["TxCnt"], 400)},
          "cur": {k: rnd(M[k][-1]) for k in SCORE["eth"]}, "sup": ss[-1], "infl": round((ss[-1] / ss[-366] - 1) * 100, 2)}
    o["mw"] = [rnd(x, 4) for x in m[::-7][::-1]]
    return o


def ethstake(get):
    u = "https://ultrasound.money/api/v2/fees/"
    r, b = get(u + "validator-rewards", 2), get(u + "burn-sums", 2)
    return {"st": get(u + "effective-balance-sum", 2)["sum"] / 1e9, "apr": round(sum(x["apr"] for x in r.values()) * 100, 2), "burn30": b["d30"]["sum"]["eth"],
            "iss30": round(r["issuance"]["apr"] * get(u + "effective-balance-sum", 2)["sum"] / 1e9 / 365 * 30)}


def rpc(method, *params):
    q = urllib.request.Request("https://api.mainnet-beta.solana.com", json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    for k in range(3):
        try:
            with urllib.request.urlopen(q, timeout=30) as r:
                return json.loads(r.read())["result"]
        except Exception:
            if k == 2:
                raise
            time.sleep(6 * (k + 1))


def sol(get):
    ds, X = coinmetrics(get, "sol", ["PriceUSD"], "2020-04-01")
    p = X["PriceUSD"]
    M = price_model(p)
    o = position(p, M, SCORE["sol"], ds)
    return o | {"last": ds[-1], "d": {"p": [rnd(x, 6) for x in p[-800:]], "ma200": [rnd(x) for x in M["ma200"][-800:]]}, "cur": {k: rnd(M[k][-1]) for k in SCORE["sol"]}}


def solnet():
    s = rpc("getSupply", {"excludeNonCirculatingAccountsList": True})["value"]
    time.sleep(1)
    v = rpc("getVoteAccounts")
    time.sleep(1)
    f = rpc("getInflationRate")["total"]
    time.sleep(1)
    t = rpc("getRecentPerformanceSamples", 60)
    st = sorted((x["activatedStake"] / 1e9 for x in v["current"]), reverse=True)
    k, acc = 0, 0
    while acc < sum(st) / 3:                              # số validator tối thiểu đủ sức làm nghẽn mạng
        acc += st[k]
        k += 1
    return {"circ": s["circulating"] / 1e9, "tot": s["total"] / 1e9, "st": sum(st), "nv": len(st), "naka": k, "infl": round(f * 100, 2),
            "tps": round(sum(x.get("numNonVoteTransactions") or 0 for x in t) / sum(x["samplePeriodSecs"] for x in t))}


def fear(get):
    """Chỉ số Sợ hãi và Tham lam của alternative.me từ 2018, kèm giá Bitcoin cùng ngày và giá 90 ngày sau mỗi mức."""
    L = {int(x["timestamp"]) // 86400: int(x["value"]) for x in get("https://api.alternative.me/fng/?limit=0", 2)["data"]}
    if len(L) < 1000:
        raise RuntimeError("alternative.me trả thiếu")
    a, z = min(L), max(L)
    dates, X = bitview(get, ["price_close"], "day1", date.fromordinal(a + 719163).isoformat())
    px = {date.fromisoformat(d).toordinal() - 719163: v for d, v in zip(dates, X["price_close"])}
    v, p = [L.get(d) for d in range(a, z + 1)], [px.get(d) for d in range(a, z + 1)]
    F = [(0, 24), (25, 44), (45, 55), (56, 75), (76, 100)]
    return {"d0": a, "v": v, "p": [rnd(x) for x in p], "bt": {"b": [after(v, p, lo, hi, 90, 30) for lo, hi in F], "all": after(v, p, 0, 100, 90, 30)}}


def ratio(e, b):
    """Giá so với Bitcoin, theo tuần, 3 năm."""
    n = min(len(e), len(b), 156)
    return [rnd(x / y) if x and y else None for x, y in zip(e[-n:], b[-n:])]


def update(get, cache, out_dir, warn, say):
    f = cache / "majors.json"
    st, now = json.loads(f.read_text("utf-8")) if f.exists() else {}, time.time()
    at, bad = st.setdefault("at", {}), []
    if DAYS.keys() - st.get("btc", {}).get("d", {}).keys() or WEEK.keys() - st.get("btc", {}).get("w", {}).keys():
        at.pop("btc", None)                                # bản nhớ tạm thiếu chỉ số mới thêm: tải lại ngay
    jobs = (("btc", lambda: btc(get)), ("eth", lambda: eth(get)), ("sol", lambda: sol(get)), ("fng", lambda: fear(get)), ("ethst", lambda: ethstake(get)), ("solnet", solnet),
                  ("ethc", lambda: chain(get, "Ethereum")), ("solc", lambda: chain(get, "Solana")))

    def one(j):
        try:
            st[j[0]], at[j[0]] = j[1](), round(now)
        except Exception as e:
            bad.append(f"{j[0]} ({type(e).__name__}: {str(e)[:60]})")
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [j for j in jobs if now - at.get(j[0], 0) >= FRESH]))
    # Nguồn chỉ cho số hiện tại nên tự ghi mỗi ngày một dòng để dần có lịch sử
    day, h = int(now // 86400), st.setdefault("hist", {})
    if at.get("ethst", 0) >= now - FRESH:
        h.setdefault("eth", {})[str(day)] = [round(st["ethst"]["st"]), st["ethst"]["apr"]]
    if at.get("solnet", 0) >= now - FRESH:
        h.setdefault("sol", {})[str(day)] = [round(st["solnet"]["st"]), st["solnet"]["tps"]]
    if "btc" in st:
        for k in ("eth", "sol"):
            if k in st:
                st[k]["vb"] = ratio(st[k]["wp"], st["btc"]["w"]["p"])
    txt = json.dumps(st, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    f.write_text(txt, "utf-8")
    (out_dir / "majors.json").write_text(txt, "utf-8")
    if bad:
        warn.append("BTC, ETH, SOL: chưa cập nhật được " + ", ".join(bad))
    say("  BTC, ETH, SOL: điểm chu kỳ " + ", ".join(f"{k.upper()} {st[k]['now']}" for k in ("btc", "eth", "sol") if k in st))
