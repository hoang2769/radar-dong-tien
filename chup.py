"""Chụp số dư ví lớn mỗi ngày cho các mạng không có sẵn lịch sử, rồi lấy cuối ngày trừ đầu ngày.

1. BNB Chain: đọc số dư ở đúng khối cuối ngày UTC. Node miễn phí chỉ nhớ khoảng một giờ, nên phải đọc ngay sau nửa đêm.
2. Mạng chỉ có danh sách ví lớn (HYPE, KAS, TRX, TON…): chụp danh sách ở lượt chạy đầu tiên sau nửa đêm, trễ quá SLACK thì bỏ ngày đó.
3. Mạng đọc được số cũ (XRP, XTZ, HBAR): số dư đúng cuối ngày, thiếu ngày nào đọc bù ngày đó.
Ngày nào thiếu một trong hai lần chụp thì để trống, không nội suy. Số dư không phải lệnh mua bán: ví nắm thêm có thể là mua, cũng có thể là được chuyển.
Chạy trong luồng riêng, song song với phần còn lại của collect.py.
"""
import gzip
import json
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import rank as RK

DAY, SLACK = 86400, 3 * 3600
GR = RK.GR[:5]
TOPN, HIST, LEAST = 2000, 180, 3          # số ví ghi mỗi lần chụp, số ngày giữ kết quả, số ngày ít nhất để vẽ
BIG = .0005                               # mạng không gắn nhãn đủ ví sàn: một ví đổi từ 0,05% nguồn cung trong ngày thì tách riêng
BSC = "https://bsc-rpc.publicnode.com"
EX = re.compile(r"binance|upbit|bithumb|coinbase|kraken|okx|okex|bybit|bitget|kucoin|gate\.?io|^gate\b|mexc|htx|huobi|crypto\.com|bitstamp|bitfinex|gemini|"
                r"robinhood|coinone|korbit|bitpanda|etoro|bitbank|coincheck|bitflyer|btcturk|revolut|uphold|bitso|indodax|bitvavo|bitrue|bingx|lbank|"
                r"poloniex|whitebit|coinex|exchange|bitkub|coinspot|swissborg|nexo|changenow|probit|bitmart|hashkey|paribu|luno|coins\.ph|^xt\b|biconomy|pionex|sbi|gmo|independent reserve|swyftx|coinjar|wirex|paypal|venmo", re.I)
HD = re.compile(r"foundation|treasury|burn|black ?hole|assistance|system|bridge|pool|elector|locker|baker|delegat|fund\b|ripple|staking|contract|hyperevm|validator|"
                r"airdrop|mining|miner|deployer|reserve|vault|hip-2|telegram|fragment", re.I)


def fetch(url, body=None, wait=45):
    r = urllib.request.Request(url, body and json.dumps(body).encode(), {"content-type": "application/json", "accept": "application/json", "user-agent": "Mozilla/5.0"})
    with urllib.request.urlopen(r, timeout=wait) as x:
        return json.load(x)


def ask(url, body=None, tries=5, nap=2):
    for k in range(tries):
        try:
            return fetch(url, body)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or k == tries - 1:
                raise
        except (OSError, ValueError):
            if k == tries - 1:
                raise
        time.sleep(nap * (k + 1))


# ---------- phép tính thuần, có kiểm thử ----------

def label(name):
    return "san" if EX.search(name or "") else "hd" if HD.search(name or "") else ""


def put(o, d, snap, cut=TOPN):
    """Ghi một lần chụp {ví: số dư} của ngày d. Chỉ ghi khi số dư đổi. Ví đã theo dõi mà không còn trong danh sách thì ghi mức cuối danh sách:
    nó không vượt mức đó, nên phần giảm là ít nhất chứ không đoán thêm."""
    L = sorted((a for a in snap if snap[a] > 0), key=lambda a: (-snap[a], a))
    lo = snap[L[cut - 1]] if len(L) >= cut else snap[L[-1]] if L else 0
    W = o.setdefault("w", {})
    for a in {*L[:cut], *W}:
        h = W.get(a)
        v = snap[a] if a in snap else min(lo, h[-1] if h else lo)
        v = float(f"{v:.10g}")
        if not h:
            W[a] = [d, v]
        elif h[-1] != v and h[-2] < d:
            h += [d, v]
    o.setdefault("lo", {})[str(d)] = lo
    o["D"] = sorted({*o.get("D", []), d})


