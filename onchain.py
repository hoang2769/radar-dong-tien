"""Dữ liệu onchain và phái sinh mở rộng, ghi ra web/data/onchain.json.

Nạp và rút sàn: đọc thẳng nhật ký chuyển token trên Ethereum qua node công cộng, đối chiếu với
ví mà các sàn tự công bố (exchange_wallets.json, gom từ bằng chứng dự trữ và DefiLlama; riêng
Coinbase không công bố nên dùng các ví được gắn nhãn công khai).
"""
import calendar, json, math, re, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

import chains as C
import gom as GOM
import holders as HD
import san_bu as SB
import wallets as W
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RPC = "https://ethereum-rpc.publicnode.com"
HL = "https://api.hyperliquid.xyz/info"
MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
def notable(i, usd, vol):
    """Lệnh đáng liệt kê: đủ lớn theo USD, hoặc nhỏ hơn nhưng đáng kể so với khối lượng 24 giờ của token."""
    if i in ("tether", "usd-coin"):
        return usd >= WHALE_STABLE
    return usd >= WHALE or usd >= WHALE_SMALL and bool(vol) and usd / vol >= .01


STABLES = {"0xdac17f958d2ee523a2206206994597c13d831ec7": ("tether", "USDT", 6),
           "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": ("usd-coin", "USDC", 6)}
HOUR = 3600
MAX_BACK = 9500          # node công cộng chỉ cho xem khoảng 33 giờ gần nhất
WHALE = 250_000          # USD, lệnh chuyển token được liệt kê
WHALE_SMALL = 50_000     # với token nhỏ: từ mức này nếu bằng ít nhất 1% khối lượng 24 giờ
WHALE_STABLE = 2_000_000  # stablecoin chuyển nhiều hơn hẳn nên lấy ngưỡng cao hơn


