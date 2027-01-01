"""Ví NEAR gốc: 1.000 tài khoản stake nhiều nhất nắm thêm hay bớt bao nhiêu mỗi ngày.

Danh sách lấy từ mọi bể stake (FastNEAR), mỗi tuần một lần. Lịch sử lấy từ NearBlocks (miễn phí, chậm), nên đọc dần
trong một luồng riêng, chạy cùng lúc với phần còn lại của collect.py và dừng khi phần kia xong.
Đổi mỗi ngày = chênh số dư + tiền gửi vào bể stake − tiền rút khỏi bể. Lãi stake nằm lại trong bể nên không bị tính là mua.
"""
import base64
import gzip
import json
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

DAY, E0 = 86400, date(1970, 1, 1)
RPC, API = "https://free.rpc.fastnear.com", "https://api.nearblocks.io/v3/accounts/"
START = (date(2026, 10, 2) - E0).days     # ngày đầu của bộ dựng sẵn
HIST, TOP, CORE, REDO, FRESH = 180, 1000, 200, 2, 7   # số ngày giữ, số ví, số ví đầu luôn đọc trước, số ngày cuối đọc lại, số ngày làm mới danh sách
BIG = .0005                               # một ví đổi từ 0,05% nguồn cung trong một ngày: tách riêng, vì dễ là chuyển ví
LOW = 200                                 # bỏ khoản nhỏ hơn mức này trong một bể khi cất danh sách
FULL = .95                                # ngày nào chưa đủ 95% số ví thì để trống
LIQUID = {"meta-pool.near", "linear-protocol.near", "lst.rhealab.near"}   # hợp đồng stake hộ nhiều người, không phải một chủ
GR = ((1, 100), (101, 200), (201, 500), (501, 1000))


def num(s):
    return (date.fromisoformat(s[:10]) - E0).days


def call(url, body=None):
    r = urllib.request.Request(url, body and json.dumps(body).encode(), {"content-type": "application/json", "user-agent": "Mozilla/5.0"})
    with urllib.request.urlopen(r, timeout=25) as x:
        return json.load(x)


