"""Nạp rút sàn trên BNB Chain, Base và Arbitrum.

Node miễn phí của các chain này không cho đọc lại nhật ký chuyển token, nhưng đọc được số dư.
Nên mỗi lần chạy chụp số dư của mọi ví sàn đã biết; chênh lệch giữa hai lần chụp là lượng vào trừ ra.
Sàn dùng chung một địa chỉ trên các chain kiểu Ethereum nên danh sách ví dùng lại được.
"""
import hashlib, json, re, time
from concurrent.futures import ThreadPoolExecutor

HOUR = 3600
RPC = {"binance-smart-chain": ("BNB Chain", "https://bsc-rpc.publicnode.com"),
       "base": ("Base", "https://base-rpc.publicnode.com"),
       "arbitrum-one": ("Arbitrum", "https://arbitrum-one-rpc.publicnode.com")}
MIN_SHARE = 2            # % lưu hành phải nằm trong ví sàn đã biết, ít hơn thì không đại diện được
JUMP = .25               # một quãng đổi quá mức này là sàn đổi ví, không phải khách nạp rút


def add(snaps, now, sig, x):
    """Thêm một lần chụp. Đổi danh sách ví hay hợp đồng của token nào thì token đó bắt đầu lại từ đầu."""
    old = {i for i, s in sig.items() if snaps and snaps[-1][2].get(i) not in (None, s)}
    for s in snaps:
        for i in old:
            s[1].pop(i, None)
    snaps.append([round(now), x, sig])
    # Mỗi giờ giữ một bản là đủ; bản mới nhất luôn được giữ
    keep, last = [], None
    for s in snaps[:-1]:
        if s[0] > now - 8 * 86400 and s[0] // HOUR != last:
            keep.append(s)
            last = s[0] // HOUR
    for s in keep[:-1]:
        s[2] = {}
    return keep + [snaps[-1]]


def net(snaps, i, now, hours):
    """Cộng riêng các quãng tăng và các quãng giảm. Trả về (vào, ra, số giờ có dữ liệu)."""
    L = [(s[0], s[1][i]) for s in snaps if i in s[1]]
    up = dn = cov = 0
    for (a, x), (b, y) in zip(L, L[1:]):
        if b <= now - hours * HOUR:
            continue
        cov += b - max(a, now - hours * HOUR)
        d = y - x
        if x and abs(d) / x > JUMP:
            continue
        up, dn = up + max(d, 0), dn + max(-d, 0)
    return up, dn, cov / HOUR


def table(snaps, tokens, have, where, now):
    out = {}
    for t in tokens:
        i, x = t["id"], snaps[-1][1].get(t["id"])
        if i in have or not x or not t["p"] or not t["mc"]:
            continue
        sh = x * t["p"] / t["mc"] * 100
        if not MIN_SHARE <= sh <= 100:
            continue
        a, b, _ = net(snaps, i, now, 24)
        a7, b7, cov = net(snaps, i, now, 168)
        p = t["p"]
        out[i] = {"res": round(x * p), "sh": round(sh, 2), "c7": round((a7 - b7) / x * 100, 2) if cov >= 160 else None, "c30": None,
                  "i": round(a * p), "o": round(b * p), "i7": round(a7 * p), "o7": round(b7 * p), "cov": round(cov, 1), "ch": where[i]}
    return out


def flows(tokens, plat, have, keys, post, encode, decode, multicall, cache, warn, say):
    def chain(c):
        name, url = RPC[c]
        A = [(t, plat[t["id"]][c].lower()) for t in tokens if t["id"] not in have
             and re.fullmatch(r"0x[0-9a-fA-F]{40}", (plat.get(t["id"]) or {}).get(c) or "")]

        def call(b):
            r = post(url, {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": multicall, "data": encode(b)}, "latest"]})
            if "result" not in r:
                raise RuntimeError(str(r.get("error", {}).get("message", ""))[:80])
            return decode(r["result"])
        try:
            Q = [(a, "313ce567") for _, a in A] + [(a, "70a08231" + k[2:]) for _, a in A for k in keys]
            with ThreadPoolExecutor(3) as ex:
                R = [x for g in ex.map(call, [Q[i:i + 800] for i in range(0, len(Q), 800)]) for x in g]
        except Exception as e:
            warn.append(f"Nạp rút sàn trên {name}: không tải được ({e})")
            return c, None
        n, out = len(keys), {}
        for j, (t, a) in enumerate(A):
            B = R[len(A) + j * n:len(A) + (j + 1) * n]
            # Thiếu dù chỉ một ví thì tổng sai, coi như không đọc được
            if R[j] is not None and R[j] <= 36 and None not in B:
                out[t["id"]] = (sum(B) / 10 ** R[j], a)
        return c, out
    with ThreadPoolExecutor(3) as ex:
        got = dict(ex.map(chain, RPC))
    down = {c for c, x in got.items() if x is None}
    x, where, sig = {}, {}, {}
    for t in tokens:
        i, mine = t["id"], [c for c in RPC if (plat.get(t["id"]) or {}).get(c)]
        # Có chain chưa đọc được thì bỏ cả lần chụp này của token, để khỏi tưởng nhầm là bị rút
        if i in have or not mine or any(c in down or i not in got[c] for c in mine):
            continue
        x[i] = sum(got[c][i][0] for c in mine)
        where[i] = RPC[max(mine, key=lambda c: got[c][i][0])][0]
        sig[i] = hashlib.md5(json.dumps([sorted(got[c][i][1] for c in mine), sorted(keys)]).encode()).hexdigest()[:8]
    f, now = cache / "chainbal.json", time.time()
    snaps = json.loads(f.read_text("utf-8")) if f.exists() else []
    if x:
        snaps = add(snaps, now, sig, x)
        f.write_text(json.dumps(snaps, separators=(",", ":")), "utf-8")
    out = table(snaps, [t for t in tokens if t["id"] in x], have, where, now) if x else {}
    say(f"  nạp rút trên {len(RPC) - len(down)} chain khác: {len(out)} token")
    return out