def post(url, body, tries=4):
    for n in range(tries):
        try:
            q = urllib.request.Request(url, json.dumps(body).encode(),
                                       {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(q, timeout=45) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            if n == tries - 1:
                raise
            time.sleep(2 * (n + 1))


def rpc(method, params):
    r = post(RPC, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if "result" not in r:
        raise RuntimeError(f"node Ethereum: {r.get('error', {}).get('message', '')[:120]}")
    return r["result"]


def pad(a):
    return "0x" + "0" * 24 + a[2:].lower()


def encode_calls(calls):
    """Gói nhiều lệnh đọc vào một lần gọi Multicall3.aggregate3."""
    w = lambda x: format(x, "064x")
    heads, tails, off = "", "", len(calls) * 32
    for to, data in calls:
        body = data + "0" * (-len(data) % 64)
        t = to[2:].rjust(64, "0") + w(1) + w(96) + w(len(data) // 2) + body
        heads += w(off)
        off += len(t) // 2
        tails += t
    return "0x82ad56cb" + w(32) + w(len(calls)) + heads + tails


def decode_calls(h):
    b = bytes.fromhex(h[2:])
    u = lambda i: int.from_bytes(b[i:i + 32], "big")
    base = u(0) + 32
    out = []
    for i in range(u(u(0))):
        p = base + u(base + 32 * i)
        q = p + u(p + 32)
        out.append(int.from_bytes(b[q + 32:q + 64], "big") if u(p) and u(q) >= 32 else None)
    return out


def multicall(calls, block="latest", size=800):
    parts = [calls[i:i + size] for i in range(0, len(calls), size)]
    with ThreadPoolExecutor(4) as ex:
        got = ex.map(lambda c: decode_calls(rpc("eth_call", [{"to": MULTICALL, "data": encode_calls(c)}, block])), parts)
        return [x for g in got for x in g]


def fold(logs, owner, info):
    """Đổi nhật ký chuyển token thành các dòng (token, chiều, số lượng, ...). Chuyển giữa hai ví sàn thì bỏ:
    đó là sàn tự sắp xếp ví, không phải tiền của người dùng vào hay ra."""
    out = {}
    for x in logs:
        a, b = x["topics"][1], x["topics"][2]
        if a in owner and b in owner or len(x["topics"]) != 3:
            continue
        k = (x["transactionHash"], x["logIndex"])
        cid, _, dec = info[x["address"].lower()]
        into = b in owner
        out[k] = {"id": cid, "in": into, "x": int(x["data"], 16) / 10 ** dec, "ex": owner[b if into else a],
                  "w": "0x" + (a if into else b)[26:], "tx": x["transactionHash"], "b": int(x["blockNumber"], 16)}
    return list(out.values())


def summarize(hours, now, price, w):
    """Cộng vào và ra (USD) trong w giờ gần nhất từ các ngăn theo giờ."""
    out = {}
    for h, d in hours.items():
        if int(h) > now - w * HOUR:
            for cid, (i, o) in d.items():
                s = out.setdefault(cid, [0, 0])
                s[0] += i * price.get(cid, 0)
                s[1] += o * price.get(cid, 0)
    return out


def mend(st):
    """Gỡ phần đã lỡ cộng hai lần: cùng một giao dịch, cùng token mà có hai mốc giờ là đã bị đọc lại ở lượt sau.
    Xóa số của token đó để đọc lại từ đầu. Trả về các ví cần lập lại hồ sơ."""
    seen = {}
    for w in st["whales"]:
        seen.setdefault((w[6], w[1]), []).append(w)
    bad = [L for L in seen.values() if len({w[0] for w in L}) > 1]
    ids, who = {L[0][1] for L in bad}, {(w[7] if len(w) > 7 and w[7] else w[5]) for L in bad for w in L}
    st["whales"] = [w for w in st["whales"] if w[1] not in ids]
    for d in st["hours"].values():
        for i in ids:
            d.pop(i, None)
    for d in st["wallets"].values():
        for k in [k for k in d if k.split("|")[0] in ids]:
            del d[k]
    for i in ids:
        st["upto"][i] = 0
    for a in who:
        st.get("book", {}).pop(a, None)
    return ids, who


def top_wallet(days, since, net):
    """Ví góp nhiều nhất vào lượng nạp rút ròng của từng token: {id: [phần trăm, ví]}. days: {ngày: {"id|ví": số token, dương là rút}}.
    net: {id: rút trừ nạp, cùng đơn vị}. Trên 100% nghĩa là bỏ ví đó ra thì dòng tiền đổi chiều."""
    tot, out = {}, {}
    for d, w in days.items():
        if int(d) >= since:
            for k, x in w.items():
                tot[k] = tot.get(k, 0) + x
    for k, x in tot.items():
        i, a = k.split("|")
        n = net.get(i) or 0
        if n * x > 0 and (i not in out or x / n * 100 > out[i][0]):
            out[i] = [round(x / n * 100), a]
    return out


def on_exchange(x, circ):
    """Phần trăm lưu hành nằm trong ví sàn. Trên 100% nghĩa là ví đó giữ cả token chưa lưu hành (kho của chính sàn), không so được."""
    s = round(x / circ * 100, 2) if circ else None
    return s if s is not None and s <= 100 else None


def sum_bal(L, dec):
    """Cộng số dư các ví. None là lần đọc hỏng, không phải ví rỗng: hỏng quá 1% thì để trống, nếu không sẽ tưởng coin vừa rời sàn."""
    return None if not L or sum(x is None for x in L) > .01 * len(L) else sum(x or 0 for x in L) / 10 ** dec


def recent(L, now, least=600):
    """Lệnh lớn cho trang. Giữ đủ mọi lệnh trong 24 giờ, vì trang cộng tổng 24 giờ từ danh sách này."""
    return L[:max(least, sum(w[0] > now - 86400 for w in L))]


def exchange_flows(tokens, plat, cache, warn, say):
    """Token nào đang được nạp lên hay rút khỏi sàn trên Ethereum."""
    platforms = {i: p["ethereum"] for i, p in plat.items() if "ethereum" in p}
    # Một danh sách ví sàn cho cả web: ví sàn tự công bố và ví có nhãn công khai. Đổi danh sách thì san_bu.py bù sổ cũ.
    san = HD.names()["san"]
    owner = {pad(a): n for a, n in san.items()}
    keys = list(owner)
    nua = [keys[i:i + 1000] for i in range(0, len(keys), 1000)]   # node chỉ nhận 1.000 ví mỗi câu hỏi; lệnh giữa hai ví sàn thì fold bỏ nên không đếm hai lần
    f = cache / "exflow.json"
    st = json.loads(f.read_text("utf-8")) if f.exists() else {"hours": {}, "days": {}, "whales": [], "wallets": {}, "seg": []}
    head_block = rpc("eth_getBlockByNumber", ["latest", False])
    head, ts = int(head_block["number"], 16), int(head_block["timestamp"], 16)

    cand = {platforms[t["id"]].lower(): t for t in tokens
            if re.fullmatch(r"0x[0-9a-fA-F]{40}", platforms.get(t["id"]) or "")}
    addr = list(cand)
    dec = multicall([(a, "313ce567") for a in addr])
    sup = multicall([(a, "18160ddd") for a in addr])
    info, share = dict(STABLES), {}
    for a, d, s in zip(addr, dec, sup):
        t = cand[a]
        if d is None or not s or d > 36 or not t["p"]:
            continue
        circ = t["mc"] / t["p"] if t["mc"] else 0
        share[t["id"]] = min(1, s / 10 ** d / circ) if circ else 0
        # Bản cầu nối nhỏ trên Ethereum không đại diện cho token, bỏ
        if share[t["id"]] >= .2:
            info[a] = (t["id"], t["s"], d)
    price = {t["id"]: t["p"] for t in tokens} | {"tether": 1, "usd-coin": 1}
    # Token vừa thêm vào danh sách: đọc lại cả quãng node còn giữ, thay vì chỉ từ lần chạy trước
    # Nhớ riêng từng token đã đọc tới khối nào. Token rớt khỏi danh sách một lượt rồi quay lại thì chỉ cộng phần chưa đọc.
    if "upto" not in st:
        had = set().union(*list(st["days"].values())[-3:], *st["hours"].values())
        st["upto"] = dict.fromkeys(had, st.get("last", 0))
    redo, redo_w = mend(st)

    def doc_them(a, b, them):
        """Lệnh chuyển của các ví vừa thêm vào danh sách, trong đoạn khối chưa kịp đóng gói."""
        T, R = [pad(x) for x in them], {}
        L = [x for x in info]
        for g in [L[:2], *(L[i:i + 10] for i in range(2, len(L), 10))]:
            for k in range(a, b + 1, 1000):
                for way in ([TRANSFER, T], [TRANSFER, None, T]):
                    for x in rpc("eth_getLogs", [{"fromBlock": hex(k), "toBlock": hex(min(b, k + 999)), "address": g, "topics": way}]):
                        if len(x["topics"]) == 3:
                            i, _, d = info[x["address"].lower()]
                            R[x["transactionHash"], x["logIndex"]] = (ts - (head - int(x["blockNumber"], 16)) * 12, i, "0x" + x["topics"][1][26:], "0x" + x["topics"][2][26:], int(x["data"], 16) / 10 ** d)
        return list(R.values())
    SB.chuyen(st, set(san), doc_them, say)
    upto = st["upto"]
    late = {v[0] for v in info.values() if upto.get(v[0], 0) < st.get("last", 0)}
    say(f"  {len(info)} token Ethereum, {len(keys)} ví của {len(set(san.values()))} sàn")

    start = max(st.get("last", 0) + 1, head - MAX_BACK)
    if st.get("last") and start > st["last"] + 1:
        warn.append("Nạp rút sàn: có khoảng trống vì lâu không cập nhật")
    A = list(info)
    A[2:] = sorted(A[2:], key=lambda a: info[a][0] in late)      # hai stablecoin đứng đầu, token mới đứng cuối
    # Lần đầu có sổ ví: đọc lại cả quãng node còn giữ để lập hồ sơ, nhưng không cộng trùng số nạp rút
    fresh = "book" not in st
    begin = min(start, head - MAX_BACK) if fresh else start
    old_n = 2 + sum(info[a][0] not in late for a in A[2:])
    groups = [(A[:2], 1000, begin)] + [(L[i:i + 10], 3000, b0) for L, b0 in (
        (A[2:old_n], begin), (A[old_n:], min(begin, head - MAX_BACK))) for i in range(0, len(L), 10)]
    jobs = []
    for group, step, b0 in groups:
        for b in range(b0, head + 1, step):
            for way in [w for n in nua for w in ([TRANSFER, n], [TRANSFER, None, n])]:
                jobs.append((group, b, min(head, b + step - 1), way))

    def logs(j):
        g, a, b, way = j
        try:
            return rpc("eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(b), "address": g, "topics": way}])
        except RuntimeError:
            if b - a < 50:
                raise
            m = (a + b) // 2
            return logs((g, a, m, way)) + logs((g, m + 1, b, way))
    with ThreadPoolExecutor(5) as ex:
        rows = fold([x for part in ex.map(logs, jobs) for x in part], owner, info)
        # Lần ngược: ai đã gửi vào ví nạp (đọc sớm hơn 600 khối vì sàn gom tiền trễ)
        need = {}
        for r in rows:
            if r["in"] and r["x"] * price.get(r["id"], 0) >= W.MIN_TRACE:
                need.setdefault(r["id"], set()).add(pad(r["w"]))
        back = []
        for group, step, b0 in groups:
            d = sorted(set().union(*(need.get(info[a][0], ()) for a in group)))
            back += [(group, b, min(head, b + step - 1), [TRANSFER, None, d[i:i + 700]])
                     for i in range(0, len(d), 700) for b in range(max(b0 - 600, head - 9900), head + 1, step)]
        W.trace(rows, [x for part in ex.map(logs, back) for x in part], owner, info)
    for r in rows:
        r["t"] = ts - (head - r["b"]) * 12
    vol = {t["id"]: t.get("vol") for t in tokens}
    if fresh:
        st["whales"] = [w for w in st["whales"] if w[0] < ts - (head - begin) * 12]
    done = lambda r: r["b"] <= upto.get(r["id"], 0)
    W.record(st.setdefault("book", {}), [r for r in rows if fresh or not done(r) and (r["id"] not in redo or (r.get("src") or r["w"]) in redo_w)], price)
    st["book"] = W.prune(st["book"], ts // 86400)
    for r in rows:
        usd = r["x"] * price.get(r["id"], 0)
        if (fresh or not done(r)) and notable(r["id"], usd, vol.get(r["id"])):
            st["whales"].append([r["t"], r["id"], int(r["in"]), round(usd), r["ex"], r["w"], r["tx"], r.get("src", ""), r.get("from", "")])
        if done(r):
            continue
        h = st["hours"].setdefault(str(r["t"] // HOUR * HOUR), {}).setdefault(r["id"], [0, 0])
        h[0 if r["in"] else 1] += r["x"]
        usd = r["x"] * price.get(r["id"], 0)
        # Ví nhận nhiều từ sàn: gom theo ngày để thấy ai đang rút đều
        if usd >= 20_000 and r["id"] not in ("tether", "usd-coin"):
            day = str(r["t"] // 86400)
            k = r["id"] + "|" + r["w"]
            w = st["wallets"].setdefault(day, {})
            w[k] = w.get(k, 0) + (-r["x"] if r["in"] else r["x"])
    st["last"] = head
    since = st.setdefault("since", {})                     # token mới theo dõi: chỉ có số từ lúc này
    for i in {v[0] for v in info.values()}:
        if upto.get(i, 0) < head - MAX_BACK:
            since[i] = ts - MAX_BACK * 12
        upto[i] = head
    # Các quãng thời gian đã đọc, để biết số 7 ngày đã đủ 7 ngày chưa
    a = ts - (head - start) * 12
    if st["seg"] and a - st["seg"][-1][1] < 120:
        st["seg"][-1][1] = ts
    else:
        st["seg"].append([a, ts])
    st["seg"] = [s for s in st["seg"] if s[1] > ts - 30 * 86400]
    st["hours"] = {h: d for h, d in st["hours"].items() if int(h) > ts - 30 * 86400}
    st["wallets"] = {d: w for d, w in st["wallets"].items() if int(d) > ts // 86400 - 30}
    st["whales"] = sorted((w for w in W.mot_lan(st["whales"]) if w[0] > ts - 3 * 86400), key=lambda w: -w[0])[:1500]
    cover = lambda w: round(sum(max(0, b - max(a, ts - w * HOUR)) for a, b in st["seg"]) / HOUR, 1)

    say("  số dư ví sàn")
    today = time.strftime("%Y-%m-%d", time.gmtime(ts))
    bal = multicall([(a, "70a08231" + k[2:]) for a in A for k in keys] +
                    [(MULTICALL, "4d2301cc" + k[2:]) for k in keys])
    n = len(keys)
    res = {info[a][0]: sum_bal(bal[i * n:(i + 1) * n], info[a][2]) for i, a in enumerate(A)} | {"ethereum": sum_bal(bal[len(A) * n:], 18)}
    lost = [i for i, x in res.items() if x is None]
    res = {i: x for i, x in res.items() if x is not None}
    if lost:
        warn.append(f"Số dư ví sàn: không đọc đủ {len(lost)} token, để trống lượt này")
    st["days"][today] = res
    wal, funds = profiles(st, info, price, today, own=set(owner), say=say)
    st["days"] = dict(sorted(st["days"].items())[-120:])
    f.write_text(json.dumps(st, separators=(",", ":")), "utf-8")

    S = {w: summarize(st["hours"], ts, price, w) for w in (24, 168)}
    D = sorted(st["days"].items())
    out = {}
    circ = {t["id"]: t["mc"] / t["p"] for t in tokens if t["mc"] and t["p"]}
    for cid, x in res.items():
        past = lambda k: next((d[cid] for day, d in reversed(D[:-1]) if day <= time.strftime(
            "%Y-%m-%d", time.gmtime(ts - k * 86400)) and cid in d), None)
        c = lambda k: round((x / past(k) - 1) * 100, 2) if past(k) else None
        i, o = S[24].get(cid, (0, 0))
        i7, o7 = S[168].get(cid, (0, 0))
        out[cid] = {"res": round(x * price.get(cid, 0)), "sh": on_exchange(x, circ.get(cid)),
                    "c7": c(7), "c30": c(30), "i": round(i), "o": round(o), "i7": round(i7), "o7": round(o7),
                    "eth": round(share.get(cid, 1) * 100)}
        h = round((ts - since.get(cid, 0)) / HOUR, 1)
        if h < cover(168):
            out[cid]["cov"] = h
    # Chain khác: nhãn công khai là của Ethereum, nên chỉ dùng ví do sàn tự công bố
    cong_bo = [pad(a) for L in json.loads((ROOT / "exchange_wallets.json").read_text("utf-8")).values() for a in L]
    try:
        out |= C.flows(tokens, plat, set(out), cong_bo, post, encode_calls, decode_calls, MULTICALL, cache, warn, say)
    except Exception as e:
        warn.append(f"Nạp rút sàn trên chain khác: không tải được ({type(e).__name__})")
    for i, w in top_wallet(st["wallets"], ts // 86400 - 7, {i: (out[i]["o7"] - out[i]["i7"]) / price[i] for i in res if price.get(i)}).items():
        out[i]["w1"] = w
    total = {}
    for d in st["wallets"].values():
        for k, x in d.items():
            total[k] = total.get(k, 0) + x
    own = set(san)
    buyers = sorted(([*k.split("|"), x * price.get(k.split("|")[0], 0)] for k, x in total.items()), key=lambda r: -r[2])
    buyers = [[c, w, round(u)] for c, w, u in buyers if w not in own and u >= 250_000][:60]
    code = is_contract([w for _, w, _ in buyers])
    return {"at": ts * 1000, "block": head, "cov24": cover(24), "cov7": cover(168), "days": len(D), "t": out,
            "whales": recent(st["whales"], ts), "buyers": [[*b, code[i]] for i, b in enumerate(buyers)],
            "hist": {cid: [[d, round(v[cid] * price.get(cid, 0))] for d, v in D if cid in v] for cid in ("tether", "usd-coin", "ethereum")},
            "live": {a: list(info[a]) for a in A[:10]}, "ex": {n: sorted(a for a in san if san[a] == n) for n in sorted(set(san.values()))}, "wal": wal, "funds": funds}


def profiles(st, info, price, today, own, say):
    """Hồ sơ các ví đáng chú ý và danh mục của các quỹ, MM đã biết tên."""
    lab = json.loads((ROOT / "wallet_labels.json").read_text("utf-8"))
    name = lab["other"] | lab["fund"]
    S = {a: W.stats(w) for a, w in st["book"].items()}
    act = sorted(S, key=lambda a: -S[a]["i"] - S[a]["o"])
    pick = [w[7] if len(w) > 7 and w[7] else w[5] for w in sorted(st["whales"], key=lambda w: -w[0])[:600] if not (len(w) > 8 and w[8])]
    pick += act[:150] + [a for a in act if a in name]
    pick = [a for a in dict.fromkeys(pick) if pad(a) not in own][:450]
    L = list(dict.fromkeys(pick + list(lab["fund"])))
    T = list(info)
    bal = multicall([(t, "70a08231" + pad(a)[2:]) for a in L for t in T] + [(MULTICALL, "4d2301cc" + pad(a)[2:]) for a in L])
    n = len(T)
    code = is_contract(L)
    def nonce(a):
        try:
            return int(rpc("eth_getTransactionCount", [a, "latest"]), 16)
        except Exception:
            return None
    with ThreadPoolExecutor(6) as ex:
        non = list(ex.map(nonce, L))
    out, funds, snap, keepers = {}, [], {}, set(pick)
    old = [d for day, d in sorted(st.get("fund", {}).items()) if day < today]
    for i, a in enumerate(L):
        q = {info[t][0]: x / 10 ** info[t][2] for t, x in zip(T, bal[i * n:(i + 1) * n]) if x}
        q["ethereum"] = (bal[len(L) * n + i] or 0) / 1e18
        H = sorted(((c, round(x * price.get(c, 0))) for c, x in q.items()), key=lambda h: -h[1])
        total, s = sum(h[1] for h in H), S.get(a)
        w = {"b": total, "h": [h for h in H if h[1] >= 1000][:8], "z": W.size(total)}
        if a in name:
            w["n"], w["k"] = name[a], "fund" if a in lab["fund"] else "other"
        if code[i]:
            w["c"] = 1
        elif non[i] is not None and non[i] < 10:
            w["new"] = non[i]
        if s:
            w |= {"i": s["i"], "o": s["o"], "ni": s["ni"], "no": s["no"], "dy": s["days"], "x": s["x"],
                  "t": sorted(s["t"].items(), key=lambda t: -abs(t[1]))[:8]}
            if W.looks_mm(s):
                w["mm"] = 1
            elif W.looks_house(s) and a not in name:
                w["ho"] = s["x"][0]
        if a in lab["fund"] and total >= 100_000:
            snap[a] = {c: x for c, x in q.items() if x * price.get(c, 0) >= 1000}
            # Thay đổi so với lần chụp hôm trước, tính theo số lượng để không lẫn với giá lên xuống
            p = old[-1].get(a) if old else None
            d = [[c, round((snap[a].get(c, 0) - p.get(c, 0)) * price.get(c, 0))] for c in set(snap[a]) | set(p)] if p is not None else None
            funds.append({"a": a, "d": sorted((x for x in d if abs(x[1]) >= 10_000), key=lambda x: -abs(x[1]))[:8] if d is not None else None})
        if a in keepers or a in snap:
            out[a] = w
    st["fund"] = dict(sorted((st.get("fund", {}) | {today: snap}).items())[-30:])
    say(f"  {len(out)} hồ sơ ví, {sum('n' in w for w in out.values())} ví có tên, {sum('mm' in w for w in out.values())} ví giống MM")
    return out, funds


def is_contract(addrs):
    """1 nếu địa chỉ là hợp đồng (giao thức, quỹ, kho) chứ không phải ví thường."""
    def one(a):
        try:
            c = rpc("eth_getCode", [a, "latest"])
            return int(c not in ("0x", "") and not c.startswith("0xef0100"))
        except Exception:
            return None
    with ThreadPoolExecutor(5) as ex:
        return list(ex.map(one, addrs))


def cycle(get):
    """Chỉ số onchain của Bitcoin và Ethereum từ Coin Metrics (bản cộng đồng)."""
    m = "CapMVRVCur,PriceUSD,FlowInExUSD,FlowOutExUSD,SplyExNtv,AdrActCnt,HashRate,SplyCur,IssTotUSD"
    url = ("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc,eth&metrics=" + m +
           "&frequency=1d&page_size=10000&start_time=" + time.strftime("%Y-%m-%d", time.gmtime(time.time() - 1500 * 86400)))
    out, num = {}, lambda x: float(x) if x is not None else None
    rows = get(url)["data"]
    for a in ("btc", "eth"):
        R = [r for r in rows if r["asset"] == a and r.get("PriceUSD")]
        sg = lambda x, n=5: None if x is None else float(f"{x:.{n}g}")
        out[a] = {"t0": R[0]["time"][:10], "p": [sg(num(r["PriceUSD"])) for r in R],
                  "mvrv": [sg(num(r.get("CapMVRVCur")), 4) for r in R],
                  "net": [sg(num(r["FlowInExUSD"]) - num(r["FlowOutExUSD"])) if r.get("FlowInExUSD") and r.get("FlowOutExUSD") else None for r in R[-400:]],
                  "ex": [sg(num(r.get("SplyExNtv")), 7) for r in R[-400:]],
                  "adr": [sg(num(r.get("AdrActCnt"))) for r in R[-400:]],
                  "hash": [sg(num(r.get("HashRate"))) for r in R[-400:]] if a == "btc" else None,
                  "iss": [sg(num(r.get("IssTotUSD"))) for r in R] if a == "btc" else None,
                  "sup": num(R[-1].get("SplyCur"))}
    return out


def crowd(get):
    """Tỷ lệ tài khoản long so với short trên OKX: mọi người và nhóm trader hàng đầu."""
    out = []
    for c in "BTC ETH SOL XRP DOGE BNB ADA LINK AVAX SUI LTC HYPE".split():
        try:
            u = "https://www.okx.com/api/v5/rubik/stat/contracts/"
            a = get(f"{u}long-short-account-ratio?ccy={c}&period=1H", 2)["data"][:72]
            b = get(f"{u}long-short-position-ratio-contract-top-trader?instId={c}-USDT-SWAP&period=1H&limit=72", 2)["data"]
            out.append([c, [round(float(x[1]), 3) for x in a][::-1], [round(float(x[1]), 3) for x in b][::-1]])
        except Exception:
            continue
        time.sleep(.5)
    if len(out) < 5:
        raise RuntimeError("nguồn trả thiếu")
    return out


def cex(get):
    """Tài sản khách gửi trên từng sàn, mọi blockchain (DefiLlama). Dùng để đối chiếu với số nạp rút tự đếm."""
    L = [x for x in get("https://api.llama.fi/cexs")["cexs"] if (x.get("currentTvl") or 0) > 5e8]
    L.sort(key=lambda x: -x["currentTvl"])
    return [[x["name"], *(round(x.get(k) or 0) for k in ("currentTvl", "inflows_24h", "inflows_1w", "inflows_1m"))] for x in L[:20]]


CHAINS = ["Ethereum", "Tron", "Solana", "BSC", "Base", "Hyperliquid L1", "Arbitrum", "Polygon", "Avalanche", "Sui",
          "Aptos", "OP Mainnet", "TON", "Near", "Stellar", "XRPL", "Cardano", "Sei", "Monad", "Plasma"]


def chain_flows(get, warn):
    """Stablecoin, TVL và khối lượng DEX của từng chain."""
    gecko = {c["name"]: c.get("gecko_id") for c in get("https://api.llama.fi/v2/chains")}
    q = lambda s: urllib.request.quote(s)

    def one(n):
        r = {"name": n, "id": gecko.get(n)}
        try:
            s = [sum((x.get("totalCirculatingUSD") or {}).values()) for x in get("https://stablecoins.llama.fi/stablecoincharts/" + q(n), 3)[-91:]]
            r["st"] = [round(x) for x in s]
        except Exception:
            pass
        try:
            r["tvl"] = [round(x["tvl"]) for x in get("https://api.llama.fi/v2/historicalChainTvl/" + q(n), 3)[-91:]]
        except Exception:
            pass
        try:
            d = get(f"https://api.llama.fi/overview/dexs/{q(n)}?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true", 3)
            r["dex"], r["dexc"] = round(d["total7d"] or 0), d.get("change_7dover7d")
        except Exception:
            pass
        return r
    with ThreadPoolExecutor(5) as ex:
        out = [r for r in ex.map(one, CHAINS) if len(r.get("st") or []) > 30]
    if len(out) < len(CHAINS) / 2:
        warn.append("Dòng tiền chain: nhiều chain không tải được")
    return out


def fundamentals(get, tokens):
    """Phí, doanh thu và TVL của dự án đứng sau từng token."""
    u = "https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true"
    fees, rev = get(u)["protocols"], get(u + "&dataType=dailyRevenue")["protocols"]
    lite = get("https://api.llama.fi/lite/protocols2")
    chains = {c["name"]: c.get("gecko_id") for c in get("https://api.llama.fi/v2/chains")}
    par = {p["id"]: p.get("gecko_id") for p in lite["parentProtocols"]}
    own = {str(p.get("defillamaId")): p.get("geckoId") for p in lite["protocols"]}
    ids = {t["id"]: t for t in tokens}
    who = lambda p: par.get(p.get("parentProtocol")) or own.get(str(p.get("defillamaId"))) or \
        (chains.get(p["name"]) if p.get("protocolType") == "chain" else None) or p.get("gecko_id")
    out = {}
    hold = get(u + "&dataType=dailyHoldersRevenue")["protocols"]
    for key, L in (("f", fees), ("r", rev)):
        for p in L:
            i = who(p)
            if i in ids and p.get("total30d") is not None:
                o = out.setdefault(i, {"f": 0, "f0": 0, "r": 0, "r0": 0, "r7": 0, "tvl": 0, "tvl0": 0, "br": 0, "hr": 0})
                o[key] += p["total30d"]
                o[key + "0"] += p.get("total60dto30d") or 0
                if key == "r":
                    o["r7"] += p.get("total7d") or 0
    # Phần doanh thu về tay người giữ token: mua lại, đốt, chia lãi
    for p in hold:
        if who(p) in out:
            out[who(p)]["hr"] += p.get("total30d") or 0
    for p in lite["protocols"]:
        i = par.get(p.get("parentProtocol")) or p.get("geckoId")
        if i in out and p.get("category") not in ("CEX", "Chain"):
            out[i]["tvl"] += p.get("tvl") or 0
            out[i]["tvl0"] += p.get("tvlPrevMonth") or 0
            out[i]["br"] += (p.get("tvl") or 0) * ("Bridge" in (p.get("category") or ""))
    for o in out.values():                                 # phần lớn nằm trong cầu nối: là giá trị coin khác đi qua, không phải tiền người ta gửi vào dự án
        o["br"] = int(o["br"] * 2 > o["tvl"] > 0)
    out = {i: {k: round(v) for k, v in o.items()} for i, o in out.items() if o["f"] >= 10_000 or o["r"] >= 10_000}
    # Vụ hack lớn nhất trong 2 năm qua, từ 1 triệu USD
    for h in get("https://api.llama.fi/hacks"):
        k, a = str(h.get("defillamaId") or ""), h.get("amount") or 0
        i = par.get(k) or par.get("parent#" + k) or own.get(k)
        if i in out and a >= 1e6 and time.time() - h["date"] < 730 * 86400 and a > out[i].get("hk", [0, 0])[1]:
            out[i]["hk"] = [h["date"], round(a)]
    return out


def max_pain(rows):
    """Mức giá mà người mua quyền chọn nhận về ít nhất khi đáo hạn. rows: (strike, 'C'|'P', oi)."""
    K = sorted({k for k, _, _ in rows})
    pay = lambda p: sum(oi * (max(0, p - k) if s == "C" else max(0, k - p)) for k, s, oi in rows)
    return min(K, key=pay) if K else None


def options(get):
    out = {}
    for c in ("BTC", "ETH"):
        rows = get(f"https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency={c}&kind=option")["result"]
        by = {}
        for r in rows:
            _, exp, k, s = r["instrument_name"].split("-")
            if r["open_interest"]:
                by.setdefault(exp, []).append((float(k.replace("d", ".")), s, r["open_interest"]))
        spot = rows[0].get("estimated_delivery_price") or rows[0]["underlying_price"]
        ex = []
        for e, L in by.items():
            t = calendar.timegm(time.strptime(e, "%d%b%y"))     # giờ UTC, không theo giờ của máy
            call, put = (sum(o for _, s, o in L if s == x) for x in "CP")
            walls = lambda x: [k for k, _, _ in sorted((r for r in L if r[1] == x), key=lambda r: -r[2])[:3]]
            ex.append({"t": int(t * 1000 + 8 * 3600e3), "call": round(call), "put": round(put), "mp": max_pain(L), "cw": walls("C"), "pw": walls("P")})
        ex.sort(key=lambda r: r["t"])
        out[c] = {"spot": spot, "call": sum(e["call"] for e in ex), "put": sum(e["put"] for e in ex), "ex": ex}
    return out


def hl_whales(get, say, top=120):
    """Vị thế đang mở của các tài khoản lãi nhiều nhất tháng trên Hyperliquid."""
    rows = get("https://stats-data.hyperliquid.xyz/Mainnet/leaderboard")["leaderboardRows"]
    perf = lambda r, w: {k: float(v) for k, v in dict(map(tuple, r["windowPerformances"]))[w].items()}
    L = [(r["ethAddress"], float(r["accountValue"]), perf(r, "month"), perf(r, "allTime")) for r in rows if float(r["accountValue"]) >= 1e6]
    L = sorted((r for r in L if r[2]["vlm"] >= 1e6 and r[2]["pnl"] > 0), key=lambda r: -r[2]["pnl"])[:top]

    def one(r):
        try:
            s = post(HL, {"type": "clearinghouseState", "user": r[0]})
        except Exception:
            return None
        P = []
        for x in s["assetPositions"]:
            p = x["position"]
            v = float(p["positionValue"])
            if v >= 50_000:
                P.append([p["coin"], round(v if float(p["szi"]) > 0 else -v), float(p["entryPx"] or 0), round(float(p["unrealizedPnl"])),
                          float(p["leverage"]["value"]), float(p["liquidationPx"]) if p.get("liquidationPx") else None])
        return {"a": r[0], "v": round(r[1]), "m": round(r[2]["pnl"]), "all": round(r[3]["pnl"]), "p": sorted(P, key=lambda p: -abs(p[1]))[:12]}
    with ThreadPoolExecutor(5) as ex:
        W = [w for w in ex.map(one, L) if w]
    if len(W) < len(L) / 2:
        raise RuntimeError("nguồn trả thiếu")
    coins = {}
    for w in W:
        for c, v, *_ in w["p"]:
            k = coins.setdefault(c, [0, 0, 0, 0])
            k[0 if v > 0 else 1] += abs(v)
            k[2 if v > 0 else 3] += 1
    say(f"  {len(W)} tài khoản lớn")
    return {"n": len(W), "w": W, "c": sorted(([c, *k] for c, k in coins.items()), key=lambda k: -(k[1] + k[2]))[:60]}


def liq_bins(pos, mark):
    """Gộp vị thế thành từng bậc 1% quanh giá hiện tại. pos: [coin, khối lượng có dấu, giá cháy hoặc None]."""
    out = {}
    for c, z, q in pos:
        p = mark.get(c)
        if not p or not z:
            continue
        k = out.setdefault(c, {"p": p[0], "oi": round(p[1]), "x": p[2], "l": 0, "s": 0, "n": 0, "b": {}})
        k["l" if z > 0 else "s"] += abs(z) * p[0]
        k["n"] += 1
        # Giá cháy nằm sai phía so với giá hiện tại là số đã cũ, bỏ
        if q and q > 0 and (q < p[0]) == (z > 0):
            i = math.floor((q / p[0] - 1) * 100)
            if -50 <= i < 50:
                k["b"][i] = k["b"].get(i, 0) + abs(z) * q
    for k in out.values():
        k["l"], k["s"], k["b"] = round(k["l"]), round(k["s"]), {i: round(v) for i, v in sorted(k["b"].items())}
    return out


def hl_moves(a, b, mark):
    """Mở thêm và đóng bớt giữa hai lần đọc, chỉ xét tài khoản có mặt ở cả hai lần. a, b: {ví: {coin: khối lượng có dấu}}.

    Trả {coin: [mở long, đóng long, mở short, đóng short]} theo USD. Tính trên khối lượng nên giá đổi không làm sai."""
    out = {}
    for w in a.keys() & b.keys():
        for c in a[w].keys() | b[w].keys():
            x, y = a[w].get(c, 0), b[w].get(c, 0)
            if x == y or c not in mark:
                continue
            k, l, s = out.setdefault(c, [0, 0, 0, 0]), max(y, 0) - max(x, 0), max(-y, 0) - max(-x, 0)
            for i, v in ((0, l), (2, s)):
                k[i + (v < 0)] += abs(v) * mark[c][0]
    return out


def hl_hist(st, now, P, B, mark, keep=400, gap=6):
    """Sổ từng ngày (giờ UTC): {ngày: {coin: [long, short, ví long, ví short, mở long, đóng long, mở short, đóng short]}}.

    Bốn số đầu là lần đọc cuối trong ngày, bốn số sau cộng dồn qua các lần đọc. Hai lần đọc cách nhau quá xa thì không cộng."""
    d, last = str(int(now // 86400)), st.get("last") or {}
    D = st.setdefault("d", {})
    old = D.get(d, {})
    M = hl_moves(last["p"], P, mark) if last and 0 < now - last["t"] <= gap * HOUR else {}
    new = {}
    for c in {*old, *M, *(c for c, k in B.items() if k["l"] + k["s"] > 1e6)}:
        k, f = B.get(c), old.get(c, [0] * 8)[4:]
        z = [w[c] for w in P.values() if w.get(c)]
        new[c] = [k["l"] if k else 0, k["s"] if k else 0, sum(x > 0 for x in z), sum(x < 0 for x in z), *(round(x + y) for x, y in zip(f, M.get(c, [0] * 4)))]
    D[d] = {c: v for c, v in sorted(new.items(), key=lambda x: -(x[1][0] + x[1][1]))[:70]}
    st["d"] = {k: v for k, v in D.items() if int(k) > int(d) - keep}
    st.setdefault("t0", round(now))
    st["last"] = {"t": now, "p": P}
    return st


def liq_map(get, say, top=900, book=None):
    """Bản đồ thanh lý thật: giá cháy của các tài khoản nhiều vốn nhất trên Hyperliquid."""
    rows = get("https://stats-data.hyperliquid.xyz/Mainnet/leaderboard")["leaderboardRows"]
    vlm = lambda r: float(dict(map(tuple, r["windowPerformances"]))["month"]["vlm"])
    A = [(float(r["accountValue"]), vlm(r), r) for r in rows if vlm(r) > 0]
    # Ví nhiều vốn thường dùng đòn bẩy thấp, nên lấy thêm ví giao dịch nhiều so với vốn
    L = [r for *_, r in sorted(A, key=lambda x: -x[0])[:top // 3]]
    seen = {r["ethAddress"] for r in L}
    L += [r for *_, r in sorted((x for x in A if x[0] >= 20_000 and x[2]["ethAddress"] not in seen), key=lambda x: -min(x[1], 40 * x[0]))[:top - len(L)]]
    m, ctx = post(HL, {"type": "metaAndAssetCtxs"})
    mark = {u["name"]: (float(x["markPx"]), float(x["openInterest"]) * float(x["markPx"]), u["maxLeverage"])
            for u, x in zip(m["universe"], ctx) if x.get("markPx") and not u.get("isDelisted")}

    def one(r):
        t = time.time()
        try:
            s = post(HL, {"type": "clearinghouseState", "user": r["ethAddress"]})
        except Exception:
            return None
        time.sleep(max(0, .45 - time.time() + t))                        # 4 luồng, khoảng 530 lần gọi mỗi phút
        return r["ethAddress"], [[x["position"]["coin"], float(x["position"]["szi"]), float(x["position"]["liquidationPx"] or 0) or None] for x in s["assetPositions"]]
    with ThreadPoolExecutor(4) as ex:
        W = [w for w in ex.map(one, L) if w is not None]
    if len(W) < len(L) * .7:
        raise RuntimeError("nguồn trả thiếu")
    B = liq_bins([p for _, w in W for p in w], mark)
    if book:                                               # ghi sổ từng ngày, vì nguồn không cho xem lại vị thế ngày cũ
        try:
            st = hl_hist(json.loads(book.read_text("utf-8")) if book.exists() else {}, time.time(), {a: {c: z for c, z, _ in w} for a, w in W}, B, mark)
            tmp = book.with_suffix(".tmp")
            tmp.write_text(json.dumps(st | {"n": len(W)}, separators=(",", ":"), allow_nan=False), "utf-8")
            tmp.replace(book)
        except Exception as e:
            say(f"  Sổ long short: lỗi {type(e).__name__} {e}")
    say(f"  Bản đồ thanh lý: {len(W)} tài khoản")
    return {"n": len(W), "c": dict(sorted(((c, k) for c, k in B.items() if k["l"] + k["s"] > 1e6), key=lambda x: -x[1]["oi"])[:50])}


BIG = {"WETH", "ETH", "SOL", "WSOL", "WBTC", "CBBTC", "BNB", "WBNB", "USDC", "USDT", "USDE", "DAI", "USDG", "USD1", "HYPE", "WHYPE", "WSTETH", "STETH"}


def dex_hot(get):
    """Token đang được giao dịch nhiều trên DEX, lọc bớt pool quá mới hoặc quá mỏng."""
    out, seen, skip = [], set(), 0
    for page in range(1, 6):
        for x in get(f"https://api.geckoterminal.com/api/v2/networks/trending_pools?page={page}", 3)["data"]:
            a = x["attributes"]
            sym = a["name"].split(" / ")[0]
            num = lambda v: float(v) if v is not None else None
            age = (time.time() - calendar.timegm(time.strptime(a["pool_created_at"], "%Y-%m-%dT%H:%M:%SZ"))) / 86400 if a.get("pool_created_at") else 0
            liq, h = num(a["reserve_in_usd"]) or 0, a["transactions"]["h24"]
            tok = x["relationships"]["base_token"]["data"]["id"]
            if sym.upper() in BIG or tok in seen:
                continue
            seen.add(tok)
            if age < 7 or liq < 250_000 or h["sellers"] < 50:
                skip += 1
                continue
            out.append({"s": sym[:16], "net": x["relationships"]["network"]["data"]["id"], "a": a["address"], "liq": round(liq),
                        "v": round(num(a["volume_usd"]["h24"]) or 0), "fdv": num(a["fdv_usd"]), "age": round(age),
                        "p": num(a["base_token_price_usd"]), "h1": num(a["price_change_percentage"]["h1"]),
                        "d1": num(a["price_change_percentage"]["h24"]), "b": h["buyers"], "sl": h["sellers"]})
        time.sleep(2.2)
    return {"l": out, "skip": skip}


def build(tokens, get, cache, out_dir, warn, say, series=None):
    """Mỗi phần tự đứng được: phần nào lỗi thì dùng bản đã lưu trong 24 giờ, phần khác vẫn chạy."""
    keep = cache / "onchain_parts"
    keep.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    def platforms():
        f = cache / "platforms2.json"
        if not f.exists() or time.time() - f.stat().st_mtime > 5 * 86400:
            L = get("https://api.coingecko.com/api/v3/coins/list?include_platform=true")
            keep = {"ethereum", *C.RPC}
            f.write_text(json.dumps({c["id"]: p for c in L if (p := {k: a for k, a in (c.get("platforms") or {}).items() if k in keep and a})}), "utf-8")
        return json.loads(f.read_text("utf-8"))

    parts = [("flow", "Nạp rút sàn", 0, lambda: exchange_flows(tokens, platforms(), cache, warn, say)),
             ("cycle", "Chu kỳ Bitcoin", 3, lambda: cycle(get)),
             ("crowd", "Đám đông trên OKX", .4, lambda: crowd(get)),
             ("chains", "Dòng tiền chain", 3, lambda: chain_flows(get, warn)),
             ("fund", "Doanh thu dự án", 6, lambda: fundamentals(get, tokens)),
             ("hl", "Cá voi Hyperliquid", 0, lambda: hl_whales(get, say)),
             ("opt", "Quyền chọn", 0, lambda: options(get)),
             ("cex", "Tài sản trên từng sàn", 1, lambda: cex(get)),
             ("dexhot", "Token trên DEX", 0, lambda: dex_hot(get)),
             ("fng", "Sợ hãi và tham lam", 1, lambda: [[int(x["timestamp"]) * 1000, int(x["value"])] for x in
                                                      get("https://api.alternative.me/fng/?limit=90")["data"]][::-1]),
             ("trend", "Token được tìm nhiều", 0, lambda: [[c["item"]["id"], c["item"]["symbol"], c["item"]["name"]] for c in
                                                         get("https://api.coingecko.com/api/v3/search/trending")["coins"]][:12])]

    def one(p):
        key, name, hours, fn = p
        f = keep / (key + ".json")
        old = json.loads(f.read_text("utf-8")) if f.exists() else None
        if old and time.time() - old["t"] < hours * HOUR:
            return key, old
        t0 = time.time()
        try:
            new = {"t": time.time(), "d": fn()}
            f.write_text(json.dumps(new, separators=(",", ":"), allow_nan=False), "utf-8")
            say(f"  {name}: {time.time() - t0:.0f}s")
            return key, new
        except Exception as e:
            fresh = old and time.time() - old["t"] < max(24, 4 * hours) * HOUR
            warn.append(f"{name}: không tải được ({e})" + (", dùng bản cũ" if fresh else ""))
            return key, old if fresh else None
    # Nguồn khác nhau nên chạy song song được
    with ThreadPoolExecutor(5) as ex:
        got = dict(ex.map(one, parts))
    # Chạy sau: bản đồ thanh lý khỏi giành lượt gọi với phần cá voi, người nắm giữ cần sẵn địa chỉ hợp đồng
    node = {"ethereum": RPC} | {c: u for c, (_, u) in C.RPC.items()}
    late = [("liq", "Bản đồ thanh lý", .9 if (cache / "hlhist.json").exists() else 0, lambda: liq_map(get, say, book=cache / "hlhist.json")),
            ("hold", "Người nắm giữ", 0, lambda: HD.update(tokens, platforms(), post, node, cache, out_dir, say))]
    with ThreadPoolExecutor(2) as ex:
        got |= dict(ex.map(one, late))
    if (f := cache / "hlhist.json").exists():              # bản đồ thanh lý không đọc lại mỗi lượt, nhưng trang thì dựng lại mỗi lượt
        st = json.loads(f.read_text("utf-8"))
        (out_dir / "hlh.json").write_text(json.dumps({k: st.get(k) for k in ("t0", "n", "d")}, separators=(",", ":")), "utf-8")
    got.pop("hold", None)                                  # có tệp riêng holders.json
    try:                                                   # cần cả nạp rút sàn lẫn danh sách ví nên chạy sau cùng, ghi gom.json
        GOM.update(tokens, platforms(), post, node, encode_calls, decode_calls, MULTICALL, cache, out_dir, (got.get("flow") or {}).get("d"), series, say)
    except Exception as e:
        warn.append(f"Bóng gom hàng: không cập nhật được ({type(e).__name__}: {e})")
    data = {"built": int(time.time() * 1000), "at": {k: int(v["t"] * 1000) for k, v in got.items() if v},
            **{k: v["d"] for k, v in got.items() if v}}
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "onchain.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8")
    tmp.replace(out_dir / "onchain.json")
    return data