def at(o, a, d):
    h, v = o["w"][a], None
    for i in range(0, len(h), 2):
        if h[i] <= d:
            v = h[i + 1]
    return v


def pair(o, d):
    """Số dư cuối ngày d−1 và cuối ngày d. Ví chưa có mặt ở lần trước thì lấy mức cuối danh sách lần đó làm mốc."""
    a, b, la, lb = {}, {}, o["lo"][str(d - 1)], o["lo"][str(d)]
    for w in o["w"]:
        y = at(o, w, d)
        if y is None:
            continue
        x = at(o, w, d - 1)
        a[w], b[w] = min(la, y) if x is None else x, y
    return a, b


def trim(o, today, keep=2):
    """Bỏ các lần chụp cũ hơn `keep` ngày, giữ số dư gần nhất trước đó; bỏ ví đã rơi xa khỏi danh sách."""
    lo = today - keep
    for a, h in list(o["w"].items()):
        while len(h) > 2 and h[2] <= lo:
            del h[:2]
    if len(o["w"]) > TOPN * 1.6:
        L = sorted(o["w"], key=lambda a: -max(o["w"][a][1::2]))
        o["w"] = {a: o["w"][a] for a in L[:int(TOPN * 1.3)]}
    o["D"] = [d for d in o["D"] if d >= lo]
    o["lo"] = {d: v for d, v in o["lo"].items() if int(d) in o["D"]}


def day(a, b, mine, big=None):
    """Từng nhóm hạng nắm thêm hay bớt: {"n": [ròng], "x": [phần đổi rất lớn, tách riêng], "t": [ví góp nhiều nhất nhóm đầu, đổi], "bl": [[đổi, ví]]}"""
    L = sorted(a, key=lambda w: (-max(a[w], b[w]), w))
    N, X, B, top = [], [], [], None
    f = lambda v: float(f"{v:.5g}")
    for lo, hi in GR:
        if len(L) < lo + .9 * (hi - lo):
            N.append(None), X.append(None)
            continue
        n = x = 0
        for w in L[lo - 1:hi]:
            v = b[w] - a[w]
            if w not in mine or not v:
                continue
            if big and abs(v) >= big:
                x += v
                B.append([f(v), w])
            else:
                n += v
                if lo == 1 and abs(v) > abs(top[1] if top else 0):
                    top = [w, f(v)]
        N.append(f(n)), X.append(f(x))
    return {"n": N, "x": X, "t": top, "bl": sorted(B, key=lambda z: -abs(z[0]))[:12]}


def chart(o, sup, info):
    """Gói số cho trang, cùng dạng với near.chart. Chưa đủ LEAST ngày thì chỉ báo ngày bắt đầu ghi."""
    R = {int(d): r for d, r in o.get("R", {}).items() if r["n"][0] is not None}
    now_ = {a: h[-1] for a, h in o["w"].items()}
    top = sorted(now_, key=lambda a: -now_[a])[:1000]
    ok = [a for a in top if not kind(o, a)]
    if not sup or not ok:
        return {}
    if len(R) < LEAST:
        return {"w": [min(o["D"]) + 1, len(top)]}
    d0, d1, seen = min(R), max(R), []

    def who(t):
        if not t:
            return None
        if t[0] not in seen:
            seen.append(t[0])
        return [seen.index(t[0]), t[1]]
    S = range(d0, d1 + 1)
    G = [{"k": [*k], "n": [R[d]["n"][j] if d in R else None for d in S], "x": [R[d]["x"][j] or 0 if d in R else 0 for d in S]} for j, k in enumerate(GR)]
    G = [g for g in G if any(v is not None for v in g["n"])]
    return {"d0": d0, "g": G, "t": [who(R[d]["t"]) if d in R else None for d in S], "a": seen,
            "bl": sorted(([d, *z] for d in R for z in R[d]["bl"]), key=lambda z: -abs(z[1]))[:80],
            "nb": {"n": len(ok), "p": round(sum(now_[a] for a in ok) / sup * 100, 1), "e": sum(kind(o, a) == "san" for a in top), **info}}


def kind(o, a):
    """'' là ví riêng, 'san' ví sàn, 'hd' hợp đồng hoặc ví của dự án. '?' chưa biết: chưa cộng."""
    return o.get("k", {}).get(a, "?" if o.get("ask") else "")


