"""Mở khóa token, suy ra từ lượng lưu hành mỗi ngày (vốn hóa chia giá, theo CoinGecko).

Lịch mở khóa chính thức là dữ liệu trả phí, nên ở đây đo ngược: token được mở khóa thì lượng lưu
hành nhảy lên. Bước nhảy lặp lại mỗi tháng thì dự kiến được kỳ sau; mở khóa một lần thì không.
"""
import gzip, json, statistics, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEP = .003     # nhảy từ 0,3% lượng lưu hành trong một ngày
RECLASS = .3    # nhảy từ 30% thường là nguồn đổi cách tính, không phải mở khóa
SLACK = 4       # hai kỳ cách nhau một tháng, xê dịch tối đa 4 ngày
CG = "https://api.coingecko.com/api/v3"


def steps(s):
    """Các bước nhảy [ngày, số token, tỷ lệ]; bỏ bước bị đảo ngược trong 3 ngày (nguồn nhiễu)."""
    d = [(b[0], b[1] - a[1], b[1] / a[1] - 1) for a, b in zip(s, s[1:]) if a[1] and abs(b[1] / a[1] - 1) >= STEP]
    bad = set()
    for i, x in enumerate(d):
        for j in range(i + 1, len(d)):
            y = d[j]
            if y[0] - x[0] > 3:
                break
            if j not in bad and i not in bad and x[1] * y[1] < 0 and abs(x[1] + y[1]) < .2 * abs(x[1]):
                bad |= {i, j}
    return [x for i, x in enumerate(d) if i not in bad]


def month(day, k):
    """Cùng ngày của k tháng sau (k âm là trước), tính theo số ngày từ 1970."""
    t = time.gmtime(day * 86400)
    m = t.tm_year * 12 + t.tm_mon - 1 + k
    y, m = divmod(m, 12)
    last = [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m]
    import calendar
    return calendar.timegm((y, m + 1, min(t.tm_mday, last), 0, 0, 0)) // 86400


def upcoming(st, today):
    """Kỳ dự kiến [ngày, số token, đã lặp mấy tháng liền] từ các bước nhảy lặp mỗi tháng."""
    L = [x for x in st if x[2] > 0]     # bước quá lớn vẫn giữ nhịp tháng, chỉ không dùng để đoán lượng
    used, out = set(), []
    for i in range(len(L) - 1, -1, -1):
        if i in used or L[i][2] >= RECLASS or today - L[i][0] > 31 + SLACK:
            continue
        chain, cur = [i], L[i][0]
        while True:
            want = month(cur, -1)
            c = [j for j in range(len(L)) if j not in used and j not in chain and abs(L[j][0] - want) <= SLACK]
            if not c:
                break
            j = min(c, key=lambda j: abs(L[j][0] - want))
            chain.append(j)
            cur = L[j][0]
        if len(chain) < 4:     # mới lặp 3 tháng thì thử lại chỉ đúng khoảng một phần ba
            continue
        used |= set(chain)
        # Ngày: trung vị ngày trong tháng của các kỳ gần đây; lượng: số nhỏ hơn của 2 kỳ gần nhất
        off = statistics.median([L[j][0] - month(L[i][0], -n) for n, j in enumerate(chain[:4])])
        nxt = month(L[i][0], 1) + round(off)
        # Có dự án mở khóa mỗi 1, 2 hoặc 4 tuần chứ không theo ngày trong tháng
        if all(abs(L[a][0] - L[b][0] - 28) <= 1 for a, b in zip(chain[:4], chain[1:4])):
            nxt = L[i][0] + 28
        if nxt >= today - 1:
            out.append([max(nxt, today), min(L[j][1] for j in chain[:2] if L[j][2] < RECLASS), len(chain)])
    return sorted(out)


def backtest(series):
    """Đứng ở từng thời điểm quá khứ, dự kiến kỳ kế tiếp rồi so với điều đã xảy ra."""
    n = hit = 0
    err = []
    for s in series:
        if len(s) < 200:
            continue
        for back in range(35, 190, 30):
            now = s[-1][0] - back
            past = [x for x in s if x[0] <= now]
            real = [x for x in steps(s) if x[0] > now and 0 < x[2] < RECLASS]
            for day, amt, _ in upcoming(steps(past), now):
                if day + SLACK > s[-1][0]:
                    continue
                n += 1
                m = [x for x in real if abs(x[0] - day) <= SLACK]
                if m:
                    hit += 1
                    err.append(abs(min(m, key=lambda x: abs(x[1] - amt))[1] / amt - 1))
    return {"n": n, "hit": hit, "err": round(statistics.median(err) * 100) if err else None}


def update(tokens, get, cache, out_dir, warn, say, budget=60):
    f, seed = cache / "supply.json", ROOT / "supply_seed.json.gz"
    st = json.loads(f.read_text("utf-8")) if f.exists() else {}
    if seed.exists():
        st = json.loads(gzip.decompress(seed.read_bytes())) | st
    st = {k: v for k, v in st.items() if isinstance(v, dict) and v.get("s")}      # một mục hỏng không được làm hỏng cả phần này
    t0, today = time.time(), int(time.time() // 86400)
    need = sorted((t for t in tokens if t["id"] not in st or today - st[t["id"]]["f"] > 30),
                  key=lambda t: (t["id"] in st, -t["mc"]))
    got = 0
    for t in need:
        if time.time() - t0 > budget:
            break
        try:
            d = get(f"{CG}/coins/{t['id']}/market_chart?vs_currency=usd&days=365&interval=daily", 1)
        except Exception:
            break   # bị giới hạn tốc độ thì để lượt sau tải tiếp
        s = {int(p[0] // 864e5): float(f"{m[1] / p[1]:.7g}") for p, m in zip(d["prices"], d["market_caps"]) if p[1] and m[1]}
        if s:
            st[t["id"]] = {"f": today, "s": sorted(s.items())}
            got += 1
        time.sleep(2.2)
    res = {}
    for t in tokens:
        x = st.get(t["id"])
        if not x:
            continue
        s = [list(p) for p in x["s"] if p[0] < today]
        if t["p"] and t["mc"]:
            s.append([today, float(f"{t['mc'] / t['p']:.7g}")])   # hôm nay lấy từ bảng vốn hóa, khỏi gọi thêm
        x["s"] = s = s[-400:]
        k = steps(s)
        ch = lambda n: next(((s[-1][1] / b - 1) * 100 for d, b in reversed(s) if d <= today - n and b), None)
        res[t["id"]] = {"c": [None if ch(n) is None else round(ch(n), 2) for n in (7, 30, 90, 360)],
                        "k": [[d, round(a), round(p * 100, 2)] for d, a, p in k][-30:],
                        "n": [[d, round(a), m] for d, a, m in upcoming(k, today)],
                        "s": [round(v) for _, v in s[::-7][:53]][::-1]}
    f.write_text(json.dumps(st, separators=(",", ":")), "utf-8")
    bt = backtest([x["s"] for x in st.values()])
    say(f"  Mở khóa: {len(res)}/{len(tokens)} token (tải thêm {got}), {sum(bool(r['n']) for r in res.values())} token có kỳ dự kiến; "
        f"thử lại quá khứ đúng {bt['hit']}/{bt['n']}, lệch lượng {bt['err']}%")
    (out_dir / "unlock.json").write_text(json.dumps({"day": today, "all": len(tokens), "bt": bt, "t": res}, separators=(",", ":")), "utf-8")
