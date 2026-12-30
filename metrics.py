"""Các phép tính của KBA Crypto. Chỉ dùng nến NGÀY đã đóng.

Mỗi nến: (ngày, mở, cao, thấp, đóng, khối lượng USD, khối lượng mua chủ động USD)
Quy tắc: giá trị ngày d chỉ dùng dữ liệu tới hết ngày d (không nhìn trước tương lai).
"""
import math
from statistics import mean, median, pstdev

DAY = 86_400_000
MIN_DAYS = 60          # token mới hơn mức này không được chấm điểm


def lin(x, lo, hi):
    """Đưa x từ khoảng [lo, hi] về 0–100, cắt ở hai đầu."""
    return max(0.0, min(100.0, (x - lo) / (hi - lo) * 100))


def ema(xs, n):
    k, out, e = 2 / (n + 1), [], xs[0]
    for x in xs:
        e += k * (x - e)
        out.append(e)
    return out


def rsi(closes, n=14):
    """RSI kiểu Wilder; None khi chưa đủ dữ liệu."""
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    d = [b - a for a, b in zip(closes, closes[1:])]
    up = sum(max(x, 0) for x in d[:n]) / n
    dn = sum(max(-x, 0) for x in d[:n]) / n
    for i in range(n, len(closes)):
        if i > n:
            up = (up * (n - 1) + max(d[i - 1], 0)) / n
            dn = (dn * (n - 1) + max(-d[i - 1], 0)) / n
        out[i] = 50.0 if up + dn == 0 else 100 * up / (up + dn)
    return out


def net_flow(vol, buy):
    """Mua chủ động trừ bán chủ động (USD)."""
    return 2 * buy - vol


def spikes(vols, nets, look=30):
    """Ngày 'đột biến dòng tiền': khối lượng VÀ tỷ lệ mua ròng cùng cao bất thường
    so với 30 ngày TRƯỚC đó, và lực mua chủ động lớn hơn lực bán."""
    out = [False] * len(vols)
    lv = [math.log(v) if v > 0 else 0.0 for v in vols]
    ratio = [n / v if v > 0 else 0.0 for n, v in zip(nets, vols)]
    for i in range(look, len(vols)):
        a, b = lv[i - look:i], ratio[i - look:i]
        sa, sb = pstdev(a), pstdev(b)
        if sa == 0 or sb == 0 or nets[i] <= 0:
            continue
        out[i] = (lv[i] - mean(a)) / sa >= 1.5 and (ratio[i] - mean(b)) / sb >= 1.0
    return out


def indicators(candles):
    c = [k[4] for k in candles]
    v = [k[5] for k in candles]
    n = [net_flow(k[5], k[6]) for k in candles]
    return {"c": c, "h": [k[2] for k in candles], "l": [k[3] for k in candles], "v": v, "n": n,
            "e20": ema(c, 20), "e50": ema(c, 50), "rsi": rsi(c),
            "r": [0.0] + [b / a - 1 for a, b in zip(c, c[1:])],
            "sp": spikes(v, n)}


def risk_raw(ind, i):
    """Ba số gốc của điểm rủi ro: độ lệch chuẩn của mức đổi giá mỗi ngày (30 ngày), mức giảm từ đỉnh 90 ngày, khối lượng trung bình một ngày."""
    c = ind["c"]
    return (pstdev(ind["r"][i - 29:i + 1]) or 1e-9, 1 - c[i] / max(ind["h"][max(0, i - 89):i + 1]), sum(ind["v"][i - 29:i + 1]) / 30)


def risk_of(sd, dd, vol):
    """Điểm rủi ro 0–100 và điểm của ba phần: biến động (40%), đã rơi từ đỉnh (30%), khó mua bán (30%)."""
    p = [lin(sd * 365 ** .5, .4, 1.6), lin(dd, .1, .7), 100 - lin(math.log10(max(vol, 1)), 5.3, 8)]
    return .4 * p[0] + .3 * p[1] + .3 * p[2], p