# ---------- nguồn ----------

def note(o, names):
    """Nhớ loại ví từ nhãn của nguồn."""
    K = o.setdefault("k", {})
    for a, n in names.items():
        if k := label(n):
            K[a] = k


def hype(o, stop):
    L, S = {}, 0
    for t in ("HYPE", "stakedHYPE"):
        x = ask(f"https://api.hypurrscan.io/holders/{t}")
        S = x["lastUpdate"]
        for a, v in x["holders"].items():
            L[a] = L.get(a, 0) + float(v)
    note(o, ask("https://api.hypurrscan.io/globalAliases"))
    for a in L:                                            # địa chỉ hệ thống của mạng
        if re.fullmatch(r"0x(00{20,}.*|20{30,}.*|(f|d|e){38,}.*)", a):
            o["k"][a] = "hd"
    return L, S


def kas(o, stop):
    x = ask("https://api.kaspa.org/addresses/top")[0]
    note(o, {z["address"]: z["name"] for z in ask("https://api.kaspa.org/addresses/names")})
    return {z["address"]: z["amount"] for z in x["ranking"]}, x["timestamp"] / 1000


def algo(o, stop):
    L, nx = {}, ""
    for _ in range(12):
        x = ask(f"https://mainnet-idx.algonode.cloud/v2/accounts?currency-greater-than=100000000000&limit=1000&exclude=all{nx}")
        L.update({z["address"]: z["amount"] / 1e6 for z in x["accounts"]})
        if not x.get("next-token"):
            return L, time.time()
        nx = "&next=" + x["next-token"]
    raise ValueError("danh sách quá dài")


def coinid(c):
    def f(o, stop):
        x = ask(f"https://chainz.cryptoid.info/{c}/api.dws?q=rich")
        return {z["addr"]: z["amount"] for z in x["rich1000"] if z["addr"] != "op_return"}, time.time()
    return f


def trx(o, stop):
    L, T = {}, {}
    for i in range(0, 1000, 50):
        x = ask(f"https://apilist.tronscanapi.com/api/account/list?sort=-balance&limit=50&start={i}", nap=5)
        for z in x["data"]:                                # totalBalance gồm cả phần đang stake
            L[z["address"]] = z["totalBalance"] / 1e6
            T[z["address"]] = z.get("addressTag") or ""
        for a, c in (x.get("contractMap") or {}).items():
            if c:
                o.setdefault("k", {})[a] = "hd"
        stop.wait(1.2)
        if stop.is_set():
            raise InterruptedError
    note(o, T)
    return L, time.time()


def trc(a, dec):
    def f(o, stop):
        L, T = {}, {}
        for i in range(0, 1000, 50):
            x = ask(f"https://apilist.tronscanapi.com/api/token_trc20/holders?contract_address={a}&limit=50&start={i}", nap=5)
            for z in x["trc20_tokens"]:
                L[z["holder_address"]] = int(z["balance"]) / 10 ** dec
                T[z["holder_address"]] = z.get("addressTag") or ""
            for w, c in (x.get("contractMap") or {}).items():
                if c and w in L:
                    o.setdefault("k", {})[w] = "hd"
            stop.wait(1.2)
            if stop.is_set():
                raise InterruptedError
        note(o, T)
        return L, time.time()
    return f


def tonkind(o, L, stop):
    """Hỏi ví nào là hợp đồng, ví nào có tên. Hỏi một lần rồi nhớ; ví chưa hỏi được thì chưa cộng."""
    o["ask"] = 1
    K = o.setdefault("k", {})
    A = [a for a in sorted(L, key=lambda a: -L[a])[:1200] if a not in K]
    for i in range(0, len(A), 100):
        try:
            for z in ask("https://tonapi.io/v2/accounts/_bulk", {"account_ids": A[i:i + 100]}, 2)["accounts"]:
                K[z["address"].upper()] = label(z.get("name")) or ("" if z.get("is_wallet") else "hd")
        except (OSError, ValueError, KeyError):
            break
        stop.wait(1.3)


def ton(o, stop):
    L = {}
    for i in (0, 1000):
        L.update({z["account"].upper(): int(z["balance"]) / 1e9 for z in ask(f"https://toncenter.com/api/v3/topAccountsByBalance?limit=1000&offset={i}")})
        stop.wait(1.5)
    t = time.time()
    tonkind(o, L, stop)
    return L, t


