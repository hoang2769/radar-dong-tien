"""Phòng thử futures: nhiều cách đánh chạy song song bằng TIỀN GIẢ LẬP trên giá và funding thật của Hyperliquid.

Không đặt lệnh thật và không cần key của sàn. Mỗi nến 4 giờ đóng thì xử lý một lần: đóng lệnh chạm cắt lỗ,
chốt lời hoặc hết hạn, rồi mở lệnh mới. Lệnh đã ghi không bao giờ được sửa lại. Quy tắc của từng cách
đánh được chọn trước theo thông lệ, không dò tham số cho đẹp số quá khứ.
"""
import gzip, json, math, statistics, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HL = "https://api.hyperliquid.xyz/info"
SITE = "https://hoang2769.github.io/radar-dong-tien/data/lab_state.json"
H4, DAY = 14_400_000, 86_400_000
COINS = ("BTC ETH SOL XRP BNB DOGE ADA LINK AVAX LTC SUI TRX AAVE UNI NEAR HYPE kPEPE kSHIB kBONK "
         "ENA WLD ONDO ARB TAO CRV INJ FET ICP ZEC STRK").split()
FEE = .00045                                                            # phí taker mỗi chiều
SLIP = {**dict.fromkeys(("BTC", "ETH"), .0002), **dict.fromkeys(("SOL", "XRP", "BNB", "HYPE", "ZEC"), .0004)}
SEED = ROOT / "lab_seed.json.gz"                                       # chạy lại quá khứ và nến lúc khởi đầu
START, WARM, KEEP = 10_000, 330, 760                                    # vốn mỗi cách, nến khởi động, nến giữ lại
NAMES = {
    "break": "Phá đỉnh 20 ngày", "pull": "Hồi theo xu hướng", "range": "Đảo chiều khi đi ngang",
    "fund": "Ngược đám đông funding", "rs": "Mua mạnh bán yếu", "unlock": "Short trước mở khóa",
    "whale": "Theo cá voi Hyperliquid", "chain": "Theo nạp rút sàn", "meta": "Tổng hợp theo meta", "rand": "Đối chứng ngẫu nhiên",
    "trend": "Trend dài chỉ mua", "swing": "Swing chốt nửa", "gate": "Coin mạnh khi Bitcoin khỏe", "rev": "Đảo chiều 1 tuần", "carry": "Ăn phí funding"}
RISK = {"rs": .005, "meta": .007, "gate": .005, "rev": .005, "carry": .005}                                       # phần vốn chịu mất mỗi lệnh, mặc định 1%
SLOTS = {"rs": 8, "meta": 10, "rev": 8, "carry": 8}


def ema(x, n):
    k, out, e = 2 / (n + 1), [], x[0]
    for v in x:
        e += k * (v - e)
        out.append(e)
    return out


def wilder(x, n):
    out, e = [], x[0]
    for v in x:
        e += (v - e) / n
        out.append(e)
    return out


def indicators(B, F):
    """B: các nến [t,o,h,l,c,v] liền nhau; F: funding cộng trong từng nến."""
    c, h, l = [b[4] for b in B], [b[2] for b in B], [b[3] for b in B]
    n = len(B)
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
    up = [0] + [max(0, c[i] - c[i - 1]) for i in range(1, n)]
    dn = [0] + [max(0, c[i - 1] - c[i]) for i in range(1, n)]
    au, ad = wilder(up, 14), wilder(dn, 14)
    pdm, ndm = [0.0], [0.0]
    for i in range(1, n):
        u, d = h[i] - h[i - 1], l[i - 1] - l[i]
        pdm.append(u if u > d and u > 0 else 0.0)
        ndm.append(d if d > u and d > 0 else 0.0)
    a42, p42, n42 = wilder(tr, 42), wilder(pdm, 42), wilder(ndm, 42)
    dx = [abs(p - q) / (p + q) * 100 if p + q else 0 for p, q in zip(p42, n42)]
    f = [F.get(str(b[0]), F.get(b[0])) for b in B]
    return {"t": [b[0] for b in B], "h": h, "l": l, "c": c, "atr": wilder(tr, 30), "e120": ema(c, 120), "e300": ema(c, 300), "e20": ema(c, 20),
            "rsi": [100 * u / (u + d) if u + d else 50 for u, d in zip(au, ad)], "adx": wilder(dx, 42), "f": f}


