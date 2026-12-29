"""Ai đang nắm token: 100 ví lớn nhất mỗi token, chụp mỗi ngày một lần rồi so với các ngày trước.

Nguồn: Ethplorer và Binplorer (khóa miễn phí dùng chung, 200 lượt mỗi giờ, 1000 lượt mỗi ngày), nên mỗi lần chạy
chỉ làm mới một số token. Loại ví tự nhận ra từ ba thứ kiểm được: danh sách ví sàn công bố, nhãn công khai,
và địa chỉ có mã hợp đồng hay không. Ví thường nằm trong top của nhiều token cùng lúc thì nhiều khả năng là
ví sàn chưa có nhãn, bên lưu ký hoặc tạo lập thị trường, nên tách riêng chứ không gọi là cá voi.
"""
import json, re, time, urllib.error, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = {"ethereum": "https://api.ethplorer.io", "binance-smart-chain": "https://api.binplorer.com"}
SCAN = {"ethereum": "https://etherscan.io/address/", "binance-smart-chain": "https://bscscan.com/address/"}
BURN = {"0x" + "0" * 40, "0x000000000000000000000000000000000000dead", "0x" + "0" * 39 + "1", "0xdead000000000000000042069420694206942069"}
KEEP, TOP, MANY = 9, 60, 6     # số ngày giữ, số ví đem so, nằm trong top từ ngần này token là "ví nhiều coin"
STEP = 1.2                     # giây giữa hai lượt gọi


def fetch(url):
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or n == 2:
                raise
            time.sleep(4 * (n + 1))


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


def compare(days, today, K):
    """Phần ví lớn nắm hôm nay trừ hôm cũ nhất trong 7 ngày. Hai ngày cùng lấy TOP ví đầu, cùng cách xếp loại."""
    L = sorted(d for d in days if today - 7 <= d < today)
    if not L or today not in days:
        return None
    a, b = days[L[0]], days[today]
    big = lambda s: sum(v for k, v in s.items() if K.get(k) == "lon")
    both = [(a[k], b[k]) for k in a if k in b and K.get(k) == "lon" and a[k]]
    return {"n": today - L[0], "d": round(big(b) - big(a), 3), "up": sum(y > x * 1.01 for x, y in both), "dn": sum(y < x * .99 for x, y in both)}


def update(tokens, plat, post, rpc, cache, out_dir, say, n=20):
    f = cache / "holders.json"
    st = json.loads(f.read_text("utf-8")) if f.exists() else {"t": {}, "code": {}}
    today, now, H = int(time.time() // 86400), time.time(), st["t"]
    ok = lambda i, c: re.fullmatch(r"0x[0-9a-fA-F]{40}", (plat.get(i) or {}).get(c) or "")

    def chain(t):
        bad = H.get(t["id"], {}).get("bad", {})
        return next((c for c in API if ok(t["id"], c) and now - bad.get(c, 0) > 10 * 86400), None)
    todo = [t for t in tokens if t.get("mc") and t.get("p") and chain(t) and str(today) not in H.get(t["id"], {}).get("d", {})
            and now - H.get(t["id"], {}).get("t", 0) > 14 * 3600]
    todo = sorted(todo, key=lambda t: (H.get(t["id"], {}).get("t", 0), -t["mc"]))[:n]

    def side(c):                                           # hai trang khác máy chủ nên chạy song song, mỗi trang vẫn giữ nhịp riêng
        done = miss = 0
        for t in [t for t in todo if chain(t) == c]:
            a, h = plat[t["id"]][c].lower(), H.setdefault(t["id"], {})
            try:
                info = fetch(f"{API[c]}/getTokenInfo/{a}?apiKey=freekey")
                time.sleep(STEP)
                sup = float(info.get("totalSupply") or 0)
                L = fetch(f"{API[c]}/getTopTokenHolders/{a}?apiKey=freekey&limit=100").get("holders", []) if sup else []
                time.sleep(STEP)
            except Exception:
                miss += 1
                if miss >= 3:                              # hết lượt thì để lần sau
                    break
                continue
            W = [(x["address"].lower(), float(x["rawBalance"]) / sup) for x in L] if sup else []
            live = 1 - sum(s for x, s in W if x in BURN)
            # Phần lớn nguồn cung ở chain khác thì danh sách này không đại diện được
            if len(W) < 20 or live <= .001 or sup / 10 ** int(info.get("decimals") or 0) * live * t["p"] < .5 * t["mc"]:
                h.setdefault("bad", {})[c] = now
                continue
            W = sorted(((x, round(s / live * 100, 4)) for x, s in W if x not in BURN), key=lambda x: -x[1])
            if h.get("c") != c:
                h.update(c=c, d={}, n=[])
            h.update(t=now, top=W)
            h["d"][str(today)] = {x[2:14]: s for x, s in W[:TOP]}
            h["d"] = {k: v for k, v in h["d"].items() if int(k) > today - KEEP}
            if info.get("holdersCount"):
                h["n"] = [x for x in h.get("n", []) if x[0] != today][-45:] + [[today, int(info["holdersCount"])]]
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
    f.write_text(json.dumps(st, separators=(",", ":")), "utf-8")
    out = table(st, today, tokens)
    tmp = out_dir / "holders.json.tmp"
    tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    tmp.replace(out_dir / "holders.json")
    say(f"  người nắm giữ: làm mới {done}, có {len(out['t'])} token")
    return {"n": len(out["t"])}


def table(st, today, tokens):
    own = {a.lower(): n for n, L in json.loads((ROOT / "exchange_wallets.json").read_text("utf-8")).items() for a in L}
    lab = {k: {a.lower(): n for a, n in v.items()} for k, v in json.loads((ROOT / "wallet_labels.json").read_text("utf-8")).items() if isinstance(v, dict)}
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
        N = h.get("n", [])
        past = next((x for x in N if x[0] >= last - 7), None)
        out[i] = {"c": h["c"], "t": round(h["t"] * 1000), "g": g, "t10": round(sum(s for _, s in h["top"][:10]), 2), "k": sum(x[2] == "lon" for x in T),
                  "w": compare(days, last, K), "n": N[-1][1] if N else None, "nd": [last - past[0], N[-1][1] - past[1]] if past and past[0] < last else None,
                  "top": [[a, round(s, 3), k, n, round(s - old[a[2:14]], 3) if a[2:14] in old else None] for a, s, k, n in T[:20]]}
    return {"day": today, "t": out}