def jet(a, dec=9):
    def f(o, stop):
        L = {}
        for z in ask(f"https://toncenter.com/api/v3/jetton/wallets?jetton_address={a}&limit=1000&sort=desc")["jetton_wallets"]:
            w = z["owner"].upper()
            L[w] = L.get(w, 0) + int(z["balance"]) / 10 ** dec
        t = time.time()
        stop.wait(1.5)
        tonkind(o, L, stop)
        return L, t
    return f


def apt(o, stop):
    U = "https://api.mainnet.aptoslabs.com/v1/graphql"

    def q(x):
        r = ask(U, {"query": "{" + x + "}"})
        stop.wait(.6)
        return next(iter(r["data"].values()))
    L, less = {}, ""                                      # đi tiếp từ số dư nhỏ nhất đã thấy; dùng offset thì nguồn quá giờ
    for _ in range(14):
        try:
            X = q(f'current_fungible_asset_balances(where:{{asset_type:{{_eq:"0x1::aptos_coin::AptosCoin"}}{less}}},order_by:{{amount:desc}},limit:100){{owner_address amount}}')
        except (OSError, ValueError):                      # ví nhỏ quá nhiều nên nguồn quá giờ: dừng ở phần đã có nếu đủ dài
            if len(L) < 500:
                raise
            break
        if not X:
            break
        L.update({z["owner_address"]: z["amount"] / 1e8 for z in X})
        less = f',amount:{{_lt:{X[-1]["amount"]}}}'
    return L, time.time()


class Xrp:
    """Số dư ở sổ cái cuối mỗi ngày. Mỗi lần hỏi biết luôn lần đổi trước đó, nên nhảy qua được những ngày ví đứng yên."""
    U, GAP = "https://xrplcluster.com", .085                # giây giữa hai lượt hỏi, dưới mức nguồn cho phép

    def __init__(self):
        self.lock, self.next = threading.Lock(), 0

    def rpc(self, m, p):
        for k in range(8):
            with self.lock:
                self.next = t = max(time.time(), self.next + self.GAP)
            time.sleep(max(0, t - time.time()))
            r = ask(self.U, {"method": m, "params": [p]})
            r = r.get("result", r)
            if r.get("error") not in ("tooBusy", "slowDown"):
                return r
            with self.lock:                                # nguồn báo hết lượt: mọi luồng cùng nghỉ
                self.next = max(self.next, time.time() + 12)
        raise TimeoutError("nguồn bận lâu")

    def head(self, n):
        r = self.rpc("ledger", {"ledger_index": n})
        return (r["ledger_index"], r["ledger"]["close_time"] + 946684800) if "ledger" in r else (None, None)

    def last(self, days):
        """{ngày: sổ cái cuối ngày}"""
        n, t = self.head("validated")
        out = {}
        for d in sorted(days, reverse=True):
            e = (d + 1) * DAY
            n = RK.end_block(e, lambda i: self.head(i)[1], n - max(1, round((t - e) / 3.9)), 3.9)
            out[d], t = n, e
        return out

    def wallets(self, o):
        X = ask("https://api.xrpscan.com/api/v1/balances")
        note(o, {z["account"]: (z.get("name") or {}).get("name") or "" for z in X[:TOPN]})
        return {z["account"]: z["balance"] / 1e6 for z in X[:1300]}

    def one(self, a, E):
        """{ngày: số dư} cho mọi ngày trong E."""
        out, D = {}, sorted(E, reverse=True)
        while D:
            r = self.rpc("account_info", {"account": a, "ledger_index": E[D[0]]})
            if r.get("error") == "actNotFound":
                return {**out, **dict.fromkeys(D, 0)}
            z = r["account_data"]
            same = [d for d in D if E[d] >= z["PreviousTxnLgrSeq"]] or D[:1]
            out.update(dict.fromkeys(same, int(z["Balance"]) / 1e6))
            D = D[len(same):]
        return out

    def read(self, o, A, days, stop, n=6):
        E, out = self.last(days), {}

        def f(a):
            if stop.is_set():
                raise InterruptedError
            return self.one(a, E)
        with ThreadPoolExecutor(n) as x:
            for a, r in zip(A, x.map(f, A)):
                out[a] = r
        return out