def sig_break(I, i, ctx):
    c, a = I["c"][i], I["atr"][i]
    if c > max(I["h"][i - 120:i]):
        return 1, c - 5 * a, None, None, "Vượt đỉnh 20 ngày"
    if c < min(I["l"][i - 120:i]):
        return -1, c + 5 * a, None, None, "Thủng đáy 20 ngày"


def sig_pull(I, i, ctx):
    c, a, r = I["c"][i], I["atr"][i], I["rsi"]
    if I["e120"][i] > I["e300"][i] and c > I["e300"][i] and r[i - 1] < 40 <= r[i]:
        return 1, c - 3 * a, c + 6 * a, 60, "Xu hướng tăng, giá vừa hồi xong"
    if I["e120"][i] < I["e300"][i] and c < I["e300"][i] and r[i - 1] > 60 >= r[i]:
        return -1, c + 3 * a, c - 6 * a, 60, "Xu hướng giảm, giá vừa bật xong"


def sig_range(I, i, ctx):
    if I["adx"][i] >= 20:
        return
    w, c, a = I["c"][i - 59:i + 1], I["c"][i], I["atr"][i]
    m, s = statistics.fmean(w), statistics.pstdev(w)
    if s and abs(c - m) > 2.2 * s and abs(c - m) > 1.5 * a:
        d = -1 if c > m else 1
        return d, c - d * 2.5 * a, m, 30, "Lệch xa vùng giá khi thị trường đi ngang"


def sig_fund(I, i, ctx):
    f = [x for x in I["f"][i - 17:i + 1] if x is not None]
    old = [x for x in I["f"][max(0, i - 360):i + 1] if x is not None]
    if len(f) < 16 or len(old) < 200:
        return
    a, m, s = statistics.fmean(f), statistics.fmean(old), statistics.pstdev(old)
    c, t = I["c"][i], I["atr"][i]
    if a > m + 1.5 * s and a * 2 > .0002 and c < I["e20"][i]:
        return -1, c + 4 * t, c - 6 * t, 42, "Phe long trả phí quá cao, giá bắt đầu yếu"
    if a < m - 1.5 * s and a < 0 and c > I["e20"][i]:
        return 1, c - 4 * t, c + 6 * t, 42, "Phe short trả phí cao, giá bắt đầu khỏe"


def sig_whale(I, i, ctx):
    w = (ctx.get("whale") or {}).get(ctx["coin"])
    if not w or w[0] + w[1] < 3e6 or w[2] + w[3] < 5:
        return
    p, c, a = w[0] / (w[0] + w[1]), I["c"][i], I["atr"][i]
    if p >= .75 or p <= .25:
        d = 1 if p >= .75 else -1
        return d, c - d * 4 * a, c + d * 8 * a, 42, f"Cá voi {max(p, 1 - p) * 100:.0f}% {'long' if d > 0 else 'short'}"


def sig_chain(I, i, ctx):
    r = (ctx.get("chain") or {}).get(ctx["coin"])
    if r is None or abs(r) < .01:
        return
    d, c, a = 1 if r > 0 else -1, I["c"][i], I["atr"][i]
    return d, c - d * 4 * a, c + d * 6 * a, 30, f"{'Rút khỏi' if d > 0 else 'Nạp lên'} sàn {abs(r) * 100:.1f}% lượng trên sàn".replace(".", ",")


def sig_unlock(I, i, ctx):
    u = (ctx.get("unlock") or {}).get(ctx["coin"])
    if u:
        c, a = I["c"][i], I["atr"][i]
        return -1, c + 4 * a, None, (u[0] + 1) * 6, f"Dự kiến mở khóa {u[1]:.1f}% trong {u[0]} ngày".replace(".", ",")


