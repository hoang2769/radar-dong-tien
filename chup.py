"""Chụp số dư ví lớn mỗi ngày cho các mạng không có sẵn lịch sử, rồi lấy cuối ngày trừ đầu ngày.

1. BNB Chain: đọc số dư ở đúng khối cuối ngày UTC. Node miễn phí chỉ nhớ khoảng một giờ, nên phải đọc ngay sau nửa đêm.
2. Mạng chỉ có danh sách ví lớn (HYPE, KAS, TRX, TON…): chụp danh sách ở lượt chạy đầu tiên sau nửa đêm, trễ quá SLACK thì bỏ ngày đó.
3. Mạng đọc được số cũ (XRP, XTZ, HBAR): số dư đúng cuối ngày, thiếu ngày nào đọc bù ngày đó.
Ngày nào thiếu một trong hai lần chụp thì để trống, không nội suy. Số dư không phải lệnh mua bán: ví nắm thêm có thể là mua, cũng có thể là được chuyển.
Chạy trong luồng riêng, song song với phần còn lại của collect.py.
"""
import base64
import gzip
import hashlib
import heapq
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import rank as RK

DAY, SLACK = 86400, 3 * 3600
GR = RK.GR[:5]
MANY = 10                                 # đứng trong nhóm đầu của chừng này coin Solana thì coi là ví phục vụ nhiều người
TOPN, HIST, LEAST = 2000, 180, 3          # số ví ghi mỗi lần chụp, số ngày giữ kết quả, số ngày ít nhất để vẽ
BIG = .0005                               # mạng không gắn nhãn đủ ví sàn: một ví đổi từ 0,05% nguồn cung trong ngày thì tách riêng
BSC = "https://bsc-rpc.publicnode.com"
EX = re.compile(r"binance|upbit|bithumb|coinbase|kraken|okx|okex|bybit|bitget|kucoin|gate\.?io|^gate\b|mexc|htx|huobi|crypto\.com|bitstamp|bitfinex|gemini|"
                r"robinhood|coinone|korbit|bitpanda|etoro|bitbank|coincheck|bitflyer|btcturk|revolut|uphold|bitso|indodax|bitvavo|bitrue|bingx|lbank|"
                r"poloniex|whitebit|coinex|exchange|bitkub|coinspot|swissborg|nexo|changenow|probit|bitmart|hashkey|paribu|luno|coins\.ph|^xt\b|biconomy|pionex|sbi|gmo|independent reserve|swyftx|coinjar|wirex|paypal|venmo", re.I)
HD = re.compile(r"foundation|treasury|burn|black ?hole|assistance|system|bridge|pool|protocol labs|elector|locker|baker|delegat|fund\b|ripple|staking|contract|hyperevm|validator|"
                r"airdrop|mining|miner|deployer|reserve|vault|hip-2|telegram|fragment", re.I)


def fetch(url, body=None, wait=45):
    r = urllib.request.Request(url, body and json.dumps(body).encode(), {"content-type": "application/json", "accept": "application/json", "user-agent": "Mozilla/5.0"})
    with urllib.request.urlopen(r, timeout=wait) as x:
        return json.load(x)


def ask(url, body=None, tries=5, nap=2):
    for k in range(tries):
        w = nap * (k + 1)
        try:
            return fetch(url, body)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or k == tries - 1:
                raise
            r = (e.headers or {}).get("Retry-After") or ""
            w = max(w, min(90, int(r) + 1)) if r.isdigit() else w      # nguồn bảo chờ bao lâu thì chờ bấy lâu
        except (OSError, ValueError):
            if k == tries - 1:
                raise
        time.sleep(w)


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
            "nb": {"n": len(ok), "p": round(sum(now_[a] for a in ok) / sup * 100, 1), "e": sum(kind(o, a) == "san" for a in top), "m": sum(kind(o, a) == "nh" for a in top), **info}}


