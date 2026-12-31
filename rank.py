"""Nhóm hạng ví: mỗi ngày ví hạng 1–100, 101–200, … của một coin nắm thêm hay bớt bao nhiêu.

Cách tính, để kiểm lại được:
1. Số dư của từng ví đọc thẳng từ hợp đồng token (balanceOf) ở khối cuối cùng của từng ngày UTC, trên node lưu đủ lịch sử.
   Không dựng lại từ lệnh chuyển, không nội suy. Ngày nào đọc thiếu một ví thì bỏ cả ngày đó của coin.
2. Hạng của ví trong một ngày xếp theo số dư lớn hơn giữa đầu ngày và cuối ngày. Nhờ vậy ví vừa bán sạch và ví vừa mua vào
   đều được tính vào đúng nhóm; xếp theo số dư hôm nay thì sẽ nghiêng hẳn về bên gom.
3. Ví sàn và hợp đồng vẫn chiếm chỗ trong bảng hạng nhưng không cộng vào kết quả: khách nạp coin lên sàn không phải là gom.
4. Danh sách ví là 100 (có khóa riêng: 1.000) ví đầu của hôm nay cộng các ví từng nằm trong đó mà web đã ghi lại. Ví lớn đã bán hết
   từ trước khi web bắt đầu ghi thì không có mặt, nên các ngày cũ vẫn hơi nghiêng về bên gom.
"""
import gzip, json, math, time, urllib.error, urllib.request
from pathlib import Path

DAY = 86400
NODE = {"ethereum": "https://eth.drpc.org"}   # node công khai có số dư ngày cũ. BNB Chain không còn node miễn phí nào có, nên chup.py tự ghi mỗi ngày
STEP = {"ethereum": 12, "binance-smart-chain": .45}   # số giây mỗi khối, chỉ để đoán chỗ bắt đầu dò
GR = [(1, 100), (101, 200), (201, 300), (301, 500), (501, 1000), (1, 10), (11, 50), (51, 100)]
STAGE = (7, 30, 90, 180)     # mọi coin có đủ 7 ngày gần nhất rồi mới đọc lùi tiếp
HIST = 180                  # số ngày giữ
SIZE = 2500                 # số ví hỏi mỗi lần
SPAN = 240                  # giây tối đa mỗi lượt chạy
V = 2                       # đổi số này khi cách lưu đổi
CLUS = 30                   # số ngày đọc lùi để tìm cụm ví
BACK = (1, 7, 30)           # so số dư hết hôm qua với hết ngày của mấy ngày trước đó
KEEP = 1400                 # số ví theo dõi tối đa mỗi coin
bal = lambda a: "70a08231" + "0" * 24 + a[2:].lower()


# ---------- phép tính thuần, có kiểm thử ----------

def split(a, b, mine):
    """a, b: {ví: số dư đầu ngày, cuối ngày}; mine: các ví được cộng (không phải sàn, hợp đồng).

    -> ([ròng của từng nhóm trong GR, hoặc None nếu danh sách không đủ dài], [ví đổi nhiều nhất trong nhóm 1–100, đổi bao nhiêu] hoặc None)"""
    L = sorted(a, key=lambda x: (-max(a[x], b[x]), x))
    out = [None if len(L) < lo + .9 * (hi - lo) else sum(b[x] - a[x] for x in L[lo - 1:hi] if x in mine) for lo, hi in GR]
    top = max((x for x in L[:100] if x in mine), key=lambda x: abs(b[x] - a[x]), default=None)
    return out, [top, b[top] - a[top]] if top and a[top] != b[top] else None