def sig_trend(I, i, ctx):
    """Theo nghiên cứu Catching Crypto Trends: chỉ mua, vào khi giá đóng ngày cao nhất 20 ngày, thoát ở giữa kênh giá."""
    if (I["t"][i] + H4) % DAY:
        return
    D = I["c"][i - 119:i + 1][5::6]                                      # giá đóng 20 ngày
    if D[-1] == max(D):
        return 1, (max(D) + min(D)) / 2, None, None, "Giá đóng ngày cao nhất 20 ngày"


def sig_swing(I, i, ctx):
    """Kiểu Qullamaggie: coin đang mạnh, đi ngang siết lại rồi phá lên; cắt lỗ sát, chốt nửa sau 4 ngày."""
    if ctx["coin"] not in ctx.get("strong", ()):
        return
    c, a = I["c"][i], I["atr"][i]
    hi, lo = max(I["h"][i - 60:i]), min(I["l"][i - 60:i])
    if c > hi and hi - lo < max(I["h"][i - 180:i - 60]) - min(I["l"][i - 180:i - 60]):
        return 1, max(min(I["l"][i - 5:i + 1]), c - 2.45 * a), None, None, "Coin mạnh phá vùng đi ngang"


def sig_rand(I, i, ctx):
    x = (hash_(ctx["coin"], I["t"][i]) % 10_000) / 10_000
    if x < .012:
        d, c, a = 1 if x < .006 else -1, I["c"][i], I["atr"][i]
        return d, c - d * 3 * a, c + d * 6 * a, 42, "Tung đồng xu"


def hash_(s, t):
    x = 2166136261
    for ch in f"{s}{t}":
        x = (x ^ ord(ch)) * 16777619 & 0xffffffff
    x ^= x >> 15
    return x * 2246822519 & 0xffffffff


SIG = {"break": sig_break, "pull": sig_pull, "range": sig_range, "fund": sig_fund, "unlock": sig_unlock,
       "whale": sig_whale, "chain": sig_chain, "rand": sig_rand, "trend": sig_trend, "swing": sig_swing}
ORDER = ["break", "pull", "range", "fund", "rs", "unlock", "whale", "chain", "rand", "meta", "trend", "swing", "gate", "rev", "carry"]   # chỉ thêm vào cuối: đường vốn lưu theo thứ tự này


def regime(I, i):
    """Nhãn trạng thái thị trường để thống kê, không dùng để vào lệnh."""
    c, a, b = I["c"][i], I["e120"][i], I["e300"][i]
    return "up" if c > b and a > b else "down" if c < b and a < b else "side"


def fresh():
    return {"last": 0, "live": 0, "s": {k: {"eq": START, "pos": [], "cool": {}} for k in ORDER},
            "trades": [], "curve": {}, "on": [], "days": []}


def close(st, k, p, t, px, why):
    s = st["s"][k]
    x = px * (1 - p["s"] * SLIP.get(p["c"], .001))
    pnl = p["q"] * (x - p["e"]) * p["s"] - p["fee"] - p["q"] * x * FEE - p["f"] + p.get("got", 0)
    s["eq"] += pnl
    s["pos"].remove(p)
    s["cool"][p["c"]] = t
    st["trades"].append({"k": k, "c": p["c"], "s": p["s"], "t": p["t"], "t1": t, "e": p["e"], "x": round(x, 10), "sl": p["sl0"], "R": round(pnl / p["r"], 3),
                         "p": round(pnl, 2), "f": round(p["f"], 2), "why": p["why"], "g": p["g"], "end": "Về giá vào" if "got" in p and why == "Cắt lỗ" else why, "live": p["live"], **({"src": p["src"]} if "src" in p else {})})