def risk_cuts(xs):
    """Bốn mốc chia các coin thành năm nhóm rủi ro bằng nhau."""
    o = sorted(xs)
    return [o[len(o) * q // 5] for q in range(1, 5)] if len(o) >= 50 else []


def risk_check(panel, days, horizon=7, drop=.2):
    """Nhóm rủi ro cao có hay rơi mạnh hơn thật không. Mỗi `horizon` ngày chia coin thành năm nhóm theo điểm rủi ro
    của ngày đó, rồi đếm bao nhiêu phần trăm coin có lúc rơi thêm từ `drop` trong `horizon` ngày SAU đó. Các kỳ không chồng nhau."""
    G, up = [[] for _ in range(5)], 0
    for d in days[-1 - horizon::-horizon]:
        rows = []
        for ind, ix in panel.values():
            i = ix.get(d)
            if i is None or i < MIN_DAYS - 1 or i + horizon >= len(ind["c"]) or sum(ind["v"][i - 29:i + 1]) <= 0:
                continue
            rows.append((risk_of(*risk_raw(ind, i))[0], min(ind["l"][i + 1:i + horizon + 1]) <= ind["c"][i] * (1 - drop)))
        if len(rows) < 50:
            continue
        rows.sort(key=lambda x: x[0])
        for q in range(5):
            z = rows[len(rows) * q // 5:len(rows) * (q + 1) // 5]
            G[q].append(mean(x[1] for x in z) * 100)
        up += G[4][-1] > G[0][-1]
    n = len(G[0])
    return {"h": horizon, "drop": round(drop * 100), "n": n, "up": up, "g": [round(mean(x), 1) for x in G]} if n >= 10 else None


def scores(ind, i):
    """Năm điểm 0–100 tại ngày thứ i. None nếu chưa đủ lịch sử."""
    if i < MIN_DAYS - 1:
        return None
    c, v, n = ind["c"], ind["v"], ind["n"]
    w30 = range(i - 29, i + 1)
    sd = pstdev([ind["r"][j] for j in w30]) or 1e-9
    v30 = sum(v[j] for j in w30)
    if v30 <= 0:
        return None
    # Đà tăng: giá so với EMA20, EMA20 so với EMA50, lợi nhuận 30 ngày (chia cho biến động)
    bull = mean([lin((c[i] / ind["e20"][i] - 1) / sd, -2.5, 2.5),
                 lin((ind["e20"][i] / ind["e50"][i] - 1) / sd, -2.5, 2.5),
                 lin((c[i] / c[i - 30] - 1) / (sd * 30 ** .5), -1.5, 1.5)])
    # Tích lũy: tỷ lệ mua ròng 30 ngày, 7 ngày, và số ngày mua ròng.
    # Mốc 50 là mức giữa thực tế của ~200 token, vì bán chủ động thường nhỉnh hơn mua.
    v7 = sum(v[i - 6:i + 1]) or 1e-9
    accum = (.5 * lin(sum(n[j] for j in w30) / v30, -.055, .045)
             + .25 * lin(sum(n[i - 6:i + 1]) / v7, -.087, .073)
             + .25 * lin(sum(n[j] > 0 for j in w30) / 30, .183, .683))
    # Quá nóng: RSI, khoảng cách tới EMA20, khối lượng 7 ngày so với 30 ngày
    heat = (.4 * lin(ind["rsi"][i], 35, 80)
            + .35 * lin((c[i] / ind["e20"][i] - 1) / sd, 0, 4)
            + .25 * lin((v7 / 7) / (v30 / 30), .8, 2.2))
    risk = risk_of(*risk_raw(ind, i))[0]
    # Độ bền: số ngày giá trên EMA20, đường giá thẳng hay giật, số tuần mua ròng
    path = sum(abs(c[j] - c[j - 1]) for j in w30) or 1e-9
    weeks = sum(sum(n[i - 7 * k - 6:i - 7 * k + 1]) > 0 for k in range(4))
    sust = (.4 * lin(sum(c[j] > ind["e20"][j] for j in w30) / 30, .1, .9)
            + .3 * lin((c[i] - c[i - 30]) / path, -.3, .3)
            + .3 * weeks * 25)
    return {k: round(x, 1) for k, x in
            dict(bull=bull, accum=accum, sust=sust, heat=heat, risk=risk).items()}


def state(s, net30):
    if s["heat"] >= 70:
        return "Quá nóng"
    if s["bull"] >= 60:
        return "Tăng bền" if s["sust"] >= 60 else "Tăng"
    if s["accum"] >= 65 and net30 > 0:
        return "Tích lũy"
    if s["bull"] <= 35:
        return "Giảm"
    return "Trung tính"


def heat_parts(breadth, bull, vol7, vol30):
    """Ba thành phần của Nhiệt thị trường, mỗi phần 0–100: độ rộng, đà giá trung bình, khối lượng 7 ngày so với 30 ngày."""
    return breadth, bull, lin(vol7 / vol30, .5, 1.5)


def market_heat(breadth, bull, vol):
    """Nhiệt thị trường 0–100: 40% độ rộng, 35% đà giá, 25% khối lượng."""
    return round(.4 * breadth + .35 * bull + .25 * vol, 1)


def zones(k4, price, bins=28):
    """Vùng giá tranh chấp: rải khối lượng mỗi nến 4 giờ đều từ giá thấp tới giá cao."""
    if not k4 or price <= 0:
        return []
    lo, hi = min(k[3] for k in k4), max(k[2] for k in k4)
    if hi <= lo:
        return []
    step = (hi - lo) / bins
    buy, tot = [0.0] * bins, [0.0] * bins
    for k in k4:
        a, b = k[3], k[2]
        if b - a < step * 1e-6:
            j = min(bins - 1, int((a - lo) / step))
            tot[j] += k[5]; buy[j] += k[6]
            continue
        for j in range(int((a - lo) / step), min(bins - 1, int((b - lo) / step)) + 1):
            part = (min(b, lo + (j + 1) * step) - max(a, lo + j * step)) / (b - a)
            if part > 0:
                tot[j] += k[5] * part; buy[j] += k[6] * part
    top = max(tot)
    out = []
    for j in range(bins):
        share = buy[j] / tot[j] if tot[j] else .5
        # 100 = khối lượng lớn nhất và mua/bán đúng 50-50
        fight = tot[j] / top * max(0, 1 - abs(share - .5) * 5) * 100
        out.append([lo + j * step, lo + (j + 1) * step, buy[j], tot[j] - buy[j], round(fight, 1)])
    return out


def vwap(ind, a, b):
    """Giá trung bình theo khối lượng USD từ ngày a tới b: tổng USD chia tổng số token."""
    rg = range(max(0, a), b + 1)
    usd = sum(ind["v"][i] for i in rg)
    return usd / sum(ind["v"][i] / ind["c"][i] for i in rg) if usd > 0 else ind["c"][b]


def cap_change(members, w):
    """Thay đổi vốn hóa (%) của một nhóm sau w ngày, giữ nguyên lượng lưu hành hiện nay.
    members: [(vốn hóa hiện tại, chuỗi giá đóng cửa)]; bỏ token chưa đủ w ngày tuổi."""
    now = old = 0
    for mc, c in members:
        if len(c) > w and mc:
            now += mc
            old += mc * c[-1 - w] / c[-1]
    return round((now / old - 1) * 100, 2) if old else None


def rank_ic(xs, ys):
    """Tương quan hạng Spearman (hạng trung bình khi bằng nhau)."""
    def rk(a):
        o, r, i = sorted(range(len(a)), key=a.__getitem__), [0.0] * len(a), 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and a[o[j + 1]] == a[o[i]]:
                j += 1
            for q in range(i, j + 1):
                r[o[q]] = (i + j) / 2
            i = j + 1
        return r
    if len(xs) < 3:
        return None
    a, b = rk(xs), rk(ys)
    ma, mb = mean(a), mean(b)
    den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** .5
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / den if den else None


def backtest(panel, days, horizon=7):
    """Mỗi `horizon` ngày, chia token thành 5 nhóm theo từng điểm rồi đo lợi nhuận
    `horizon` ngày SAU đó, trừ đi mức trung bình của mọi token. Các kỳ không chồng nhau.
    panel: {token: (ind, {ngày: chỉ số})}"""
    keys = ["bull", "accum", "sust", "heat", "risk"]
    acc = {k: {"q": [[] for _ in range(5)], "ic": []} for k in keys}
    dates = days[-1 - horizon::-horizon]
    used = 0
    for d in dates:
        rows = []
        for ind, ix in panel.values():
            i = ix.get(d)
            if i is None or i + horizon >= len(ind["c"]):
                continue
            s = scores(ind, i)
            if s:
                rows.append((s, ind["c"][i + horizon] / ind["c"][i] - 1))
        if len(rows) < 50:
            continue
        used += 1
        avg = mean(r for _, r in rows)
        for k in keys:
            o = sorted(rows, key=lambda x: x[0][k])
            for q in range(5):
                part = o[len(o) * q // 5:len(o) * (q + 1) // 5]
                acc[k]["q"][q].append(mean(r for _, r in part) - avg)
            ic = rank_ic([s[k] for s, _ in rows], [r for _, r in rows])
            if ic is not None:
                acc[k]["ic"].append(ic)
    out = {}
    for k in keys:
        ic = acc[k]["ic"]
        if len(ic) < 5:
            continue
        sd = pstdev(ic) * (len(ic) / (len(ic) - 1)) ** .5
        out[k] = {"q": [round(mean(x) * 100, 2) for x in acc[k]["q"]],
                  "ic": round(mean(ic), 3),
                  "t": round(mean(ic) / (sd / len(ic) ** .5), 2) if sd else 0}
    return {"horizon": horizon, "periods": used, "scores": out}
