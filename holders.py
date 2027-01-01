"""Ai đang nắm token: 100 ví lớn nhất mỗi token, chụp mỗi ngày một lần rồi so với các ngày trước.

Nguồn: Ethplorer và Binplorer (khóa chung "freekey" cho 20 lượt mỗi phút, 100 lượt mỗi giờ), nên mỗi lần chạy
chỉ làm mới một số token. Có khóa riêng miễn phí thì đặt vào ETHPLORER_KEY để nhanh hơn. Loại ví tự nhận ra từ ba thứ kiểm được: danh sách ví sàn công bố, nhãn công khai,
và địa chỉ có mã hợp đồng hay không. Ví thường nằm trong top của nhiều token cùng lúc thì nhiều khả năng là
ví sàn chưa có nhãn, bên lưu ký hoặc tạo lập thị trường, nên tách riêng chứ không gọi là cá voi.
"""
import json, os, re, time, urllib.error, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = {"ethereum": "https://api.ethplorer.io", "binance-smart-chain": "https://api.binplorer.com"}
SCAN = {"ethereum": "https://etherscan.io/address/", "binance-smart-chain": "https://bscscan.com/address/"}
BURN = {"0x" + "0" * 40, "0x000000000000000000000000000000000000dead", "0x" + "0" * 39 + "1", "0xdead000000000000000042069420694206942069"}
KEEP, TOP, MANY = 9, 100, 6    # số ngày giữ, số ví đem so, nằm trong top từ ngần này token là "ví nhiều coin"
RANK = (10, 30, 60, 100)       # chia ví theo thứ hạng: 1–10, 11–30, 31–60, 61–100
KEY = os.environ.get("ETHPLORER_KEY") or "freekey"
STEP = 3.2 if KEY == "freekey" else .4   # giây giữa hai lượt gọi, theo giới hạn của từng loại khóa
SOI = set(json.loads((ROOT / "soi.json").read_text("utf-8")))   # coin soi kỹ: số người giữ hỏi mỗi ngày
SPAN = 75                      # mỗi lần chạy dùng tối đa ngần này giây


HITS = []                      # lúc gọi từng lượt; gom.py dùng chung hạn mức nên cần biết đã dùng bao nhiêu


def fetch(url):
    for n in range(3):
        HITS.append(round(time.time()))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or n == 2:
                raise
            time.sleep(6 * (n + 1))


def kind(a, own, lab, code, many):
    """Trả về (loại, tên). Thứ tự quan trọng: có tên thì tin tên trước."""
    if a in own:
        return "san", own[a]
    if a in lab["fund"]:
        return "quy", lab["fund"][a]
    if a in lab["other"]:
        return "hd", lab["other"][a]
    if code.get(a, 1):                                    # chưa đọc được mã thì coi như hợp đồng, để khỏi gọi nhầm là cá voi
        return "hd", ""
    return ("nhieu", "") if a in many else ("lon", "")


def same(a, b):
    """Hai bản chụp có thể dài ngắn khác nhau; cắt về cùng số ví để so cho công bằng. Bản chụp luôn xếp từ lớn tới nhỏ."""
    n = min(len(a), len(b))
    return dict(list(a.items())[:n]), dict(list(b.items())[:n])


def moves(a, b):
    """Từng ví đổi bao nhiêu: {ví: (đổi, hạng cũ, hạng mới)}. Ví vừa vào hoặc vừa rời danh sách chỉ biết nó
    không vượt ví cuối danh sách, nên lấy ví cuối làm mốc: con số là mức đổi ít nhất, không phải đoán thêm."""
    a, b = same(a, b)
    if not a:
        return {}
    ra, rb, la, lb = {k: i + 1 for i, k in enumerate(a)}, {k: i + 1 for i, k in enumerate(b)}, min(a.values()), min(b.values())
    return {k: (b.get(k, min(lb, a.get(k, lb))) - a.get(k, min(la, b.get(k, la))), ra.get(k), rb.get(k)) for k in {**a, **b}}


def by_rank(M, K):
    """Cộng phần thay đổi của ví lớn theo nhóm thứ hạng."""
    g = [0] * len(RANK)
    for k, (d, x, y) in M.items():
        if K.get(k) == "lon":
            g[next((i for i, r in enumerate(RANK) if (x or y) <= r), -1)] += d
    return [round(x, 3) for x in g]