def clusters(a, b, mine, near=.01, least=5e-6, top=8):
    """Cụm ví: từ 3 ví trở lên, trong cùng một ngày, cùng tăng hoặc cùng giảm một lượng token lệch nhau không quá 1%.

    Càng nhiều ví đổi số dư thì càng dễ trùng nhau tình cờ, nên chỉ giữ cụm mà số lần trùng ngẫu nhiên kỳ vọng dưới 0,05
    (đếm Poisson, mật độ lấy từ các ví có lượng đổi gần đó). Không có nghĩa các ví cùng một chủ.
    -> [[số ví, tổng đổi, [vài địa chỉ]], …] xếp từ lớn tới nhỏ"""
    low, out = sum(a.values()) * least, []
    for s in (1, -1):
        L = sorted(((b[x] - a[x]) * s, x) for x in a if x in mine and (b[x] - a[x]) * s >= max(low, 1))
        i = 0
        while i < len(L):
            j = i
            while j < len(L) and L[j][0] <= L[i][0] * (1 + near):
                j += 1
            n = j - i
            if n >= 3:
                around = sum(L[i][0] / 2 <= v <= L[i][0] * 2 for v, _ in L) - n
                lam = around * math.log(1 + near) / math.log(4)
                tail = 1 - sum(math.exp(-lam) * lam ** k / math.factorial(k) for k in range(n - 1))
                if len(L) * tail < .05:
                    out.append([n, float(f"{s * sum(v for v, _ in L[i:j]):.5g}"), [x for _, x in L[i:j][:5]]])
                    i = j
                    continue
            i += 1
    return sorted(out, key=lambda x: -abs(x[1]))[:top]


def movers(a, b, mine, k, top=10):
    """Ví nào đổi số dư nhiều nhất giữa hai ngày, và từ hạng mấy sang hạng mấy (0: nằm ngoài top k). Hạng xếp trên mọi ví, kể cả ví sàn.

    -> {"r": [[ví, đổi, hạng cũ, hạng mới], …] gồm `top` ví thêm và `top` ví bớt, "n": [số ví thêm, bớt, lên hạng, xuống hạng, mới vào, rời top], "s": [tổng thêm, tổng bớt]}"""
    ok = [x for x in a if a[x] is not None and b.get(x) is not None]
    ra, rb = ({x: i + 1 if i < k and v[x] else 0 for i, x in enumerate(sorted(ok, key=lambda x: (-v[x], x)))} for v in (a, b))
    M = [(b[x] - a[x], x) for x in ok if x in mine]
    up, dn = sorted((m for m in M if m[0] > 0), reverse=True), sorted(m for m in M if m[0] < 0)
    P = [(ra[x], rb[x]) for _, x in M]
    return {"r": [[x, float(f"{v:.5g}"), ra[x], rb[x]] for v, x in up[:top] + dn[:top]],
            "n": [len(up), len(dn), sum(0 < q < p for p, q in P), sum(0 < p < q for p, q in P), sum(q > 0 == p for p, q in P), sum(p > 0 == q for p, q in P)],
            "s": [float(f"{sum(v for v, _ in L):.5g}") for L in (up, dn)]}


def need(have, today, n=HIST):
    """Những ngày đã trọn mà chưa có số, mới trước cũ sau."""
    return [d for d in range(today - 1, today - 1 - n, -1) if str(d) not in have]


def plan(T, today, key="d", stage=STAGE):
    """Từng mẻ [coin…], số ngày lùi: cả nhóm đủ 7 ngày rồi mới tới 30, 90, 180. Coin thiếu ngần ngần nhau thì đọc chung một mẻ."""
    for h in stage:
        miss = {i: len(need(T[i].get(key, {}), today, h)) for i in T}
        P = []
        for i in sorted((i for i in T if miss[i]), key=lambda i: miss[i]):   # sort giữ nguyên thứ tự vốn hóa khi thiếu bằng nhau
            if P and (sum(len(T[x]["w"]) for x in P) + len(T[i]["w"]) > SIZE or miss[i] - miss[P[0]] > 5):
                yield P, h
                P = []
            P.append(i)
        if P:
            yield P, h


def merge(st, sd, lo):
    """Coin nào bộ dựng sẵn có nhiều ngày hơn phần đã đọc thì lấy của bộ dựng sẵn, và giữ các ngày mới đã đọc thêm."""
    n = lambda x: sum(int(d) >= lo for d in x.get("d", {}))
    T, B = st.setdefault("t", {}), st.setdefault("b", {})
    for i, x in sd.get("t", {}).items():
        y = T.get(i, {})
        if n(x) > n(y) and x.get("k", 0) >= y.get("k", 0):
            T[i] = {**x, "d": {**x["d"], **(y["d"] if y.get("a") == x["a"] and y.get("k") == x.get("k") else {})}}
    for c, b in sd.get("b", {}).items():
        B[c] = {**b, **B.get(c, {})}