class Xtz:
    U = "https://api.tzkt.io/v1/accounts"

    def wallets(self, o):
        X = ask(f"{self.U}?sort.desc=balance&limit=1300&select=address,alias,type,balance")
        K = o.setdefault("k", {})
        note(o, {z["address"]: z.get("alias") or "" for z in X})
        for z in X:                                        # bên xác thực và hợp đồng giữ hộ nhiều người, không phải một chủ
            if z["type"] != "user" and not K.get(z["address"]):
                K[z["address"]] = "hd"
        return {z["address"]: z["balance"] / 1e6 for z in X}

    def read(self, o, A, days, stop, n=4):
        lo, hi = min(days), max(days)

        def f(a):
            if stop.is_set():
                raise InterruptedError
            if kind(o, a):                                 # không cộng nên không cần đọc lịch sử, chỉ giữ chỗ trong bảng hạng
                return None
            for q in (f"limit={60 if len(days) < 4 else 10000}", "limit=10000", "step=1000&limit=10000"):
                L = ask(f"{self.U}/{a}/balance_history?sort.desc=level&{q}")
                T = [(day_of(z["timestamp"]), z["balance"] / 1e6) for z in L]
                if len(L) < int(q.split("limit=")[1]) or T[-1][0] <= lo:
                    break
            r = {}
            for d in range(lo, hi + 1):
                r[d] = next((v for k, v in T if k <= d), 0)
            return r
        with ThreadPoolExecutor(n) as x:
            return dict(zip(A, x.map(f, A)))


def day_of(s):
    import calendar
    return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")) // DAY


class Hbar:
    U = "https://mainnet-public.mirrornode.hedera.com"

    def wallets(self, o):
        L, p = {}, "/api/v1/balances?account.balance=gte:150000000000000&limit=100"
        for _ in range(60):
            r = ask(self.U + p)
            L.update({z["account"]: z["balance"] / 1e8 for z in r["balances"]})
            p = r["links"]["next"]
            if not p:
                break
        else:
            raise ValueError("danh sách quá dài")
        K = o.setdefault("k", {})
        for a in L:
            if int(a.split(".")[2]) < 1000:                # tài khoản hệ thống và kho của mạng
                K[a] = "hd"
        return dict(sorted(L.items(), key=lambda z: -z[1])[:1300])

    def read(self, o, A, days, stop, n=3):
        def f(j):
            d, B = j
            if stop.is_set():
                raise InterruptedError
            r = ask(f"{self.U}/api/v1/balances?limit=100&timestamp=lte:{(d + 1) * DAY}&" + "&".join("account.id=" + a for a in B))
            if not r.get("timestamp") or (d + 1) * DAY - float(r["timestamp"]) > 3600:
                raise ValueError("nguồn không còn số ngày cũ")
            G = {z["account"]: z["balance"] / 1e8 for z in r["balances"]}
            return [(a, d, G.get(a, 0)) for a in B]
        out = {a: {} for a in A}
        with ThreadPoolExecutor(n) as x:
            for L in x.map(f, [(d, A[i:i + 100]) for d in days for i in range(0, len(A), 100)]):
                for a, d, v in L:
                    out[a][d] = v
        return out