def bolai(a, b):
    """Lãi stake tự cộng vào số dư, gần như cùng một tỷ lệ cho mọi người. Lấy mức giữa của các ví chỉ nhích lên rất nhẹ làm lãi rồi trừ đi;
    phần còn lại nhỏ hơn chính mức lãi đó thì coi là ví đứng yên."""
    L = sorted(r for w in a if a[w] > 0 and 0 < (r := b[w] / a[w] - 1) < .002)
    m = L[len(L) // 2] if len(L) >= 50 else 0
    return {w: a[w] if abs(v := b[w] - a[w] * (1 + m)) <= a[w] * max(m, 2e-5) else a[w] + v for w in b}


def kind(o, a):
    """'' là ví riêng, 'san' ví sàn, 'hd' hợp đồng hoặc ví của dự án, 'nh' ví đứng đầu ở nhiều coin. '?' chưa biết: chưa cộng."""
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


def nghi(stop, s):
    if stop.wait(s):
        raise InterruptedError


def icp(o, stop):
    L = {}
    for i in range(0, 1500, 100):
        for z in ask(f"https://ledger-api.internetcomputer.org/accounts?limit=100&offset={i}&sort_by=-balance")["accounts"]:
            L[z["account_identifier"]] = int(z["balance"]) / 1e8
        nghi(stop, .3)
    return L, time.time()


def stx(o, stop):
    L, K = {}, o.setdefault("k", {})
    for i in range(0, 1400, 200):
        for z in ask(f"https://api.hiro.so/extended/v1/tokens/ft/stx/holders?limit=200&offset={i}", nap=8)["results"]:
            L[z["address"]] = int(z["balance"]) / 1e6
            if "." in z["address"]:                        # địa chỉ có dấu chấm là hợp đồng
                K[z["address"]] = "hd"
        nghi(stop, 1.5)
    return L, time.time()


def egld(o, stop):
    X = ask("https://api.multiversx.com/accounts?size=1300&sort=balance&order=desc")
    K = o.setdefault("k", {})
    for z in X:
        if z["address"].startswith("erd1" + "q" * 12):     # địa chỉ hợp đồng bắt đầu bằng một dãy số không
            K[z["address"]] = "hd"
    note(o, {z["address"]: (z.get("assets") or {}).get("name") or "" for z in X})
    return {z["address"]: int(z["balance"]) / 1e18 for z in X}, time.time()


def qtum(o, stop):
    L = {}
    for i in range(0, 1300, 100):
        for z in ask(f"https://qtum.info/api/misc/rich-list?limit=100&offset={i}")["list"]:
            L[z["address"]] = int(z["balance"]) / 1e8
            if re.fullmatch(r"[0-9a-f]{40}", z["address"]):
                o.setdefault("k", {})[z["address"]] = "hd"
        nghi(stop, .5)
    return L, time.time()


def flux(o, stop):
    X = ask("https://explorer.runonflux.io/api/statistics/richest-addresses-list")
    return {z["address"]: z["balance"] for z in X}, time.time()


def qubic(o, stop):
    """Danh sách hạng của nguồn chỉ làm mới theo kỳ, nên chỉ lấy tên ví ở đó rồi hỏi số dư hiện tại từng ví."""
    U, A, d = "https://rpc.qubic.org/v1/", [], int(time.time() // DAY)
    if o.get("tam", {}).get("d") != d:
        for p in range(1, 7):
            A += [z["identity"] for z in ask(f"{U}rich-list?page={p}&pageSize=100", nap=5)["richList"]["entities"]]
            nghi(stop, 1)
        o["tam"] = {"d": d, "a": A, "v": {}}
    A, L = o["tam"]["a"], o["tam"]["v"]                    # nguồn giới hạn lượt hỏi: hỏi lần lượt, chưa xong thì lượt chạy sau hỏi tiếp
    for a in A:
        if a not in L:
            L[a] = int(ask(U + "balances/" + a, nap=5)["balance"]["balance"])
            nghi(stop, .1)
    o.pop("tam")
    for a in L:
        if re.fullmatch(r"[A-Z]A{50,}[A-Z]{4}", a):        # địa chỉ hợp đồng của mạng
            o.setdefault("k", {})[a] = "hd"
    return L, time.time()


def rif(o, stop):
    U, nx, L, T = "https://rootstock.blockscout.com/api/v2/tokens/0x2acc95758f8b5f583470ba265eb685a8f45fc9d5/holders", "", {}, {}
    for _ in range(24):
        x = ask(U + nx)
        for z in x["items"]:
            a = z["address"]
            L[a["hash"]] = int(z["value"]) / 1e18
            T[a["hash"]] = a.get("name") or ""
            if a.get("is_contract"):
                o.setdefault("k", {})[a["hash"]] = "hd"
        if not x.get("next_page_params"):
            break
        nx = "?" + "&".join(f"{k}={'null' if v is None else v}" for k, v in x["next_page_params"].items())
        nghi(stop, .4)
    note(o, T)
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
        doc = lambda d: self.rpc("account_info", {"account": a, "ledger_index": E[d]})
        while D:
            r = doc(D[0])
            if r.get("error") == "actNotFound":            # chưa có ví, hoặc chủ đã xóa ví: còn ở ngày cũ nhất thì tìm ngày bị xóa
                if len(D) == 1 or doc(D[-1]).get("error") == "actNotFound":
                    return {**out, **dict.fromkeys(D, 0)}
                i, j = 0, len(D) - 1                       # D[i] không còn ví, D[j] còn
                while j - i > 1:
                    m = (i + j) // 2
                    i, j = (m, j) if doc(D[m]).get("error") == "actNotFound" else (i, m)
                out.update(dict.fromkeys(D[:j], 0))
                D = D[j:]
                continue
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


RONG = re.compile(r"0x(00{20,}.*|20{30,}.*|010{30,}.*|(f|d|e){38,}.*|0{30,}dead)", re.I)     # địa chỉ hệ thống, địa chỉ đốt


class Evm:
    """Coin gốc của mạng kiểu Ethereum. Node còn nhớ khối cũ nên đọc đúng số dư ở khối cuối mỗi ngày, cả danh sách trong một lượt hỏi."""

    def __init__(self, rpc, rich, step, size=1400, code=None, san=()):
        self.u, self.rich, self.step, self.size, self.code, self.san = rpc, rich, step, size, code or rpc, san

    def rpc(self, m, p):
        for k in range(5):
            r = ask(self.u, {"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, nap=15)
            if r.get("result") is not None:
                return r["result"]
            time.sleep(1 + 2 * k)
        raise RuntimeError(str(r.get("error"))[:60])

    def last(self, days):
        """{ngày: khối cuối ngày}"""
        when = lambda n: int(self.rpc("eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)
        n = int(self.rpc("eth_blockNumber", []), 16) - 5
        t, out = when(n), {}
        for d in sorted(days, reverse=True):
            e = (d + 1) * DAY
            n = RK.end_block(e, when, n - max(1, round((t - e) / self.step)), self.step)
            out[d], t = n, e
        return out

    def wallets(self, o):
        L, K = self.rich(o), o.setdefault("k", {})
        o["ask"] = 1                                       # chưa biết ví riêng hay hợp đồng thì chưa cộng
        for a in L:
            if RONG.fullmatch(a):
                K[a] = "hd"
            elif a in self.san:
                K[a] = "san"
        N = [a for a in L if a not in K]
        for i in range(0, len(N), 20):
            try:
                X = ask(self.code, [{"jsonrpc": "2.0", "id": j, "method": "eth_getCode", "params": [a, "latest"]} for j, a in enumerate(N[i:i + 20])])
                for z in X:                                # 0xef0100 là ví thường có gắn lệnh, không phải hợp đồng
                    c = z["result"]
                    K[N[i + z["id"]]] = "" if c == "0x" or c.startswith("0xef0100") else "hd"
            except (OSError, ValueError, KeyError, TypeError):
                break
        return L

    def read(self, o, A, days, stop, n=1):
        import onchain as ON
        E = self.last(days)

        def f(j):
            d, B = j
            nghi(stop, 4)                                  # nguồn tính lượt hỏi theo độ nặng, đọc khối cũ là nặng nhất
            V = ON.decode_calls(self.rpc("eth_call", [{"to": ON.MULTICALL, "data": ON.encode_calls([(ON.MULTICALL, "4d2301cc" + "0" * 24 + a[2:].lower()) for a in B])}, hex(E[d])]))
            if len(V) != len(B) or None in V:
                raise ValueError("thiếu số dư")
            return d, B, V
        out = {a: {} for a in A}
        with ThreadPoolExecutor(n) as x:
            for d, B, V in x.map(f, [(d, A[i:i + self.size]) for d in days for i in range(0, len(A), self.size)]):
                for a, v in zip(B, V):
                    out[a][d] = v / 1e18
        return out


def avax(o, chain=43114):
    """Danh sách của Routescan: 100 ví một trang."""
    L, nx = {}, ""
    for _ in range(13):
        x = ask(f"https://api.routescan.io/v2/network/mainnet/evm/{chain}/addresses?sort=balance,desc&limit=100{nx}")
        L.update({z["address"].lower(): int(float(z["balance"])) / 1e18 for z in x["items"]})
        if not x["link"].get("nextToken"):
            break
        nx = "&next=" + urllib.parse.quote(x["link"]["nextToken"])
    return L


def eth():
    """Ethereum. ETH đem đi stake nằm chung trong một hợp đồng, không biết của ai, nên chỉ có ETH để trong ví."""
    X = json.loads(Path(__file__).with_name("exchange_wallets.json").read_text("utf-8"))
    return Evm(RK.NODE["ethereum"], lambda o: avax(o, 1), 12, code="https://ethereum-rpc.publicnode.com", san={a.lower() for L in X.values() if isinstance(L, list) for a in L})


def flr(o, stop):
    """Flare: trang khám phá chính thức, 50 ví một trang, mỗi ngày đọc một lần."""
    L, K, nx = {}, o.setdefault("k", {}), ""
    for _ in range(26):
        x = ask("https://flare-explorer.flare.network/api/v2/addresses" + nx)
        for z in x["items"]:
            a = z["hash"].lower()
            L[a] = int(z["coin_balance"]) / 1e18
            K[a] = "hd" if z.get("is_contract") or RONG.fullmatch(a) else label(z.get("name"))
        if not x.get("next_page_params"):
            break
        nx = "?" + "&".join(f"{k}={'null' if v is None else v}" for k, v in x["next_page_params"].items())
        nghi(stop, 1)
    return L, time.time()


class Dot:
    """Mạng Polkadot và Kusama. Node đọc được số dư ở khối cũ nhưng không có danh sách ví lớn: danh sách đầu nằm trong bộ dựng sẵn,
    mỗi lượt chạy quét thêm một phần trong tổng số tài khoản để bắt ví lớn mới. Số dư gồm cả phần đang stake."""
    ACC = "0x26aa394eea5630e07c48ae0c9558cef7b99d880ec681799c0cf30e8886371da9"
    NOW = "0xf0c365c3cf59d671eb72da0e7a4113c49f1f0515f462cdcf84e0f1d6045dfcbb"

    def __init__(self, host, dec, ss, low, step, part):
        self.u, self.dec, self.ss, self.low, self.step, self.part = f"https://{host}", 10 ** dec, ss, low, step, part

    def rpc(self, m, p):
        for k in range(5):
            r = ask(self.u, {"jsonrpc": "2.0", "id": 1, "method": m, "params": p})
            if r.get("result") is not None:
                return r["result"]
            time.sleep(1 + 2 * k)
        raise RuntimeError(str(r.get("error"))[:60])

    def val(self, v):
        b = bytes.fromhex(v[2:]) if v else b"\0" * 48      # số dư tự do cộng phần đang giữ lại
        return (int.from_bytes(b[16:32], "little") + int.from_bytes(b[32:48], "little")) / self.dec

    def name(self, h):
        b = bytes([self.ss]) + bytes.fromhex(h)
        return to58(b + hashlib.blake2b(b"SS58PRE" + b).digest()[:2])

    pub = staticmethod(lambda a: un58(a, 35)[1:33])

    def key(self, a):
        b = self.pub(a)
        return self.ACC + hashlib.blake2b(b, digest_size=16).hexdigest() + b.hex()

    def scan(self, h, a):
        """Ví từ mức `low` trở lên trong nhóm khóa bắt đầu bằng byte a."""
        pre, out = f"{self.ACC}{a:02x}", {}
        s = pre
        while True:
            K = self.rpc("state_getKeysPaged", [pre, 1000, s, h])
            if K:
                for k, v in self.rpc("state_queryStorageAt", [K, h])[0]["changes"]:
                    if v and (x := self.val(v)) >= self.low:
                        out[self.name(k[-64:])] = x
            if len(K) < 1000:
                return out
            s = K[-1]

    def more(self, o):
        """Quét tiếp một phần danh sách tài khoản, chạy ở mọi lượt."""
        h, W = self.rpc("chain_getFinalizedHead", []), o.setdefault("big", [])
        for _ in range(self.part):
            p = o["sc"] = (o.get("sc", -1) + 1) % 256
            W += sorted(set(self.scan(h, p)) - set(W))

    def wallets(self, o):
        h, K, W = self.rpc("chain_getFinalizedHead", []), o.setdefault("k", {}), o.get("big", [])
        for a in W:                                        # tài khoản của mạng: kho bạc, bể stake, cầu nối sang mạng con
            if self.pub(a)[:4] in (b"modl", b"para", b"sibl"):
                K[a] = "hd"
        V = {}
        for i in range(0, len(W), 500):
            B = {self.key(a): a for a in W[i:i + 500]}
            V.update({B[k]: self.val(v) for k, v in self.rpc("state_queryStorageAt", [list(B), h])[0]["changes"]})
        return dict(sorted(V.items(), key=lambda z: -z[1])[:1300])

    def last(self, days):
        num = lambda h: int(self.rpc("chain_getHeader", [h])["number"], 16)
        def when(n):
            return int.from_bytes(bytes.fromhex(self.rpc("state_getStorage", [self.NOW, self.rpc("chain_getBlockHash", [n])])[2:]), "little") / 1000
        n = num(self.rpc("chain_getFinalizedHead", []))
        t, out = when(n), {}
        for d in sorted(days, reverse=True):
            e = (d + 1) * DAY
            n = RK.end_block(e, when, n - max(1, round((t - e) / self.step)), self.step)
            out[d], t = n, e
        return out

    def read(self, o, A, days, stop, n=3):
        E = {d: self.rpc("chain_getBlockHash", [b]) for d, b in self.last(days).items()}

        def f(j):
            d, B = j
            if stop.is_set():
                raise InterruptedError
            return d, {B[k]: self.val(v) for k, v in self.rpc("state_queryStorageAt", [list(B), E[d]])[0]["changes"]}
        out = {a: {} for a in A}
        with ThreadPoolExecutor(n) as x:
            for d, R in x.map(f, [(d, {self.key(a): a for a in A[i:i + 500]}) for d in days for i in range(0, len(A), 500)]):
                for a, v in R.items():
                    out[a][d] = v
        if any(len(r) != len(days) for r in out.values()):
            raise ValueError("thiếu số dư")
        return out


def fil(o, stop):
    """Filecoin: danh sách ví lớn của Filfox."""
    L, K, T = {}, o.setdefault("k", {}), {}
    for i in range(14):
        for z in ask(f"https://filfox.info/api/v1/rich-list?pageSize=100&page={i}")["richList"]:
            L[z["address"]] = int(z["balance"]) / 1e18
            T[z["address"]] = (z.get("tag") or {}).get("name") or ""
            if z["actor"] in ("evm", "paymentchannel", "storageminer", "miner") or re.fullmatch(r"f0\d{1,3}", z["address"]):
                K[z["address"]] = "hd"
        nghi(stop, .3)
    note(o, T)
    return L, time.time()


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


I = lambda s, u, ad, **k: {"s": s, "u": u, "ad": ad, **k}                              # st: tiền gửi đi stake rời khỏi ví, nên hiện như nắm bớt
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
    [("internet-computer", icp, I("ICP Ledger API", "https://internetcomputer.org", "https://dashboard.internetcomputer.org/account/"))],
    [("blockstack", stx, I("Hiro", "https://www.hiro.so", "https://explorer.hiro.so/address/"))],
    [("elrond-erd-2", egld, I("MultiversX", "https://multiversx.com", "https://explorer.multiversx.com/accounts/", st=1))],
    [("qtum", qtum, I("Qtum.info", "https://qtum.info", "https://qtum.info/address/"))],
    [("zelcash", flux, I("Flux Explorer", "https://explorer.runonflux.io", "https://explorer.runonflux.io/address/"))],
    [("qubic-network", qubic, I("Qubic", "https://qubic.org", "https://explorer.qubic.org/network/address/"))],
    [("filecoin", fil, I("Filfox", "https://filfox.info", "https://filfox.info/address/", st=1))],
    [("flare-networks", flr, I("Flare Explorer", "https://flare-explorer.flare.network", "https://flare-explorer.flare.network/address/", st=1))],
    [("rif-token", rif, I("Blockscout", "https://rootstock.blockscout.com", "https://rootstock.blockscout.com/address/"))],
]
PAST = [("ripple", Xrp, 180, I("XRPSCAN", "https://xrpscan.com", "https://xrpscan.com/account/")),
        ("tezos", Xtz, 180, I("TzKT", "https://tzkt.io", "https://tzkt.io/")),
        ("hedera-hashgraph", Hbar, 45, I("Hedera Mirror Node", "https://hedera.com", "https://hashscan.io/mainnet/account/")),
        ("avalanche-2", lambda: Evm("https://api.avax.network/ext/bc/C/rpc", avax, 1.11), 180, I("Routescan", "https://routescan.io", "https://snowtrace.io/address/", st=1)),
        ("ethereum", eth, 180, I("Routescan", "https://routescan.io", "https://etherscan.io/address/", st=1)),
        ("polkadot", lambda: Dot("polkadot-asset-hub-rpc.polkadot.io", 10, 0, 40000, 2.03, 1), 180, I("Polkadot", "https://polkadot.com", "https://assethub-polkadot.subscan.io/account/")),
        ("kusama", lambda: Dot("kusama-asset-hub-rpc.polkadot.io", 12, 2, 300, 2.1, 4), 180, I("Kusama", "https://kusama.network", "https://assethub-kusama.subscan.io/account/"))]
# coin có từ 60% nguồn cung nằm trên Solana
SOL = {"pump-fun": "pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn",
       "jupiter-exchange-solana": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
       "raydium": "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",
       "pyth-network": "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3",
       "official-trump": "6p6xgHyF7AeE6TZkSmFsko444wqoP15icUSqi2jfGiPN",
       "grass": "Grass7B4RdKfBCjTKgSqnXkqjwiGvQyFbuSCUJr3XXjs",
       "pudgy-penguins": "2zMMhcVQEXDtdE6vsFS7S7D5oUodfJHE8vd1gnBouauv",
       "bonk": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
       "collector-crypt": "CARDSccUMFKoPRZxt5vt3ksUbxEFEcnZ3H2pd3dKxYjp",
       "zebec-network": "ZBCNpuD7YMXzTHB2fhGkGi78MNsHGLRXUhRewNRm9RU",
       "kamino": "KMNo3nJsBXfcpJTVhZcXLW7RmTwTt4GVFE7suUBo9sS",
       "dogwifcoin": "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
       "useless-3": "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk",
       "meteora": "METvsvVRapdj9cFLzq4Tr43xK4tAjQfwX76z3n6mWQL",
       "debridge": "DBRiDgJAMsM95moTzJs7M9LnkGErpbv9v6CUR1DXnUu5",
       "jito-governance-token": "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL",
       "comedian": "9PR7nCP9DpcUotnDPVLUBUZKu5WAYkwrCUx9wDnSpump",
       "doublezero": "J6pQQ3FAcJQeWPPGppWRb4nM8jU3wLyYbRrLh7feMfvd",
       "seeker": "SKRbvo6Gf7GondiT3BbTfuRDPqLWei4j2Qy2NPGZhW3",
       "fartcoin": "9BB6NFEcjBCtnNLFko2FqVQBq8HHM13kCyYcdQbgpump",
       "orca": "orcaEKTdK7LKz57vaAYr9QeNsVEPfiu6QeMU1kektZE",
       "stonk-3": "6GmAFSYs4gk3FDao5FzzySQpPZaWsa4rUJHacpMpUNgx",
       "wormhole": "85VBFQZC9TZkfaptBWjvUw7YbZjy52A6mjtPGjstQAmQ",
       "arcium": "ARXwZkNAtzPfdcoqQiduJn8EPv9fKiDfGn2KyggyDrFs",
       "melania-meme": "FUAfBo2jgks6gB4Z4LfZkqSZgzNucisEHqnNebaRxM1P",
       "helium": "hntyVP6YFm1Hg25TN9WGLqM12b8TQmcknKrdu1oxWux",
       "fight-2": "8f62NyJGo7He5uWeveTA2JJQf4xzf8aqxkmzxRQ3mxfU",
       "jelly-my-jelly": "FeR8VBqNRSUD5NtXAj2n3j1dAHkZHfyDktKuLXD4pump",
       "ai-rig-complex": "61V8vBaqAGMpgDQi4JcAwo1dmBGHsyhzodcPqnEVpump",
       "book-of-meme": "ukHH6c7mMyiWCf1b9pnWe25TSpkDDt3H5pQZgZ74J82",
       "io": "BZLbGTNCSFfoth2GYDtwr7e4imWzpR5jqcUuGEwr646K",
       "cat-in-a-dogs-world": "MEW1gQWJ3nEXg2qgERiKu7FAFj79PHvQVREQUzScPP5",
       "moo-deng": "ED5nyyWEzpPPiWimP8vYm7sD7TD3LAt3Q3gRTWHzPJBY",
       "magic-eden": "MEFNBXixkEbait3xn9bkm8WsJzXtVsaJEn4c8Sam21u",
       "solstice": "SLXdx4BUt2v9uJQNzWqSfzTJ9UKLUDsvxHFMEEdrfgq",
       "bonfida": "EchesyfXePKdLtoiZSL8pBe8Myagyy8ZRqsACNCFGnvp",
       "goatseus-maximus": "CzLSujWBLFsSjncfkh59rUFqvafWcY5tzedWJSuypump"}
INFO = {i: I("Solana", "https://solana.com", "https://solscan.io/account/") for i in SOL} | {i: x for g in LISTS for i, _, x in g} | {i: x for i, _, _, x in PAST}
INFO["solana"] = I("Solana", "https://solana.com", "https://solscan.io/account/", sk=1)    # chỉ có SOL đang stake, do stake.py chụp


def curve(a):
    """Địa chỉ Solana có khóa riêng thì nằm trên đường cong Ed25519; ví của chương trình (bể thanh khoản, khóa token, kho staking) thì không."""
    P = 2 ** 255 - 19
    y = int.from_bytes(un58(a), "little") & (1 << 255) - 1
    u, v = (y * y - 1) % P, (-121665 * pow(121666, P - 2, P) * y * y + 1) % P
    return u == 0 or pow(u * v % P, (P - 1) // 2, P) == 1


B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def un58(s, size=32):
    n = 0
    for c in s:
        n = n * 58 + B58.index(c)
    return n.to_bytes(size, "big")


def to58(b):
    n, s = int.from_bytes(b, "big"), ""
    while n:
        n, r = divmod(n, 58)
        s = B58[r] + s
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + s


class Sol:
    """Solana. Danh sách ví lấy qua Helius (khóa miễn phí HELIUS_KEY), mỗi tuần làm mới một lần, dở thì lượt sau đọc tiếp.
    Số dư cuối ngày cũng đọc ở đó, 100 tài khoản một lượt; hỏng thì dùng node chính của Solana. Cộng theo chủ ví, vì một người có thể có nhiều tài khoản token."""
    NODE, KEEP, WEEK = "https://api.mainnet-beta.solana.com", 1300, 7

    t = 0

    def __init__(self, job, key=None):
        self.j, self.key = job, key or os.environ.get("HELIUS_KEY", "")
        self.hel = self.key and "https://mainnet.helius-rpc.com/?api-key=" + self.key

    def rpc(self, u, m, p):
        for k in range(5):
            r = ask(u, {"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, nap=1)
            if "result" in r:
                return r["result"]
            time.sleep(1 + 2 * k)
        raise ValueError(f"{m}: {str(r.get('error'))[:60]}")

    def many(self, A, off, n):
        """Đọc n byte từ vị trí off của từng tài khoản; tài khoản đã đóng là None."""
        out = {}
        for i in range(0, len(A), 100):
            if self.j.stop.is_set():
                raise InterruptedError
            B = A[i:i + 100]
            p = [B, {"encoding": "base64", "dataSlice": {"offset": off, "length": n}}]
            time.sleep(max(0, self.t + (.12 if self.hel else .3) - time.time()))     # gói miễn phí cho 10 lượt mỗi giây
            self.t = time.time()
            try:
                r = self.rpc(self.hel or self.NODE, "getMultipleAccounts", p)
            except (OSError, ValueError):
                if not self.hel:
                    raise
                r = self.rpc(self.NODE, "getMultipleAccounts", p)
            for a, z in zip(B, r["value"], strict=True):
                out[a] = (base64.b64decode(z["data"][0]), z["owner"]) if z else None
        return out

    def day(self, i, d):
        """Số dư cuối ngày d."""
        def go(o):
            V = self.many([a for a, _ in o["m"]], 64, 8)
            o["sup"] = int.from_bytes(self.many([SOL[i]], 36, 8)[SOL[i]][0], "little") / 10 ** o["dec"]
            if not any(V.values()):
                raise ValueError("node không trả số dư")
            L = {}
            for a, w in o["m"]:
                L[w] = L.get(w, 0) + (int.from_bytes(V[a][0], "little") / 10 ** o["dec"] if V[a] else 0)
            if d - 1 in o.get("D", []):                    # ví mới vào danh sách tuần này: từ mai mới tính
                for w in L:
                    if w not in o["w"]:
                        o["w"][w] = [d - 1, float(f"{L[w]:.10g}")]
            for w in [w for w in o.get("w", {}) if w not in L]:
                del o["w"][w]                              # ví rời danh sách: thôi theo dõi, không coi là bán
            put(o, d, L, 10 ** 6)
        self.j.guard(i, go)

    def scan(self, i):
        """Đọc mọi tài khoản token của coin, giữ những ví lớn nhất. Ghi lại chỗ đang đọc dở vào o["sc"]."""
        o = self.j.st.setdefault(i, {})
        c, mint = o.get("sc"), SOL[i]
        if not c:
            raw, prog = self.many([mint], 44, 1)[mint]
            c = {"p": prog, "dec": raw[0], "pk": None, "n": 0, "top": []}
        f = [{"memcmp": {"offset": 0, "bytes": mint}}] + ([{"dataSize": 165}] if c["p"].startswith("Tokenkeg") else [])
        while True:
            if self.j.stop.is_set():
                return
            q = {"encoding": "base64", "dataSlice": {"offset": 32, "length": 40}, "filters": f, "limit": 10000}
            r = self.rpc(self.hel, "getProgramAccountsV2", [c["p"], {**q, **({"paginationKey": c["pk"]} if c["pk"] else {})}])
            r = r.get("value", r)
            X, T = r["accounts"], c["top"]
            for z in X:
                b = base64.b64decode(z["account"]["data"][0])
                v = int.from_bytes(b[32:40], "little")
                if len(T) < self.KEEP * 2:
                    heapq.heappush(T, [v, z["pubkey"], to58(b[:32])])
                elif v > T[0][0]:
                    heapq.heapreplace(T, [v, z["pubkey"], to58(b[:32])])
            c["n"] += len(X)
            c["pk"] = r.get("paginationKey")
            if not X or not c["pk"]:
                break
            o["sc"] = c = {**c, "top": list(T)}
        T = [z for z in c["top"] if z[0] > 0]
        if len(T) < 500:
            raise ValueError(f"danh sách chỉ có {len(T)} ví")
        W = {}
        for v, a, w in T:
            W[w] = W.get(w, 0) + v
        A = set(sorted(W, key=lambda w: -W[w])[:self.KEEP])
        k = json.loads(Path(__file__).with_name("vi_san.json").read_text("utf-8"))
        n = {**o, "m": sorted([a, w] for _, a, w in T if w in A), "dec": c["dec"], "ls": int(time.time() // DAY), "hn": c["n"],
             "k": {w: x for w in A if (x := "san" if w in k else "" if curve(w) else "hd")}}
        n.pop("sc", None)
        self.j.st[i] = n
        self.j.new.append(i)

    def run(self):
        t = time.time()
        d, st = int(t // DAY) - 1, self.j.st
        if t % DAY <= SLACK:
            for i in SOL:
                if st.get(i, {}).get("m") and d not in st[i].get("D", []) and not self.j.stop.is_set():
                    self.day(i, d)
            if any(st.get(i, {}).get("m") and d not in st[i].get("D", []) for i in SOL):
                return                                     # chưa ghi xong ngày thì chưa đổi danh sách
        if not self.key:
            return
        for i in sorted(SOL, key=lambda i: ("sc" not in st.get(i, {}), st.get(i, {}).get("ls", 0))):
            if self.j.stop.is_set():
                return
            if st.get(i, {}).get("ls", 0) > d + 1 - self.WEEK:
                continue
            try:
                self.scan(i)
            except InterruptedError:
                return
            except Exception as e:
                self.j.err.append(f"{i}: {type(e).__name__} {str(e)[:60]}")
                if "sc" in st.get(i, {}) and "paginationKey" in str(e):
                    del st[i]["sc"]
                if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 429):
                    return


def many(st):
    """Ví không có tên mà đứng trong nhóm đầu của nhiều coin Solana cùng lúc thì dễ là ví sàn, ví giữ hộ hoặc bên tạo lập: để riêng."""
    H = {}
    for i in SOL:
        for w in {w for _, w in st.get(i, {}).get("m", [])}:
            H.setdefault(w, []).append(i)
    for i in SOL:
        if "m" in st.get(i, {}):
            st[i]["k"] = {w: k for w, k in st[i]["k"].items() if k != "nh"}
    for w, L in H.items():
        if len(L) >= MANY:
            for i in L:
                st[i]["k"].setdefault(w, "nh")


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
            if o.get("lai"):
                b = bolai(a, b)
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
                elif o.get("v", 0) > self.st[i].get("v", 0):   # bản dựng lại đủ ví hơn: thay một lần các ngày cũ, ngày mới hơn giữ nguyên
                    R, a = o["R"], min(map(int, o["R"]))
                    for w, h in o.get("ex", {}).items():   # ví còn lớn mà danh sách của nguồn không có: theo dõi tiếp
                        self.st[i].setdefault("w", {}).setdefault(w, h)
                    self.st[i].update(v=o["v"], R={**{d: r for d, r in self.st[i].get("R", {}).items() if int(d) >= a}, **R})
                else:                                      # ngày web tự đọc được giữ nguyên, bộ dựng sẵn chỉ bù ngày thiếu
                    self.st[i]["R"] = {**o.get("R", {}), **self.st[i].get("R", {})}
        p = cache.parent / "cache_stake" / "sol.json"
        if seed and p.exists():
            self.stake(json.loads(p.read_text("utf-8")))
        self.th = [threading.Thread(target=self.lists, args=(g,), daemon=True) for g in LISTS] + [threading.Thread(target=self.olds, args=p[:3], daemon=True) for p in PAST]
        self.th.append(threading.Thread(target=Sol(self).run, daemon=True))
        S = json.loads(Path(__file__).with_name("vi_san.json").read_text("utf-8"))
        for i in ("algorand", "aptos"):                    # hai nguồn này không ghi tên ví sàn: dùng danh sách các sàn tự công bố
            if i in self.st:
                self.st[i]["k"] = {**self.st[i].get("k", {}), **{a: "san" for a in self.st[i].get("w", {}) if a in S}}

    def stake(self, x):
        """Lần chụp SOL đang stake do stake.py để lại."""
        if x["d"] in self.st.get("solana", {}).get("D", []):
            return

        def go(o):
            put(o, x["d"], x["w"])
            o["lai"], o["k"] = 1, {**o.get("k", {}), **x["k"]}
        self.guard("solana", go)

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
        if o.get("tam") and i not in self.new:             # đọc dở: giữ phần đã có cho lượt sau
            self.st.setdefault(i, {})["tam"] = o["tam"]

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
        # "tu": coin không có danh sách ví của ngày cũ. Đọc lùi bằng danh sách hôm nay thì sót ví đã bán hết, số nghiêng về nắm thêm
        days = [d for d in days if d >= max(hi - 7, self.st[i].get("tu", 0))]      # lịch sử xa nằm trong bộ dựng sẵn, ở đây chỉ bù tuần gần nhất
        if days:
            self.guard(i, lambda o: past(o, S(), days, self.stop))
        s = S()
        if hasattr(s, "more") and not self.stop.is_set():
            self.guard(i, s.more)

    def finish(self, tokens, out_dir, say, wait=25):
        t0 = time.time()
        for t in self.th:
            t.join(max(0, wait - (time.time() - t0)))
        self.stop.set()
        for t in self.th:
            t.join(12)
        d_ = int(time.time() // DAY) - 1
        T, today, n, w = {t["id"]: t for t in tokens if t.get("mc") and t.get("p")}, int(time.time() // DAY), 0, 0
        g = out_dir / "gom.json"
        G = json.loads(g.read_text("utf-8")) if g.exists() else None
        many(self.st)
        for i, o in list(self.st.items()):
            if i not in T or i not in INFO or not o.get("D"):
                continue
            try:
                sup = max(T[i]["mc"] / T[i]["p"], o.get("sup", 0))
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
        m = [i for i in SOL if self.st.get(i, {}).get("m")]
        say(f"  ví Solana: có danh sách {len(m)}/{len(SOL)} coin, {sum(d_ in self.st[i].get('D', []) for i in m)} coin đã ghi ngày gần nhất, {sum(self.st[i].get('hn', 0) for i in m) / 1e6:.1f} triệu tài khoản đã đọc, {len({w for i in m for w, k in self.st[i]['k'].items() if k == 'nh'})} ví đứng đầu ở nhiều coin")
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