def flows(bal, tx, lo, hi):
    """bal: {ngày: số dư cuối ngày}, chỉ có ngày đổi; tx: [(giây, loại, số NEAR)]. -> {ngày: đổi} cho lo..hi"""
    out, prev = Counter(), next((bal[d] for d in sorted(bal, reverse=True) if d < lo), None)
    for d in sorted(d for d in bal if lo <= d <= hi):
        if prev is not None:
            out[d] += bal[d] - prev
        prev = bal[d]
    for t, k, v in tx:
        if lo <= t // DAY <= hi:
            out[t // DAY] += v if "DEPOSIT" in k.upper() else -v if "WITHDRAW" in k.upper() else 0
    return {d: float(f"{v:.6g}") for d, v in out.items() if abs(v) >= 1}


class Reader:
    def __init__(self, stop, call=call, wait=15, gap=1.5):
        self.stop, self.call, self.wait, self.gap = stop, call, wait, gap

    def get(self, path):
        for _ in range(8):
            if self.stop.is_set():
                raise InterruptedError
            try:
                r = self.call(API + path)
                self.stop.wait(self.gap)
                return r
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500:
                    raise
                self.stop.wait(self.wait)
            except (OSError, ValueError):
                self.stop.wait(self.wait / 3)
        raise TimeoutError("nguồn bận lâu")

    def wallet(self, a, lo, hi):
        """Đổi mỗi ngày của một ví, từ ngày lo tới hi."""
        for n in (25, 100):
            L = self.get(f"{a}/stats/balance?limit={n}")["data"]
            bal = {num(x["date"]): (int(x["amount"]) + int(x["amount_staked"])) / 1e24 for x in L}
            if len(L) < n or min(bal) < lo:
                break
        tx, nx = [], ""
        for _ in range(60):
            r = self.get(f"{a}/staking-txns?limit=25{nx}")
            tx += [(int(x["block_timestamp"]) // 10 ** 9, x["type"], int(x["amount"]) / 1e24) for x in r["data"]]
            k = (r.get("meta") or {}).get("next_page")
            if not k or not r["data"] or tx[-1][0] < lo * DAY:
                break
            nx = "&next=" + k
        else:
            raise ValueError("quá nhiều lệnh stake")
        return flows(bal, tx, lo, hi)


def stakers(stop, call=call, part=None, gap=.1, wait=5):
    """Mọi tài khoản đang stake, cộng qua mọi bể. Thiếu một lượt là bỏ, để không xếp hạng nhầm.
    Hỏi lần lượt từng câu: hỏi bốn câu cùng lúc thì nguồn từ chối hết. Cả danh sách cần khoảng 1.100 câu, dài hơn một lượt chạy,
    nên bể nào xong thì cất vào part để lượt sau làm tiếp. part chỉ giữ khoản từ LOW NEAR trở lên trong một bể."""
    def rpc(m, p):
        for k in range(5):
            if stop.is_set():
                raise InterruptedError
            stop.wait(gap)
            try:
                r = call(RPC, {"jsonrpc": "2.0", "id": 1, "method": m, "params": p})
                if "result" in r:
                    return r["result"]
            except (OSError, ValueError):
                pass
            stop.wait(wait * (1 + k))
        raise TimeoutError("FastNEAR không trả lời")

    def view(a, m, x):
        r = rpc("query", {"request_type": "call_function", "finality": "final", "account_id": a, "method_name": m,
                          "args_base64": base64.b64encode(json.dumps(x).encode()).decode()})
        if "result" in r:
            return json.loads(bytes(r["result"]))
        if "MethodNotFound" in str(r.get("error")):      # bể không theo chuẩn chung, không có lệnh này: bỏ qua cả bể
            return None
        raise ValueError("bể trả lời lỗi")
    today, part = int(time.time() // DAY), {} if part is None else part
    if today - part.get("t", 0) > 1:
        part.clear()
        part.update(t=today, d={})
    V = [v["account_id"] for v in rpc("validators", [None])["current_validators"]]
    if len(V) < 50:
        raise ValueError("danh sách bể ngắn bất thường")
    for p in V:
        if p in part["d"]:
            continue
        o = Counter()
        for i in range(0, view(p, "get_number_of_accounts", {}) or 0, 500):
            L = view(p, "get_accounts", {"from_index": i, "limit": 500})
            if L is None:
                break
            for z in L:
                o[z["account_id"]] += (int(z["staked_balance"]) + int(z["unstaked_balance"])) / 1e24
        part["d"][p] = {a: round(v, 2) for a, v in o.items() if v >= LOW}
    A = Counter()
    for p in V:
        A.update(part["d"][p])
    for a in LIQUID:
        A.pop(a, None)
    if len(A) < TOP * 2:
        raise ValueError("danh sách ngắn bất thường")
    return [[a, round(v)] for a, v in A.most_common(TOP)]


def chart(st, sup, today):
    """Gói số cho trang, cùng dạng với rank.chart. x là khoản chuyển rất lớn, không cộng vào n.
    Ngày cuối tính theo nhóm đầu. Nhóm sau đọc chậm hơn: chưa đủ ví thì chưa hiện, ngày nào chưa đọc tới thì để trống."""
    L, F = st["l"]["w"], st["f"]
    d0 = max(START, today - HIST)

    def last(lo, hi):
        g = [a for a, _ in L[lo - 1:hi]]
        if len(g) < (hi - lo + 1) * .9 or sum(a in F for a in g) < FULL * len(g):
            return None
        return next((d for d in range(today - 1, d0, -1) if sum(a in F and F[a]["t"] >= d for a in g) >= FULL * len(g)), None)
    end = last(1, CORE)
    E = {k: end if k[1] <= CORE else last(*k) for k in GR}
    if not sup or not end:
        return {}
    show = [k for k in GR if E[k]]
    A = [(a, b) for lo, hi in show for a, b in L[lo - 1:hi] if a in F]
    n, seen, G, B, top = end - d0 + 1, [], [], [], [None] * (end - d0 + 1)
    for lo, hi in show:
        s, x = [0.] * n, [0.] * n
        for a, _ in L[lo - 1:hi]:
            for d, v in F.get(a, {"d": {}})["d"].items():
                i = int(d) - d0
                if not 0 <= i < n or int(d) > E[lo, hi]:
                    continue
                if abs(v) >= BIG * sup:
                    x[i] += v
                    B.append([d0 + i, round(v), a])
                else:
                    s[i] += v
                    if lo == 1 and abs(v) > abs(top[i][1] if top[i] else 0):
                        top[i] = [a, float(f"{v:.5g}")]
        G.append({"k": [lo, hi], **{q: [float(f"{v:.6g}") if d0 + i <= E[lo, hi] else None for i, v in enumerate(z)] for q, z in (("n", s), ("x", x))}})
    for t in top:
        if t:
            if t[0] not in seen:
                seen.append(t[0])
            t[0] = seen.index(t[0])
    return {"d0": d0, "g": G, "t": top, "a": seen, "bl": sorted(B, key=lambda b: -abs(b[1]))[:60],
            "stk": [len(A), round(sum(b for _, b in A) / sup * 100, 1)]}


class Job:
    def __init__(self, cache, seed=True):
        self.f, self.stop, self.note, self.done = cache / "near.json", threading.Event(), "", 0
        st = json.loads(self.f.read_text("utf-8")) if self.f.exists() else {}
        gz = Path(__file__).with_name("near_seed.json.gz")
        if not st.get("l") and seed and gz.exists():
            st = json.loads(gzip.decompress(gz.read_bytes()))
        self.st = st or {"l": {"t": 0, "w": []}, "f": {}}
        self.th = threading.Thread(target=self.run, daemon=True)

    def start(self):
        self.th.start()
        return self

    def run(self):
        st, now = self.st, time.time()
        today = int(now // DAY)
        hi = today - 1 if now % DAY > 6 * 3600 else today - 2      # nguồn chốt số ngày hôm trước chậm vài giờ
        R = Reader(self.stop)
        of = lambda a: st["f"].get(a, {"t": 0})["t"]

        def read(W):
            for a in sorted(W, key=of):
                o = st["f"].get(a)
                if o and o["t"] >= hi:
                    continue
                lo = max(START, today - HIST, o["t"] - REDO if o else 0)
                try:
                    got = R.wallet(a, lo, hi)
                except InterruptedError:
                    raise
                except (OSError, ValueError, KeyError) as e:        # một ví hỏng thì sang ví sau, lần tới đọc lại
                    self.note = f"{a[:10]}: {type(e).__name__} {str(e)[:40]}"
                    if isinstance(e, TimeoutError):
                        return
                    continue
                st["f"][a] = {"t": hi, "d": {**{d: v for d, v in (o or {"d": {}})["d"].items() if today - HIST <= int(d) < lo}, **{str(d): v for d, v in got.items()}}}
                self.done += 1
        try:
            read([a for a, _ in st["l"]["w"][:CORE]])             # nhóm đầu trước, rồi mới tới danh sách mới và nhóm sau
            if today - st["l"]["t"] >= FRESH or len(st["l"]["w"]) < TOP:
                try:
                    st["l"] = {"t": today, "w": stakers(self.stop, part=st.setdefault("p", {}))}
                    del st["p"]
                except InterruptedError:
                    raise
                except (OSError, ValueError, KeyError) as e:
                    self.note = f"danh sách: {type(e).__name__} {str(e)[:50]}"
            W = [a for a, _ in st["l"]["w"]]
            read(W[:CORE])
            read(W[CORE:])
        except InterruptedError:
            pass

    def finish(self, sup, out_dir, say):
        """Dừng luồng đọc, lưu lại, ghi gom/near.json và báo cho gom.json biết coin này có số ví."""
        self.stop.set()
        self.th.join(60)
        st, today = self.st, int(time.time() // DAY)
        if self.th.is_alive():
            say("  ví NEAR: luồng đọc chưa dừng, bỏ lượt này")
            return
        keep = {a for a, _ in st["l"]["w"]}
        st["f"] = {a: x for a, x in st["f"].items() if a in keep}
        self.f.write_text(json.dumps(st, separators=(",", ":")), "utf-8")
        r = chart(st, sup, today)
        if r:
            p, g = out_dir / "gom" / "near.json", out_dir / "gom.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            x = json.loads(p.read_text("utf-8")) if p.exists() else {}
            p.write_text(json.dumps({**x, "r": r}, separators=(",", ":"), allow_nan=False), "utf-8")
            if g.exists():
                G = json.loads(g.read_text("utf-8"))
                G["h"]["near"] = [0, len(x.get("x", [])), 0, len(r["g"][0]["n"])]
                g.write_text(json.dumps(G, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8")
        say(f"  ví NEAR: đọc thêm {self.done} ví, có {len(st['f'])}/{len(st['l']['w'])} ví, {"danh sách mới: " + str(len(st["p"].get("d", {}))) + " bể, " if st.get("p") else ""}{len(r['g'][0]['n']) if r else 0} ngày đủ số" + (f"; {self.note}" if self.note else ""))