def half(p, px):
    """Chốt một nửa và dời cắt lỗ về giá vào."""
    x, q = px * (1 - p["s"] * SLIP.get(p["c"], .001)), p["q"] / 2
    p["got"] = q * (x - p["e"]) * p["s"] - q * x * FEE - p["fee"] / 2 - p["f"] / 2
    p["q"], p["fee"], p["f"], p["sl"] = q, p["fee"] / 2, p["f"] / 2, p["e"]


def enter(st, k, coin, t, px, sg, reg, live, src=None):
    s = st["s"][k]
    if len(s["pos"]) >= SLOTS.get(k, 6) or any(p["c"] == coin for p in s["pos"]) or t - s["cool"].get(coin, 0) < 6 * H4 or s["eq"] < START * .3:
        return
    d, sl, tp, bars, why = sg
    e = px * (1 + d * SLIP.get(coin, .001))
    gap = (e - sl) * d / e
    if not .002 < gap < .9:
        return
    room = 3 * s["eq"] - sum(p["q"] * p["e"] for p in s["pos"])
    n = min(s["eq"] * RISK.get(k, .01) / gap, 1.5 * s["eq"], room)       # tổng giá trị lệnh không quá 3 lần vốn
    if n < 50:
        return
    p = {"c": coin, "s": d, "t": t, "e": round(e, 10), "q": n / e, "sl": sl, "sl0": round(sl, 10), "tp": tp, "until": t + bars * H4 if bars else None, "r": n * gap,
         "fee": n * FEE, "f": 0.0, "why": why, "g": reg, "live": live}
    if src:
        p["src"] = src
    s["pos"].append(p)