I = lambda s, u, ad: {"s": s, "u": u, "ad": ad}
TS, TV = I("Tronscan", "https://tronscan.org", "https://tronscan.org/#/address/"), I("TON Center", "https://toncenter.com", "https://tonviewer.com/")
# id coin: (nguồn, thông tin cho trang). Cùng một dòng là cùng một trang web, đọc lần lượt; các dòng chạy song song.
LISTS = [
    [("hyperliquid", hype, I("Hypurrscan", "https://hypurrscan.io", "https://hypurrscan.io/address/"))],
    [("kaspa", kas, I("Kaspa.org", "https://kaspa.org", "https://explorer.kaspa.org/addresses/"))],
    [("algorand", algo, I("AlgoNode", "https://algonode.io", "https://allo.info/account/"))],
    [("aptos", apt, I("Aptos Labs", "https://aptoslabs.com", "https://explorer.aptoslabs.com/account/"))],
    [("dash", coinid("dash"), I("CryptoID", "https://chainz.cryptoid.info", "https://chainz.cryptoid.info/dash/address.dws?")),
     ("digibyte", coinid("dgb"), I("CryptoID", "https://chainz.cryptoid.info", "https://chainz.cryptoid.info/dgb/address.dws?"))],
    [("the-open-network", ton, TV), ("notcoin", jet("EQAvlWFDxGF2lXm67y4yzC17wYKD9A0guwPkMs1gOsM__NOT"), TV),
     ("dogs-2", jet("EQCvxJy4eG8hyHBFsZ7eePxrRsUQSFE_jpptRAYBmcG_DOGS"), TV), ("catizen", jet("EQD-cvR0Nz6XAyRBvbhz-abTrRC6sI5tvHvvpeQraV9UAAD7"), TV)],
    [("tron", trx, TS), ("just", trc("TCFLL5dx5ZJdKnWuesXxi1VPwjLVmWZZy9", 18), TS), ("sun-token", trc("TSSMHYeV2uE9qYH95DqyoCuNCzEL1NvU3S", 18), TS),
     ("wink", trc("TLa2f6VPqDgRE67v1736s7bJ8Ray5wYjU7", 6), TS), ("bittorrent", trc("TAFjULxiVgT4qWk6UZwjqwZXTSaGaqnVp4", 18), TS),
     ("htx-dao", trc("TUPM7K8REVzD2UdV4R5fe5M8XbnR2DdoJ6", 18), TS)],
]
PAST = [("ripple", Xrp, 180, I("XRPSCAN", "https://xrpscan.com", "https://xrpscan.com/account/")),
        ("tezos", Xtz, 180, I("TzKT", "https://tzkt.io", "https://tzkt.io/")),
        ("hedera-hashgraph", Hbar, 45, I("Hedera Mirror Node", "https://hedera.com", "https://hashscan.io/mainnet/account/"))]
INFO = {i: x for g in LISTS for i, _, x in g} | {i: x for i, _, _, x in PAST}


def past(o, src, days, stop):
    """Đọc đúng số dư cuối các ngày còn thiếu, kèm ngày liền trước để trừ."""
    now_ = src.wallets(o)
    A = list(dict.fromkeys([*now_, *sorted(o.get("w", {}), key=lambda a: -o["w"][a][-1])]))[:1400]
    need = sorted({x for d in days for x in (d - 1, d)})
    R = src.read(o, A, need, stop)
    o["w"], o["D"], o["lo"] = {}, need, {str(d): 0 for d in need}
    for a in A:
        r = R.get(a)
        if r is None:                                      # không cộng, chỉ giữ chỗ
            o["w"][a] = [need[0], float(f"{now_.get(a, 0):.10g}")]
            continue
        h = o["w"][a] = []
        for d in need:
            v = float(f"{r[d]:.10g}")
            if not h or h[-1] != v:
                h += [d, v]


def settle(o, sup, today):
    """Tính các ngày có đủ hai lần chụp liền nhau, rồi dọn."""
    R = o.setdefault("R", {})
    for d in o.get("D", []):
        if d - 1 in o["D"] and str(d) not in R and d < today:
            a, b = pair(o, d)
            R[str(d)] = day(a, b, {w for w in a if not kind(o, w)}, BIG * sup)
    o["R"] = {d: r for d, r in R.items() if int(d) >= today - HIST}
    if o.get("D"):
        trim(o, max(o["D"]) + 1, 1)