def end_block(ts, get, guess, step):
    """Khối cuối cùng có giờ < ts. get(số khối) -> giờ của khối, None nếu chưa có khối đó."""
    lo, hi, n = None, None, guess
    for _ in range(60):
        t = get(n)
        if t is not None and t < ts:
            lo = (n, t)
        else:
            hi = (n, t)
        if lo and hi and hi[0] - lo[0] == 1:
            return lo[0]
        if lo and hi:
            k = int((ts - lo[1]) / step) if _ < 12 else (hi[0] - lo[0]) // 2
            n = lo[0] + max(1, min(hi[0] - lo[0] - 1, k))
        elif lo:
            n = lo[0] + max(1, int((ts - lo[1]) / step))
        else:
            n = hi[0] - max(1, int((hi[1] - ts) / step) + 1 if hi[1] else 50)
    raise RuntimeError("không dò được khối cuối ngày")


# ---------- đọc dữ liệu ----------

class Node:
    def __init__(self, url):
        self.url, self.n, self.wait = url, 0, .12

    def ask(self, m, p, tries=7):
        for k in range(tries):
            time.sleep(self.wait)
            try:
                q = urllib.request.Request(self.url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(),
                                           {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(q, timeout=40) as r:
                    x = json.load(r)
                self.n += 1
                if "result" in x:
                    return x["result"]
                raise RuntimeError(str(x.get("error", {}).get("message", ""))[:80])
            except urllib.error.HTTPError as e:
                if e.code not in (408, 429, 500, 502, 503, 504) or k == tries - 1:
                    raise RuntimeError(f"HTTP {e.code}")
                time.sleep(1.5 * (k + 1))                  # quá nhịp hoặc node bận thì nghỉ rồi hỏi lại
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
                if k == tries - 1:
                    raise RuntimeError(type(e).__name__)
                time.sleep(1.5 * (k + 1))


def update(jobs, enc, dec, multi, cache, say, span=SPAN, node=NODE, seed=True):
    """jobs: {coin: {"c": chain, "a": hợp đồng, "w": [ví], "mine": hàm nhận danh sách ví, trả về các ví được cộng}}. Ghi cache/rank.json, trả về {coin: {ngày: [nhóm…, ví]}}."""
    f, gz = cache / "rank.json", Path(__file__).with_name("rank_seed.json.gz")
    st = json.loads(f.read_text("utf-8")) if f.exists() else {}
    if st.get("v") != V:                                   # bản cũ lẫn các coin chỉ có 20 ví: bỏ, lấy lại từ bộ dựng sẵn
        st = {"v": V}
    if seed and gz.exists():
        merge(st, json.loads(gzip.decompress(gz.read_bytes())), int(time.time() // DAY) - HIST)
    T, B = st.setdefault("t", {}), st.setdefault("b", {})
    today, t0, why, done = int(time.time() // DAY), time.time(), [], 0
    for i, j in jobs.items():
        x = T.setdefault(i, {"w": [], "d": {}})
        if x.get("a") != j["a"]:                           # đổi hợp đồng thì số cũ không còn dùng được
            x.update(a=j["a"], d={}, w=[], q={}, m={})
        x["w"] = list(dict.fromkeys([*j["w"], *x["w"]]))[:KEEP]
        k = next((n for n in (1000, 100) if len(j["w"]) >= .9 * n), 20)
        if k > x.get("k", 0):                              # danh sách vừa dài ra thì đọc lại cả các ngày cũ, từ mới tới cũ
            x["old"], x["d"], x["k"], x["q"] = x["d"], {}, k, {}
        x["d"] = {d: v for d, v in x["d"].items() if int(d) >= today - HIST}
        x["q"] = {d: v for d, v in x.get("q", {}).items() if int(d) >= today - 90}
    for c, url in node.items():
        N, S = Node(url), B.setdefault(c, {})
        L = [i for i in jobs if jobs[i]["c"] == c]
        if not L:
            continue
        try:
            def when(n):
                b = N.ask("eth_getBlockByNumber", [hex(n), False])
                return b and int(b["timestamp"], 16)
            head = int(N.ask("eth_blockNumber", [], 2), 16)
            ht = when(head - 5)

            def block(d):                                  # khối cuối của ngày d
                if str(d) not in S:
                    e = (d + 1) * DAY
                    near = min(((abs(int(k) - d), int(k)) for k in S), default=None)
                    g = S[str(near[1])] + round((d - near[1]) * DAY / STEP[c]) if near and near[0] < 20 else head - 5 - round((ht - e) / STEP[c])
                    S[str(d)] = end_block(e, when, min(g, head - 5), STEP[c])
                return S[str(d)]

            def read(P, d):                                # số dư cuối ngày d của mọi ví trong gói
                Q = [(jobs[i]["a"], bal(a)) for i in P for a in T[i]["w"]]
                R = []
                n = hex(block(d))

                def part(q):
                    try:
                        return dec(N.ask("eth_call", [{"to": multi, "data": enc(q)}, n]))
                    except RuntimeError as e:              # hợp đồng tốn tài nguyên: chia đôi rồi hỏi lại
                        if "gas" not in str(e):
                            raise
                        if len(q) < 2:                     # một ví cũng không đọc nổi: để trống, ngày đó của coin này bỏ
                            return [None]
                        return part(q[:len(q) // 2]) + part(q[len(q) // 2:])
                for k in range(0, len(Q), SIZE):
                    R += part(Q[k:k + SIZE])
                out, k = {}, 0
                for i in P:
                    A = T[i]["w"]
                    out[i] = dict(zip(A, R[k:k + len(A)]))
                    k += len(A)
                return out
            P, t1, late = [], time.time(), [i for i in L if T[i].get("m", {}).get("d") != today - 1 or T[i]["m"].get("k") != T[i].get("k")]
            for i in [*late, None]:                    # mỗi ngày một lần: ví nào đổi nhiều nhất, từ hạng mấy sang hạng mấy
                if P and (i is None or sum(len(T[x]["w"]) for x in P) + len(T[i]["w"]) > SIZE):
                    if time.time() - t1 > span * .5:
                        break
                    try:
                        z, w = read(P, today - 1), {n: read(P, today - 1 - n) for n in BACK}
                        for y in P:
                            m = jobs[y]["mine"](T[y]["w"])
                            T[y]["m"] = {"d": today - 1, "k": T[y].get("k"), "w": {str(n): movers(w[n][y], z[y], m, T[y].get("k") or 100) for n in BACK if any(w[n][y].values())}}
                    except Exception as e:
                        why.append(f"{c} đổi hạng: {type(e).__name__} {str(e)[:50]}")
                        if len(why) > 1:                   # node không giữ số dư cũ: dừng, đừng hỏi dồn
                            break
                    P = []
                if i:
                    P.append(i)
            TL = {i: T[i] for i in L}
            order = (("d", 7), ("q", 7), ("d", 30), ("q", 30), ("d", 90), ("d", 180))   # ngày gần trước, ngày xa sau
            for P, h, key in ((*p, k) for k, n in order for p in plan(TL, today, k, (n,))):
                if time.time() - t0 > span:
                    break
                try:
                    last, mine = None, {i: jobs[i]["mine"](T[i]["w"]) for i in P}
                    for d in sorted({d for i in P for d in need(T[i][key], today, h)}, reverse=True):
                        if time.time() - t0 > span:
                            break
                        b = last[1] if last and last[0] == d else read(P, d)
                        a = read(P, d - 1)
                        last = (d - 1, a)
                        for i in P:
                            if str(d) in T[i][key]:
                                continue
                            # Trước khi có hợp đồng thì không đọc được số dư: để trống, không coi là 0
                            if None in a[i].values() or None in b[i].values() or not any(a[i].values()):
                                T[i]["d"].setdefault(str(d), 0)
                                T[i]["q"][str(d)] = 0
                                continue
                            T[i]["q"][str(d)] = clusters(a[i], b[i], mine[i])
                            if str(d) in T[i]["d"]:
                                continue
                            g, top = split(a[i], b[i], mine[i])
                            T[i]["d"][str(d)] = [*(v if v is None else float(f"{v:.5g}") for v in g), top and [top[0], float(f"{top[1]:.5g}")]]
                            done += 1
                except Exception as e:                     # một gói hỏng không chặn các gói sau; quá hai lần thì thôi
                    why.append(f"{c}: {type(e).__name__} {str(e)[:50]}")
                    if len(why) > 2:
                        break
                st["b"][c] = S
                f.write_text(json.dumps(st, separators=(",", ":")), "utf-8")   # lưu dần, đứt giữa chừng không mất phần đã đọc
        except Exception as e:
            why.append(f"{c}: {type(e).__name__} {str(e)[:60]}")
        st["b"][c] = {k: v for k, v in S.items() if int(k) >= today - HIST - 2}
    for i, x in T.items():
        if x.get("old") and (len(x["d"]) >= HIST or i not in jobs):
            x.pop("old")
    f.write_text(json.dumps(st, separators=(",", ":")), "utf-8")
    left, lq = sum(len(need(T[i]["d"], today)) for i in jobs if jobs[i]["c"] in node), sum(len(need(T[i]["q"], today, CLUS)) for i in jobs if jobs[i]["c"] in node)
    say(f"  nhóm hạng ví: {len(jobs)} coin, thêm {done} ngày, còn {left} ngày chưa đọc, cụm ví còn {lq}, {time.time() - t0:.0f}s" + "".join("; " + x for x in why))
    return {i: {**T[i].get("old", {}), **T[i]["d"]} for i in jobs}, {i: (T[i]["q"], T[i].get("m")) for i in jobs}


def chart(D, now_, kinds, live, unit, today, least=5):
    """Gói số của một coin cho trang. -> {"d0", "a": [ví], "t": [[ví số mấy, đổi]], "g": [{"k", "n"}], "c": [số ví riêng trong 100 ví đầu, % họ nắm, % ví sàn, % hợp đồng]}"""
    D = {int(d): v for d, v in D.items() if v}
    if len(D) < least:
        return {}
    u, d0 = 10 ** unit, min(D)
    R, seen = range(d0, today), []

    def who(v):
        if not v or not v[-1]:
            return None
        if v[-1][0] not in seen:
            seen.append(v[-1][0])
        return [seen.index(v[-1][0]), float(f"{v[-1][1] / u:.5g}")]
    t = [who(D.get(d)) for d in R]
    G = [{"k": k, "n": [None if d not in D or D[d][j] is None else float(f"{D[d][j] / u:.5g}") for d in R]} for j, k in enumerate(GR)]
    G = [g for g in G if any(v is not None for v in g["n"])]
    if not any(g["k"] == (1, 100) for g in G):             # danh sách chưa đủ 100 ví thì chưa đủ để chia nhóm
        return {}
    if any(g["k"][0] > 100 for g in G):                    # đã có đủ các nhóm lớn thì không chia nhỏ nhóm đầu nữa
        G = [g for g in G if g["k"] == (1, 100) or g["k"][0] > 100]
    top = sorted((a for a in now_), key=lambda a: -now_[a])[:100]
    s = lambda ks: round(sum(now_[a] for a in top if kinds[a][0] in ks) / live * 100, 2)
    return {"d0": d0, "a": seen, "t": t, "g": G, "c": [sum(kinds[a][0] not in ("san", "hd") for a in top), s(("lon", "nhieu", "quy")), s(("san",)), s(("hd",))]}


def packs(Q, unit):
    """Cụm ví của một coin cho trang: [[ngày, [[số ví, tổng token, [địa chỉ]], …]], …]. Ngày đọc được mà không có cụm nào thì danh sách rỗng."""
    u = 10 ** unit
    return [[int(d), [[n, float(f"{v / u:.5g}"), w] for n, v, w in L]] for d, L in sorted(Q.items(), key=lambda x: int(x[0])) if L != 0]


def moved(m, unit):
    """Ví đổi nhiều nhất, tính ra token, cho trang."""
    u = 10 ** unit
    s = lambda v: float(f"{v / u:.5g}")
    return {"d": m["d"], "k": m["k"], "w": {n: {"r": [[x, s(v), p, q] for x, v, p, q in W["r"]], "n": W["n"], "s": [*map(s, W["s"])]} for n, W in m["w"].items()}}