def step(st, I, ix, T, ctx, live, now_px=None):
    """Xử lý nến mở lúc T vừa đóng. ix[coin] là vị trí nến đó trong chỉ báo I[coin]."""
    end = T + H4
    weak = "BTC" in ix and I["BTC"]["c"][ix["BTC"]] < statistics.fmean(I["BTC"]["c"][max(0, ix["BTC"] - 179):ix["BTC"] + 1])
    # 1. Lệnh đang mở
    for k in ORDER:
        for p in list(st["s"][k]["pos"]):
            c = p["c"]
            if c not in ix:
                continue
            D, i, d, w = I[c], ix[c], p["s"], p.get("src") or k
            o, h, l, cl = D["c"][i - 1], D["h"][i], D["l"][i], D["c"][i]
            p["f"] += p["q"] * cl * d * (D["f"][i] or 0)
            if (l <= p["sl"]) if d > 0 else (h >= p["sl"]):              # chạm cả hai trong một nến thì tính là lỗ
                close(st, k, p, end, min(o, p["sl"]) if d > 0 else max(o, p["sl"]), "Cắt lỗ")
            elif p["tp"] and ((h >= p["tp"]) if d > 0 else (l <= p["tp"])):
                close(st, k, p, end, p["tp"], "Chốt lời")
            elif p["until"] and end >= p["until"]:
                close(st, k, p, end, cl, "Hết hạn")
            elif w == "gate" and weak:
                close(st, k, p, end, cl, "Bitcoin yếu đi")
            elif w == "trend" and end % DAY == 0 and cl < (max(D["c"][i - 119:i + 1][5::6]) + min(D["c"][i - 119:i + 1][5::6])) / 2:
                close(st, k, p, end, cl, "Hết xu hướng")
            elif w == "swing" and "got" in p and cl < statistics.fmean(D["c"][i - 59:i + 1]):
                close(st, k, p, end, cl, "Hết xu hướng")
            elif w == "swing" and "got" not in p and end - p["t"] >= 4 * DAY:
                if cl > p["e"]:
                    half(p, cl)
                else:
                    close(st, k, p, end, cl, "4 ngày không chạy")
            elif w == "break" and ((cl < min(D["l"][i - 60:i])) if d > 0 else (cl > max(D["h"][i - 60:i]))):
                close(st, k, p, end, cl, "Hết xu hướng")
    if "BTC" not in ix:
        return
    reg = regime(I["BTC"], ix["BTC"])
    # 2. Mỗi thứ Hai chọn lại các cách đang ăn: 90 ngày qua có từ 8 lệnh và lãi trung bình dương
    if end % DAY == 0 and time.gmtime(end / 1000).tm_wday == 0 or not st["on"] and end % DAY == 0:
        st["on"] = []
        for k in ORDER:
            R = [x["R"] for x in st["trades"] if x["k"] == k and x["t1"] > end - 90 * DAY]
            if k not in ("meta", "rand") and len(R) >= 8 and statistics.fmean(R) > 0:
                st["on"].append(k)
    # 3. Lệnh mới; lệnh chạy thật lấy giá xấu hơn giữa giá đóng nến và giá lúc xử lý
    def fill(c, d):
        q = I[c]["c"][ix[c]]
        return max(q * d, (now_px or {}).get(c, q) * d) * d
    def go(k, c, sg):
        enter(st, k, c, end, fill(c, sg[0]), sg, reg, live)
        if k in st["on"] and any(p["c"] == c and p["t"] == end for p in st["s"][k]["pos"]):
            enter(st, "meta", c, end, fill(c, sg[0]), sg, reg, live, src=k)
    ok = [c for c in ix if ix[c] >= WARM]
    past = lambda c, n: I[c]["c"][ix[c]] / I[c]["c"][ix[c] - n]
    ctx = {**ctx, "strong": sorted(ok, key=lambda c: -past(c, 168))[:max(1, len(ok) // 5)]}
    for c in ok:
        for k, fn in SIG.items():
            sg = fn(I[c], ix[c], {**ctx, "coin": c})
            if sg:
                go(k, c, sg)
    if end % DAY == 0 and time.gmtime(end / 1000).tm_wday == 0:          # mua mạnh bán yếu, đổi mỗi thứ Hai
        def week(k, rk, d, why):
            for c in rk:
                go(k, c, (d, I[c]["c"][ix[c]] - d * 8 * I[c]["atr"][ix[c]], None, 42, why))
        if len(ok) >= 16:
            rk = sorted(ok, key=lambda c: past(c, 168))
            week("rs", rk[:4], -1, "Yếu nhất 28 ngày")
            week("rs", rk[-4:], 1, "Mạnh nhất 28 ngày")
            if not weak:                                                 # chỉ mua coin mạnh khi Bitcoin trên trung bình 30 ngày
                week("gate", [c for c in rk[-4:] if past(c, 168) > 1], 1, "Coin mạnh, Bitcoin trên trung bình 30 ngày")
            rk = sorted(ok, key=lambda c: past(c, 42))
            week("rev", rk[:4], 1, "Giảm mạnh nhất 7 ngày")
            week("rev", rk[-4:], -1, "Tăng mạnh nhất 7 ngày")
            fr = {c: [x for x in I[c]["f"][ix[c] - 41:ix[c] + 1] if x is not None] for c in ok}
            rk = sorted((c for c in ok if len(fr[c]) >= 36), key=lambda c: statistics.fmean(fr[c]))
            if len(rk) >= 16:
                week("carry", rk[:4], 1, "Phí funding thấp nhất 7 ngày")
                week("carry", rk[-4:], -1, "Phí funding cao nhất 7 ngày")
    # 4. Cuối ngày ghi vốn, tính cả lãi lỗ của lệnh đang mở
    if end % DAY == 0:
        cur = {}
        for k in ORDER:
            s = st["s"][k]
            cur[k] = round(s["eq"] + sum(p["q"] * (I[p["c"]]["c"][ix[p["c"]]] - p["e"]) * p["s"] - p["fee"] - p["f"] + p.get("got", 0) for p in s["pos"] if p["c"] in ix), 1)
        st["curve"][str(end // DAY)] = [cur[k] for k in ORDER]
        if live:
            X = [x for x in st["trades"] if x["live"] and x["t1"] > end - DAY]
            prev = st["curve"].get(str(end // DAY - 1))
            st["days"] = (st["days"] + [{"d": end // DAY - 1, "g": reg, "btc": round((I["BTC"]["c"][ix["BTC"]] / I["BTC"]["c"][ix["BTC"] - 6] - 1) * 100, 2),
                                        "n": len(X), "o": sum(p["t"] > end - DAY for k in ORDER for p in st["s"][k]["pos"]) + sum(x["t"] > end - DAY for x in X),
                                        "p": [round((a / b - 1) * 100, 2) for a, b in zip(st["curve"][str(end // DAY)], prev)] if prev else None, "on": st["on"]}])[-365:]


def upgrade(st, seed):
    """Thêm cách đánh mới vào sổ đang chạy: lấy phần chạy lại quá khứ từ bản khởi đầu, bắt đầu chạy thật từ bây giờ."""
    new = [k for k in ORDER if k not in st["s"]]
    if not new:
        return
    n = len(ORDER) - len(new)
    last = [START] * len(new)
    for d in sorted(st["curve"], key=int):
        if d in seed["curve"]:
            last = seed["curve"][d][n:]
        st["curve"][d] = st["curve"][d][:n] + last
    for d in st["days"]:
        if d["p"]:
            d["p"] = d["p"][:n] + [0.0] * len(new)
    for k in new:
        st["s"][k] = {"eq": seed["s"][k]["eq"], "pos": [], "cool": {}}
        st.setdefault("from", {})[k] = st["last"] + H4
    st["trades"] = sorted(st["trades"] + [x for x in seed["trades"] if x["k"] in new], key=lambda x: x["t1"])


def stats(X, curve=None):
    """Tóm tắt một nhóm lệnh. R = lãi lỗ chia cho số tiền chấp nhận mất của lệnh đó."""
    R = [x["R"] for x in X]
    if not R:
        return {"n": 0}
    m = statistics.fmean(R)
    sd = statistics.stdev(R) if len(R) > 1 else 0
    w, l = sum(r for r in R if r > 0), -sum(r for r in R if r < 0)
    run = worst = 0
    for r in R:
        run = run + 1 if r <= 0 else 0
        worst = max(worst, run)
    out = {"n": len(R), "win": round(sum(r > 0 for r in R) / len(R) * 100), "R": round(m, 3), "pf": round(w / l, 2) if l else None,
           "ci": round(1.96 * sd / math.sqrt(len(R)), 3) if len(R) > 1 else None, "lose": worst}
    if curve:
        top, dd = curve[0], 0
        for v in curve:
            top = max(top, v)
            dd = min(dd, v / top - 1)
        out |= {"ret": round((curve[-1] / curve[0] - 1) * 100, 1), "dd": round(dd * 100, 1)}
    return out


def verdict(k, b, h, lv, rnd, old=None):
    """Xếp hạng để người dùng duyệt. Chạy lại quá khứ đẹp chưa đủ; phải ăn cả khi chạy thật.
    `old`: kết quả đúng luật này trên 2020-2025, giai đoạn không dùng để chọn luật (lab_old.json).
    Muốn được gọi là có triển vọng thì phần lãi ở đó phải vượt sai số thống kê."""
    if k == "rand":
        return "ctrl"
    if b["n"] >= 30 and b["R"] <= 0 and (lv["n"] < 20 or lv["R"] <= 0) or lv["n"] >= 40 and lv["R"] <= 0 or old and old["R"] <= 0 and lv["n"] < 20:
        return "drop"
    if lv["n"] >= 20 and lv["R"] > 0 and (b["n"] < 30 or b["R"] > max(0, rnd)) and (not old or old["R"] > old["ci"]):
        return "ok"
    if b["n"] >= 30 and b["R"] > max(0, rnd) and old and old["R"] > old["ci"]:   # 6 năm vượt sai số là bằng chứng mạnh hơn việc hai nửa của một năm cùng dương
        return "hope"
    return "watch"


def report(st, now):
    old = json.loads((ROOT / "lab_old.json").read_text("utf-8"))
    T, keys = st["trades"], sorted(st["curve"], key=int)
    out = {}
    mid = (T[0]["t"] + st["live"]) / 2 if T else 0
    grp = lambda X, f, V: {v: stats([x for x in X if x[f] == v]) for v in V}
    rnd = stats([x for x in T if x["k"] == "rand" and not x["live"]]).get("R", 0)
    for j, k in enumerate(ORDER):
        X, live0 = [x for x in T if x["k"] == k], st.get("from", {}).get(k, st["live"])
        B, L = [x for x in X if not x["live"]], [x for x in X if x["live"]]
        cb = [st["curve"][d][j] for d in keys if int(d) * DAY <= live0]
        cl = [st["curve"][d][j] for d in keys if int(d) * DAY >= live0 - DAY]
        b, h, lv = stats(B, cb), [stats([x for x in B if x["t"] < mid]), stats([x for x in B if x["t"] >= mid])], stats(L, cl)
        out[k] = {"name": NAMES[k], "from": live0, "b": b, "h": h, "l": lv, "old": old.get(k), "v": verdict(k, b, h, lv, rnd, old.get(k)), "g": grp(X, "g", ("up", "side", "down")), "sd": {"1": stats([x for x in X if x["s"] > 0]), "-1": stats([x for x in X if x["s"] < 0])},
                  "eq": round(st["s"][k]["eq"]), "pos": [{q: p.get(q) for q in ("c", "s", "t", "e", "q", "sl", "tp", "until", "r", "f", "fee", "got", "why", "src", "live")} for p in st["s"][k]["pos"]]}
    return {"at": now, "mix": old["mix"]["y"], "last": st["last"], "live0": st["live"], "k": ORDER, "s": out, "on": st["on"], "reg": st.get("reg"), "days": st["days"][-90:],
            "curve": [[int(d)] + st["curve"][d] for d in keys], "tr": [x for x in T if x["live"]][-400:]}


def post(body):
    r = urllib.request.Request(HL, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    for n in range(6):
        try:
            with urllib.request.urlopen(r, timeout=25) as f:
                x = json.load(f)
            time.sleep(.7)                                               # sàn giới hạn số lần gọi mỗi phút
            return x
        except Exception:
            if n == 5:
                raise
            time.sleep(4 * (n + 1))


def unlocks(sup, day):
    """Token có kỳ mở khóa dự kiến từ 1% trong 2 đến 3 ngày tới, chỉ dùng số biết trước ngày `day`."""
    import supply
    out = {}
    for c, x in sup.items():
        s = [p for p in x if p[0] < day]
        if len(s) > 100:
            for d, a, _ in supply.upcoming(supply.steps(s), day):
                if 2 <= d - day <= 3 and a / s[-1][1] >= .01:
                    out[c] = [d - day, a / s[-1][1] * 100]
    return out


def supplies(tokens, cache):
    f = cache / "supply.json"
    st = json.loads(f.read_text("utf-8")) if f.exists() else {}
    sym = {t["s"]: t["id"] for t in reversed(tokens)}
    key = lambda c: sym.get(c) or (sym.get(c[1:]) if c[0] == "k" else None)
    return {c: st[key(c)]["s"] for c in COINS if key(c) in st}


def context(oc, tokens):
    """Tín hiệu chỉ có lúc chạy thật: cá voi Hyperliquid và nạp rút sàn."""
    sym = {t["id"]: t["s"] for t in tokens}
    flow = {}
    for i, f in ((oc.get("flow") or {}).get("t") or {}).items():
        if "ch" not in f and sym.get(i) in COINS and f.get("res", 0) > 1e7 and abs(f["o"] - f["i"]) >= 5e5:
            flow[sym[i]] = (f["o"] - f["i"]) / f["res"]
    return {"whale": {c[0]: c[1:5] for c in ((oc.get("hl") or {}).get("c") or [])}, "chain": flow}


def load(cache):
    """Sổ lệnh: bộ nhớ đệm, rồi tới bản đang có trên trang, cuối cùng là bản khởi đầu kèm mã nguồn."""
    f, L = cache / "lab_state.json", []
    if f.exists():
        return json.loads(f.read_text("utf-8"))
    try:
        with urllib.request.urlopen(SITE, timeout=25) as r:
            L.append(json.load(r))
    except Exception:
        pass
    if SEED.exists():
        L.append(json.loads(gzip.decompress(SEED.read_bytes()))["st"])
    return max(L, key=lambda s: s["last"]) if L else None


def update(tokens, cache, out_dir, warn, say):
    st = load(cache)
    if not st:
        return
    if set(ORDER) - set(st["s"]):
        upgrade(st, json.loads(gzip.decompress(SEED.read_bytes()))["st"])
    now = int(time.time() * 1000)
    done = now // H4 * H4 - H4                                           # nến mới nhất đã đóng
    if st["last"] < done:
        f = cache / "lab_bars.json"
        M = json.loads(f.read_text("utf-8")) if f.exists() else json.loads(gzip.decompress(SEED.read_bytes()))["bars"]
        def one(c):
            B, F = M["k"].get(c, []), M["f"].get(c, {})
            t0 = max(B[-1][0] + H4 if B else 0, done - KEEP * H4)
            K = post({"type": "candleSnapshot", "req": {"coin": c, "interval": "4h", "startTime": t0, "endTime": now}})
            px = float(K[-1]["c"]) if K else None
            B = (B + [[x["t"]] + [float(x[q]) for q in "ohlcv"] for x in K if t0 <= x["t"] <= done])[-KEEP:]
            f0 = max([int(x) for x in F] or [0]) + H4
            f0 = max(f0, done - 100 * H4)
            while f0 <= done:
                L = post({"type": "fundingHistory", "coin": c, "startTime": f0, "endTime": done + H4 - 1})
                for x in L:
                    q = str(x["time"] // H4 * H4)
                    F[q] = F.get(q, 0) + float(x["fundingRate"])
                if len(L) < 500:
                    break
                f0 = L[-1]["time"] + 1000
            return c, B, {q: F[q] for q in sorted(F, key=int)[-KEEP:]}, px
        PX = {}
        with ThreadPoolExecutor(2) as ex:
            for c, B, F, px in ex.map(one, COINS):
                M["k"][c], M["f"][c], PX[c] = B, F, px
        f.write_text(json.dumps(M, separators=(",", ":")), "utf-8")
        I = {c: indicators(M["k"][c], M["f"][c]) for c in COINS if len(M["k"][c]) > WARM}
        at = {c: {t: i for i, t in enumerate(I[c]["t"])} for c in I}
        o = out_dir / "onchain.json"
        ctx, sup = context(json.loads(o.read_text("utf-8")) if o.exists() else {}, tokens), supplies(tokens, cache)
        for T in range(max(st["last"] + H4, done - 300 * H4), done + 1, H4):
            ix = {c: at[c][T] for c in I if T in at[c]}
            if "BTC" not in ix:                                          # chưa đủ nến thì để lần sau làm tiếp
                break
            c2 = {**(ctx if T == done else {}), "unlock": unlocks(sup, (T + H4) // DAY) if (T + H4) % DAY == 0 else {}}
            step(st, I, ix, T, c2, 1, PX if T == done else None)
            st["last"] = T
            st["reg"] = regime(I["BTC"], ix["BTC"])
        (cache / "lab_state.json").write_text(json.dumps(st, separators=(",", ":")), "utf-8")
    (out_dir / "lab_state.json").write_text(json.dumps(st, separators=(",", ":")), "utf-8")
    (out_dir / "lab.json").write_text(json.dumps(report(st, now), ensure_ascii=False, separators=(",", ":")), "utf-8")
    say(f"  Phòng thử futures: {sum(x['live'] for x in st['trades'])} lệnh chạy thật đã đóng, {sum(len(s['pos']) for s in st['s'].values())} đang mở")