def groups(M, K, least=.01, near=.03, n=3):
    """Từ `n` ví lớn trở lên cùng tăng hoặc cùng giảm một lượng gần bằng nhau (lệch dưới 3%): có thể cùng một chủ. [[số ví, tổng], …]"""
    out = []
    for s in (1, -1):
        L, c = sorted(d * s for k, (d, x, y) in M.items() if x and y and K.get(k) == "lon" and d * s >= least), []
        for v in [*L, float("inf")]:
            if c and v > c[0] * (1 + near):
                if len(c) >= n:
                    out.append([len(c), round(sum(c) * s, 3)])
                c = []
            c.append(v)
    return sorted(out, key=lambda x: -abs(x[1]))[:4]


def compare(days, today, K):
    """Phần ví lớn nắm hôm nay trừ hôm cũ nhất trong 7 ngày. Hai ngày cùng lấy TOP ví đầu, cùng cách xếp loại."""
    L = sorted(d for d in days if today - 7 <= d < today)
    if not L or today not in days:
        return None
    a, b = same(days[L[0]], days[today])
    big = lambda s: sum(v for k, v in s.items() if K.get(k) == "lon")
    both = [(a[k], b[k]) for k in a if k in b and K.get(k) == "lon" and a[k]]
    return {"n": today - L[0], "d": round(big(b) - big(a), 3), "up": sum(y > x * 1.01 for x, y in both), "dn": sum(y < x * .99 for x, y in both)}


def supplies(cand, rpc, post, old, now):
    """Tổng cung đọc thẳng từ hợp đồng, một lượt hỏi được cả trăm token: {id: [tổng cung thô, số lẻ, lúc hỏi]}."""
    L = [(i, a) for i, a in cand if now - old.get(i, [0, 0, 0])[2] > 2 * 86400]
    for k in range(0, len(L), 50):
        P, R = L[k:k + 50], {}
        try:
            for x in post(rpc, [{"jsonrpc": "2.0", "id": 2 * j + q, "method": "eth_call", "params": [{"to": a, "data": sig}, "latest"]}
                                for j, (_, a) in enumerate(P) for q, sig in enumerate(("0x18160ddd", "0x313ce567"))]):
                R[x["id"]] = int(x.get("result") or "0x0", 16) if len(x.get("result") or "") > 2 else 0
        except Exception:
            continue
        for j, (i, _) in enumerate(P):
            if R.get(2 * j):
                old[i] = [str(R[2 * j]), R.get(2 * j + 1, 0), now]
    return old