class Job:
    def __init__(self, cache, seed=True):
        self.f, self.stop, self.err, self.new = cache / "chup.json", threading.Event(), [], []
        self.st = json.loads(self.f.read_text("utf-8")) if self.f.exists() else {}
        gz = Path(__file__).with_name("chup_seed.json.gz")
        if seed and gz.exists():
            for i, o in json.loads(gzip.decompress(gz.read_bytes())).items():
                if i not in self.st:
                    self.st[i] = o
                else:                                      # ngày web tự đọc được giữ nguyên, bộ dựng sẵn chỉ bù ngày thiếu
                    self.st[i]["R"] = {**o.get("R", {}), **self.st[i].get("R", {})}
        self.th = [threading.Thread(target=self.lists, args=(g,), daemon=True) for g in LISTS] + [threading.Thread(target=self.olds, args=p[:3], daemon=True) for p in PAST]

    def start(self):
        for t in self.th:
            t.start()
        return self

    def guard(self, i, f):
        """Đọc trên bản nháp, xong hẳn mới thay bản cũ."""
        o = json.loads(json.dumps(self.st.get(i, {})))
        try:
            f(o)
            if not self.stop.is_set():
                self.st[i] = o
                self.new.append(i)
        except InterruptedError:
            pass
        except Exception as e:
            self.err.append(f"{i}: {type(e).__name__} {str(e)[:50]}")

    def lists(self, g):
        for i, f, _ in g:
            t = time.time()
            d = int(t // DAY) - 1
            if t % DAY > SLACK or d in self.st.get(i, {}).get("D", []) or self.stop.is_set():
                continue

            def go(o):
                L, at_ = f(o, self.stop)
                if not (d + 1) * DAY - 900 <= at_ <= (d + 1) * DAY + SLACK:
                    raise ValueError("số của nguồn không phải lúc nửa đêm")
                if len(L) < 500:
                    raise ValueError(f"danh sách chỉ có {len(L)} ví")
                put(o, d, L)
            self.guard(i, go)

    def olds(self, i, S, back):
        t = time.time()
        hi = int(t // DAY) - 1 - (t % DAY < 1800)
        R = self.st.get(i, {}).get("R", {})
        days = [d for d in range(hi - back + 1, hi + 1) if str(d) not in R]
        if not R:
            return
        days = [d for d in days if d >= hi - 7]                      # lịch sử xa nằm trong bộ dựng sẵn, ở đây chỉ bù tuần gần nhất
        if days:
            self.guard(i, lambda o: past(o, S(), days, self.stop))

    def finish(self, tokens, out_dir, say, wait=25):
        t0 = time.time()
        for t in self.th:
            t.join(max(0, wait - (time.time() - t0)))
        self.stop.set()
        for t in self.th:
            t.join(12)
        T, today, n, w = {t["id"]: t for t in tokens if t.get("mc") and t.get("p")}, int(time.time() // DAY), 0, 0
        g = out_dir / "gom.json"
        G = json.loads(g.read_text("utf-8")) if g.exists() else None
        for i, o in list(self.st.items()):
            if i not in T or i not in INFO:
                continue
            try:
                sup = T[i]["mc"] / T[i]["p"]
                settle(o, sup, today)
                r = chart(o, sup, INFO[i])
            except Exception as e:
                self.err.append(f"{i}: {type(e).__name__} {str(e)[:50]}")
                continue
            if r:
                p = out_dir / "gom" / (i + ".json")
                p.parent.mkdir(parents=True, exist_ok=True)
                x = json.loads(p.read_text("utf-8")) if p.exists() else {}
                p.write_text(json.dumps({**x, "r": r}, separators=(",", ":"), allow_nan=False), "utf-8")
                k = len([v for v in r["g"][0]["n"] if v is not None]) if "g" in r else 0
                n, w = n + bool(k), w + (not k)
                if G:
                    G["h"][i] = [*(G["h"].get(i) or [0, 0, 0, 0])[:3], k]
        self.f.write_text(json.dumps(self.st, separators=(",", ":")), "utf-8")
        if G:
            g.write_text(json.dumps(G, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8")
        say(f"  chụp ví: {n} coin có biểu đồ, {w} coin đang ghi, lượt này đọc {len(self.new)}" + "".join("; " + e for e in self.err[:6]))


# ---------- BNB Chain ----------

class Bsc:
    """Số dư cuối ngày của ví lớn trên BNB Chain. Kết quả cùng dạng với rank.py để trang vẽ y như coin Ethereum."""

    def __init__(self, cache, enc, dec, multi):
        self.f, self.enc, self.dec, self.multi, self.err = cache / "chup_bsc.json", enc, dec, multi, ""
        self.st = json.loads(self.f.read_text("utf-8")) if self.f.exists() else {}
        H = json.loads((cache / "holders.json").read_text("utf-8"))["t"] if (cache / "holders.json").exists() else {}
        try:
            old = json.loads((cache / "rank.json").read_text("utf-8")).get("t", {})
        except (OSError, ValueError):
            old = {}
        self.jobs = {i: (old[i]["a"], [x for x, _ in h.get("top", [])] + h.get("more", [])) for i, h in H.items()
                     if h.get("c") == "binance-smart-chain" and h.get("top") and old.get(i, {}).get("a")}
        self.th = threading.Thread(target=self.run, daemon=True)

    def start(self):
        self.th.start()
        return self

    def run(self):
        try:
            t = time.time()
            d = int(t // DAY) - 1
            todo = {i: j for i, j in self.jobs.items() if d not in self.st.get(i, {}).get("D", [])}
            if t % DAY > SLACK or not todo:
                return
            N = RK.Node(BSC)
            when = lambda n: (b := N.ask("eth_getBlockByNumber", [hex(n), False])) and int(b["timestamp"], 16)
            head = int(N.ask("eth_blockNumber", []), 16) - 5
            e = (d + 1) * DAY
            n = RK.end_block(e, when, min(head, head - round((when(head) - e) / .45)), .45)
            try:
                N.ask("eth_getBalance", ["0x" + "0" * 40, hex(n)], 3)
            except RuntimeError:                           # node đã quên khối nửa đêm: lấy khối hiện tại, lệch tối đa SLACK
                n = head
            for i, (a, L) in todo.items():
                o = json.loads(json.dumps(self.st.get(i, {})))
                if o.get("a") != a:
                    o = {"a": a}
                A = list(dict.fromkeys([*L, *o.get("w", {})]))[:RK.KEEP]
                V = []
                for k in range(0, len(A), 1000):
                    V += self.dec(N.ask("eth_call", [{"to": self.multi, "data": self.enc([(a, RK.bal(x)) for x in A[k:k + 1000]])}, hex(n)]))
                if None in V or len(V) != len(A):
                    raise ValueError(f"{i} thiếu số dư")
                exact(o, d, dict(zip(A, V)))
                self.st[i] = o
        except Exception as e:
            self.err = f"; BNB Chain: {type(e).__name__} {str(e)[:60]}"

    def fill(self, jobs, D, QC, say):
        """jobs của rank.py. Ghi thêm kết quả vào D và QC cho coin BNB Chain."""
        self.th.join(180)
        today, n = int(time.time() // DAY), 0
        for i, j in jobs.items():
            o = self.st.get(i)
            if j["c"] != "binance-smart-chain" or not o or self.th.is_alive():
                continue
            mine, R = j["mine"](list(o["w"])), o.setdefault("R", {})
            S = lambda d: {a: v for a in o["w"] if (v := at(o, a, d)) is not None}
            for d in o["D"]:
                if d - 1 in o["D"] and str(d) not in R:
                    b, a = S(d), S(d - 1)
                    b = {w: b[w] for w in a}               # ví mới theo dõi chưa có số dư hôm trước: hôm sau mới cộng
                    g, top = RK.split(a, b, mine)
                    R[str(d)] = [[*(v if v is None else float(f"{v:.5g}") for v in g), top and [top[0], float(f"{top[1]:.5g}")]], RK.clusters(a, b, mine)]
            o["R"] = R = {d: v for d, v in R.items() if int(d) >= today - HIST}
            last = max(o["D"])
            W = {str(k): RK.movers(S(last - k), S(last), mine, 1000) for k in RK.BACK if last - k in o["D"]}
            trim_days(o, last - 31)
            if len(R) >= LEAST:
                n += 1
            D[i], QC[i] = {d: v[0] for d, v in R.items()}, ({d: v[1] for d, v in R.items()}, {"d": last, "k": 1000, "w": W} if W else None)
        if not self.th.is_alive():
            self.f.write_text(json.dumps(self.st, separators=(",", ":")), "utf-8")
        w = [o for o in self.st.values() if o.get("D")]
        say(f"  ví BNB Chain: {len(self.jobs)} coin, {len(w)} coin đã chụp, {n} coin đủ {LEAST} ngày{self.err}")


def exact(o, d, snap):
    """Ghi số dư đọc thẳng từ hợp đồng, không có mức cuối danh sách. Chỉ ghi khi đổi."""
    W = o.setdefault("w", {})
    for a, v in snap.items():
        v, h = float(f"{v:.12g}"), W.get(a)
        if not h:
            W[a] = [d, v]
        elif h[-1] != v:
            h += [d, v]
    o["D"] = sorted({*o.get("D", []), d})


LIVE = None                               # phần BNB Chain của lượt chạy này, gom.py lấy kết quả ở đây


def trim_days(o, lo):
    for h in o["w"].values():
        while len(h) > 2 and h[2] <= lo:
            del h[:2]
    o["D"] = [d for d in o["D"] if d >= lo]