def update(tokens, plat, post, rpc, cache, out_dir, say, n=20 if KEY == "freekey" else 80):
    f = cache / "holders.json"
    st = json.loads(f.read_text("utf-8")) if f.exists() else {"t": {}, "code": {}}
    today, now, H = int(time.time() // 86400), time.time(), st["t"]
    ok = lambda i, c: re.fullmatch(r"0x[0-9a-fA-F]{40}", (plat.get(i) or {}).get(c) or "")

    px = [t for t in tokens if t.get("mc") and t.get("p")]
    S = st.setdefault("sup", {})
    for c in API:
        S[c] = supplies([(t["id"], plat[t["id"]][c]) for t in px if ok(t["id"], c)], rpc[c], post, S.get(c, {}), now)

    def chain(t):                                          # chain nào chứa phần lớn nguồn cung; coin chỉ có bản nhỏ ở đây thì bỏ, khỏi tốn lượt
        bad = H.get(t["id"], {}).get("bad", {})
        most = lambda c: (x := S[c].get(t["id"])) and int(x[0]) / 10 ** x[1] * t["p"] >= .5 * t["mc"]
        return next((c for c in API if ok(t["id"], c) and most(c) and now - bad.get(c, 0) > 10 * 86400), None)
    short = lambda t: KEY != "freekey" and not H.get(t["id"], {}).get("long")   # vừa có khóa riêng: lấy lại danh sách dài ngay, khỏi chờ hôm sau
    todo = [t for t in px if chain(t) and (short(t) or str(today) not in H.get(t["id"], {}).get("d", {})
            and now - H.get(t["id"], {}).get("t", 0) > 14 * 3600)]
    todo = sorted(todo, key=lambda t: (not short(t), 0 if short(t) else H.get(t["id"], {}).get("t", 0), -t["mc"]))[:n]

    why = []

    def side(c):                                           # hai trang khác máy chủ nên chạy song song, mỗi trang vẫn giữ nhịp riêng
        done, miss, t0 = 0, 0, time.time()
        for t in [t for t in todo if chain(t) == c]:
            if time.time() - t0 > SPAN:
                break
            a, h = plat[t["id"]][c].lower(), H.setdefault(t["id"], {})
            try:
                sup, dec = int(S[c][t["id"]][0]), S[c][t["id"]][1]
                L = fetch(f"{API[c]}/getTopTokenHolders/{a}?apiKey={KEY}&limit={100 if KEY == 'freekey' else 1000}").get("holders", [])
                time.sleep(STEP)
            except Exception as e:
                why.append(str(getattr(e, "code", type(e).__name__)))
                miss += 1
                if miss >= 3:                              # hết lượt thì để lần sau
                    break
                continue
            W = [(x["address"].lower(), float(x["rawBalance"]) / sup) for x in L]
            live = 1 - sum(s for x, s in W if x in BURN)
            # Phần lớn nguồn cung ở chain khác thì danh sách này không đại diện được
            if len(W) < 20 or live <= .001 or sup / 10 ** dec * live * t["p"] < .5 * t["mc"]:
                h.setdefault("bad", {})[c] = now
                continue
            W = sorted(((x, round(s / live * 100, 4)) for x, s in W if x not in BURN), key=lambda x: -x[1])
            if h.get("c") != c:
                h.update(c=c, d={}, n=[])
            h.update(t=now, top=W[:TOP], more=[x for x, _ in W[TOP:]], long=int(KEY != "freekey"))   # hạng 101 trở đi chỉ dùng cho nhóm hạng ví (rank.py)
            h["d"][str(today)] = {x[2:14]: s for x, s in W[:TOP]}
            h["d"] = {k: v for k, v in h["d"].items() if int(k) > today - KEEP}
            if len(h["d"]) > 1 and (not h.get("n") or today - h["n"][-1][0] >= (1 if t["id"] in SOI else 3)):   # số người giữ đổi chậm: 3 ngày hỏi một lần, ngày đầu thì khỏi
                try:
                    n1 = int(fetch(f"{API[c]}/getTokenInfo/{a}?apiKey={KEY}").get("holdersCount") or 0)
                    if n1:
                        h["n"] = [*h.get("n", []), [today, n1]][-45:]
                except Exception as e:
                    why.append(str(getattr(e, "code", type(e).__name__)))
                time.sleep(STEP)
            done += 1
        return done
    with ThreadPoolExecutor(2) as ex:
        done = sum(ex.map(side, API))
    # Mã hợp đồng của địa chỉ không đổi nên hỏi một lần rồi nhớ
    for c in API:
        C = st["code"].setdefault(c, {})
        A = [a for a in dict.fromkeys(x for h in H.values() if h.get("c") == c for x, _ in h.get("top", [])) if a not in C]
        for i in range(0, len(A), 100):
            try:
                for x in post(rpc[c], [{"jsonrpc": "2.0", "id": j, "method": "eth_getCode", "params": [a, "latest"]} for j, a in enumerate(A[i:i + 100])]):
                    if "result" in x:
                        C[A[i + x["id"]]] = int(x["result"] not in ("0x", "") and not x["result"].startswith("0xef0100"))
            except Exception:
                break
    st["hits"] = [x for x in [*st.get("hits", []), *HITS] if x > now - 3600]
    HITS.clear()
    out = table(st, today, tokens)                         # ghi luôn thay đổi từng ngày vào st
    f.write_text(json.dumps(st, separators=(",", ":")), "utf-8")
    out["a"] = {t["id"]: [c, plat[t["id"]][c].lower()] for t in px if (c := chain(t))}   # để trình duyệt tự hỏi khi máy chủ chưa có
    (out_dir / "labels.json").write_text(json.dumps(names(), ensure_ascii=False, separators=(",", ":")), "utf-8")
    tmp = out_dir / "holders.json.tmp"
    tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    tmp.replace(out_dir / "holders.json")
    say(f"  người nắm giữ: làm mới {done}, có {len(out['t'])}/{len(out['a'])} token" + (f"; bị từ chối: {', '.join(why)}" if why else ""))
    return {"n": len(out["t"])}


# Nhãn công khai ghi rõ là ví nóng, ví lạnh của sàn, ví dụ "Kraken: Hot Wallet 3", "Upbit 12"
EX_NAME = re.compile(r"^(Binance|Coinbase|Kraken|Huobi|Bitfinex|Bithumb|Upbit|Crypto\.com|Gemini|Bitstamp|KuCoin|OKX|MEXC|Bitget)"
                     r"(( US| Prime| Cold)?( \d+)?$|: ([A-Z]+ )?(Hot|Cold|Old Address))")


def names():
    """Nhãn ví: {san, quy, hd: {địa chỉ: tên}}."""
    J = json.loads((ROOT / "wallet_labels.json").read_text("utf-8"))
    ex = {a.lower(): m[1] for a, n in J["other"].items() if (m := EX_NAME.match(n))}
    return {"san": ex | {a.lower(): n for n, L in json.loads((ROOT / "exchange_wallets.json").read_text("utf-8")).items() for a in L},
            "quy": {a.lower(): n for a, n in J["fund"].items()}, "hd": {a.lower(): n for a, n in J["other"].items() if a.lower() not in ex}}


def table(st, today, tokens):
    J = names()
    own, lab = J["san"], {"fund": J["quy"], "other": J["hd"]}
    seen = Counter(a for h in st["t"].values() for a, _ in h.get("top", []))
    many, out = {a for a, k in seen.items() if k >= MANY}, {}
    on = {t["id"] for t in tokens}
    for i, h in st["t"].items():
        if i not in on or not h.get("top") or time.time() - h["t"] > 4 * 86400:
            continue
        T = [(a, s, *kind(a, own, lab, st["code"].get(h["c"], {}), many)) for a, s in h["top"]]
        K, last = {a[2:14]: k for a, _, k, _ in T}, max(map(int, h["d"]))
        # Ví đã rớt khỏi danh sách hôm nay vẫn cần xếp loại khi so với hôm cũ
        for a, c in st["code"].get(h["c"], {}).items():
            K.setdefault(a[2:14], kind(a, own, lab, {a: c}, many)[0])
        g = {k: round(sum(s for _, s, q, _ in T if q == k), 2) for k in ("lon", "nhieu", "san", "quy", "hd")}
        days = {int(k): v for k, v in h["d"].items()}
        old = days[min(days)] if len(days) > 1 else {}
        F, prev = h.setdefault("f", []), max((d for d in days if d < last), default=None)
        if prev and (not F or F[-1][0] < last):            # mỗi ngày một dòng: ngày, cách bản trước mấy ngày, từng nhóm hạng
            h["f"] = F = [*F, [last, last - prev, *by_rank(moves(days[prev], days[last]), K)]][-90:]
        M, full = moves(old, days[last]) if old else {}, {a[2:14]: a for a in [*st["code"].get(h["c"], {}), *(a for a, _ in h["top"])]}
        mv = sorted((k for k in M if abs(M[k][0]) >= .005 and K.get(k, "hd") != "hd" and k in full), key=lambda k: -abs(M[k][0]))[:16]
        N = h.get("n", [])
        past = next((x for x in N if x[0] >= last - 7), None)
        out[i] = {"c": h["c"], "t": round(h["t"] * 1000), "g": g, "t10": round(sum(s for _, s in h["top"][:10]), 2), "k": sum(x[2] == "lon" for x in T),
                  "w": compare(days, last, K), "n": N[-1][1] if N else None, "nd": [last - past[0], N[-1][1] - past[1]] if past and past[0] < last else None,
                  "f": F, "cl": groups(M, K), "mv": [[full[k], round(M[k][0], 3), M[k][1], M[k][2], *kind(full[k], own, lab, st["code"].get(h["c"], {}), many)] for k in mv],
                  "top": [[a, round(s, 3), k, n, round(s - old[a[2:14]], 3) if a[2:14] in old else None] for a, s, k, n in T[:20]]}
    return {"day": today, "t": out}
