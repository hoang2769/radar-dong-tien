"""Soi kỹ một coin: ví lớn nhận thêm từ đâu, ai đang giữ, trên sàn thật sự tăng hay giảm. Danh sách coin và ví ở soi.json.

Cách tính, để kiểm lại được:
1. Số dư cuối ngày (UTC) của mọi ví sàn đã biết và mọi ví trong danh sách theo dõi, đọc thẳng từ hợp đồng ở khối cuối ngày.
   Cộng đủ mọi ví sàn nên sàn đổi ví này sang ví kia không làm tổng nhảy.
2. Đọc mọi lệnh chuyển của coin từ chuỗi. Với từng ví, tổng lệnh trong ngày phải bằng đúng mức đổi số dư; lệch thì không đăng.
   Ngày nào một ví lớn có thêm từ MIN nguồn cung thì lần ngược xem hàng từ đâu tới (nguon.py).
3. Nhóm hạng ví trừ đi phần hàng mở khóa và phần chỉ đổi chỗ. Mỗi ví chỉ trừ tối đa bằng mức số dư của nó đổi trong ngày đó.
"""
import gzip, json, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import holders as HD
import nguon as NG
import rank as RK

DAY, HOUR = 86400, 3600
NGAY = 30                   # số ngày lần ngược
MIN = .99e-4                # phần nguồn cung: ví đổi từ ngần này trong một ngày thì mới lần. Thấp hơn 0,01% một chút để lệnh số tròn không rơi đúng mép
NEAR, SAU = 3 * HOUR, 24 * HOUR
CHO = 4 * HOUR              # chờ hết khung ghép nạp rút rồi mới tính ngày vừa qua
SPAN = 200                  # giây tối đa mỗi lượt đọc lệnh chuyển
NHO = 1e-6                  # phần nguồn cung: lệnh nhỏ hơn thì chỉ dùng để đối chiếu, không nhớ
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
LECH = 1e-7                 # sai số cho phép khi đối chiếu, phần nguồn cung
V = 6


class Het(Exception):
    """Hết giờ hoặc nguồn bận: giữ phần đã đọc, lượt sau làm tiếp."""


class Hong(Exception):
    """Số không đối chiếu được: thà không hiện còn hơn hiện sai."""


# ---------- phép tính thuần, có kiểm thử ----------

def nhan(M, D, vi, least, chieu=1):
    """Ngày nào ví nào có thêm (chieu -1: vơi đi) từ `least`: [(ví, giây đầu, giây cuối)]. M: {ngày: {ví: số dư}}"""
    return [(a, d * DAY, (d + 1) * DAY - 1) for d in D for a in M[d] if a in vi and (M[d][a] - M[d - 1].get(a, 0)) * chieu >= least]


def con_lai(R, dau, cuoi):
    """Cộng theo ví rồi chỉ giữ phần còn nằm trong ví tới nay, để hàng đi qua nhiều ví không bị cộng hai lần.

    R: kết quả nguon.Lan.xet. -> [[ví, lượng, {loại: lượng}, giây nhận gần nhất]] lớn trước"""
    W = {}
    for t, a, v, D, _ in R:
        w = W.setdefault(a, [a, 0, {}, t])
        w[1], w[3] = w[1] + v, max(w[3], t)
        for c, x in D.items():
            w[2][c] = w[2].get(c, 0) + x
    for a, w in W.items():
        q = min(1, max(0, cuoi.get(a, 0) - dau.get(a, 0)) / w[1]) if w[1] else 0
        w[1], w[2] = w[1] * q, {c: x * q for c, x in w[2].items() if x * q > 0}
    return sorted((w for w in W.values() if w[1] > 0), key=lambda w: -w[1])


def tru(R, M, D, vi, di=None):
    """Phần phải trừ khỏi mức đổi của từng ví mỗi ngày. -> {ngày: {ví: [mở khóa, đổi chỗ]}}; số âm là phần ví cũ chuyển đi mà không phải bán.

    di: {(ngày, ví): lượng} ví gửi thẳng cho ví khác mà không lên sàn. Trừ cả hai chiều thì tổng không lệch về phía nào."""
    vao, ra, di = defaultdict(lambda: [0, 0, 0]), defaultdict(float), di or {}
    for t, a, v, L, G in R:
        x = vao[int(t // DAY), a]
        x[0] += L.get("mk", 0)
        x[1] += L.get("doi", 0) + L.get("vi", 0)
        x[2] += v
        for c, g, y, *s in G:
            k = int((s[0] if s else t) // DAY), g
            if c == "doi" or c == "vi" and k not in di:    # đã đọc lệnh gửi đi của ngày đó thì phần gửi thẳng nằm trong `di`
                ra[k] += y
    for k, y in di.items():
        ra[k] += y
    out = {d: {} for d in D}
    for (d, a), (mk, doi, v) in vao.items():
        if d in out and a in vi and v > 0:
            q = min(1, max(0, M[d].get(a, 0) - M[d - 1].get(a, 0)) / v)
            out[d][a] = [mk * q, doi * q]
    for (d, a), y in ra.items():
        if d in out and a in vi and (z := M[d - 1].get(a, 0) - M[d].get(a, 0)) > 0:
            x = out[d].setdefault(a, [0, 0])
            x[1] -= min(y, z)
    return out


def doi_ky(T, D, *k):
    """Cả kỳ D mỗi ví nhận về (dương) hay gửi đi (âm) bao nhiêu do dời ví, không phải mua bán; k=0: nhận bao nhiêu hàng mở khóa; k=0,1: cả hai. T: kết quả của tru"""
    S = defaultdict(float)
    for d in D:
        for a, x in T[d].items():
            S[a] += sum(x[j] for j in k or (1,))
    return S


def tong_ky(a, b, vi, X):
    """Cả kỳ các ví thêm và bớt bao nhiêu sau khi bỏ phần X (dời ví, mở khóa). a, b: số dư đầu và cuối kỳ. -> [thêm, bớt, số ví thêm, số ví bớt]"""
    S = [0, 0, 0, 0]
    for x in vi:
        v = b.get(x, 0) - a.get(x, 0)
        e = X.get(x, 0) if X.get(x, 0) * v > 0 else 0
        q = v - max(-abs(v), min(abs(v), e))
        if abs(q) > .05 * abs(v):
            k = 0 if v > 0 else 1
            S[k] += q
            S[k + 2] += 1
    return S


def nhom(M, D, vi, T):
    """Mức đổi của từng nhóm hạng và phần phải trừ: {ngày: [[đổi, mở khóa, đổi chỗ] của từng nhóm trong rank.GR]}. Hạng xếp y như rank.split."""
    out = {}
    for d in D:
        a, b = M[d - 1], M[d]
        L = sorted(b, key=lambda x: (-max(a.get(x, 0), b[x]), x))
        out[d] = [[sum(b[x] - a.get(x, 0) for x in L[lo - 1:hi] if x in vi),
                   *(sum(T[d][x][k] for x in L[lo - 1:hi] if x in T[d]) for k in (0, 1))] for lo, hi in RK.GR]
    return out


def ky_sau(mo):
    """Khoảng ngày ước tính của đợt mở khóa kế tiếp, theo quãng ngắn nhất và dài nhất giữa các đợt trước. mo: [[ngày, …]]"""
    D = sorted(x[0] for x in mo)
    G = [b - a for a, b in zip(D, D[1:])]
    return [D[-1] + min(G), D[-1] + max(G)] if len(G) >= 2 else None


def doi_lon(rows, least):
    """Mọi địa chỉ có mức đổi trong ngày từ `least`. Nhờ vậy ví vừa bán sạch, nay không còn trong bảng hạng, vẫn được tính."""
    n = defaultdict(float)
    for _, f, to, v in rows:
        n[f] -= v
        n[to] += v
    return [a for a, v in n.items() if abs(v) >= least]


def hang_di(lich, khoa, san, da, d, buoc=2):
    """Hàng rời kho dự án trong ngày d đi tới đâu trong 24 giờ: {tên sàn: lượng, "da": về ví khác của dự án, "": không thấy lên sàn}."""
    S, dung = Counter(), Counter()

    def di(a, v, t, b):
        if a in san:
            S[san[a]] += v
        elif a in da:
            S["da"] += v
        elif not b:
            S[""] += v
        else:
            for o in sorted(lich(a, t, t + DAY)):
                if o[1] == a and v > 0 and (x := min(v, o[3] - dung[o])) > 0:
                    dung[o] += x
                    v -= x
                    di(o[2], x, o[0], b - 1)
            if v > 0:
                S[""] += v
    for a in khoa:
        for o in sorted(lich(a, d * DAY, (d + 1) * DAY - 1)):
            if o[1] == a and o[2] not in khoa:
                di(o[2], o[3], o[0], buoc)
    return {k: float(f"{v:.6g}") for k, v in S.most_common() if v > 0}


def ai_giu(B, sup, loai, dau=100):
    """Nguồn cung nằm ở đâu: {loại: [lượng, số ví]}. Ví riêng chỉ kể tên nhóm khi nằm trong `dau` ví nhiều nhất, còn lại là ví nhỏ hơn."""
    H = {a for a in sorted(B, key=lambda a: (-B[a], a))[:dau]}
    S = {}
    for a, v in B.items():
        k = loai(a)
        if v > 0 and (k not in ("vi", "hd") or a in H):
            x = S.setdefault(k, [0, 0])
            x[0], x[1] = x[0] + v, x[1] + 1
    S["nho"] = [sup - sum(v for v, _ in S.values()), 0]
    return S


# ---------- đọc dữ liệu ----------

class Kho:
    """Mọi lệnh chuyển của coin trong từng ngày, đọc thẳng từ chuỗi. Chỉ nhớ lệnh từ NHO nguồn cung.

    N: {ngày: {"a": [ví], "r": [[giây, từ, tới, lượng]]}}, từ và tới là số thứ tự trong "a"."""

    def __init__(self, N):
        self.N, self.ix = N, {}

    def them(self, d, rows, least):
        """rows: [(giây, từ, tới, lượng)] của trọn ngày d."""
        A, r = {}, []
        for t, f, to, v in sorted(rows):
            if v >= least:
                r.append([int(t), A.setdefault(f, len(A)), A.setdefault(to, len(A)), float(f"{v:.9g}")])
        self.N[str(d)] = {"a": list(A), "r": r}
        self.ix.pop(d, None)

    def ngay(self, d):
        if d not in self.ix:
            X = self.ix[d] = defaultdict(list)
            if x := self.N.get(str(d)):
                for t, f, to, v in x["r"]:
                    o = (t, x["a"][f], x["a"][to], v)
                    X[o[1]].append(o)
                    if f != to:
                        X[o[2]].append(o)
        return self.ix[d]

    def __call__(self, a, t0, t1):
        return [o for d in range(int(t0 // DAY), int(t1 // DAY) + 1) for o in self.ngay(d).get(a, []) if t0 <= o[0] <= t1]


def lech(rows, M, d, sup):
    """Ví nào có tổng lệnh trong ngày khác mức đổi số dư trên chuỗi: [(ví, lệch)]."""
    n = defaultdict(float)
    for _, f, to, v in rows:
        n[f] -= v
        n[to] += v
    return [(a, x) for a in M[d] if a in M[d - 1] and abs(x := n[a] - (M[d][a] - M[d - 1][a])) > LECH * sup]


def doc_lenh(node, token, b0, b1, t0, t1, he, het=9e99, luong=4):
    """Mọi lệnh chuyển trong khối b0..b1. Giờ của lệnh suy từ số khối, vì hai đầu đã biết giờ và khối ra đều."""
    def mot_(b):
        for k in range(6):
            if time.time() > het:
                raise Het
            try:
                return node.ask("eth_getLogs", [{"address": token, "fromBlock": hex(b), "toBlock": hex(min(b1, b + 99)), "topics": [TRANSFER]}])
            except Exception as e:
                loi = e
                time.sleep(1.5 * (k + 1))
        raise Het(f"lệnh chuyển: {type(loi).__name__} {str(loi)[:60]}")
    with ThreadPoolExecutor(luong) as ex:
        L = [x for r in ex.map(mot_, range(b0, b1 + 1, 100)) for x in r]
    g = (t1 - t0) / max(1, b1 - b0 + 1)
    return [(t0 + (int(x["blockNumber"], 16) - b0) * g, "0x" + x["topics"][1][-40:], "0x" + x["topics"][2][-40:], int(x["data"], 16) / he) for x in L if len(x["topics"]) > 2]


def so_du(M, W, D, doc):
    """Điền số dư cuối ngày còn thiếu. M: {ngày: {ví: số dư}}, chỉ đọc ví chưa có trong ngày đó."""
    for d in D:
        co = M.setdefault(d, {})
        thieu = [a for a in W if a not in co]
        if thieu:
            co.update(zip(thieu, doc(thieu, d)))
    for d in [d for d in M if d not in D]:
        del M[d]


def mot(c, st, W, own, mine, loai, sup, doc, lenh, today, het):
    """Tính một coin. Trả về gói số cho trang, hoặc None nếu chưa đọc xong lịch sử."""
    D = list(range(today - NGAY, today))
    M = {int(d): v for d, v in st.get("M", {}).items()}
    khoa, stake, nghi, ten, da = set(c["khoa"]), set(c["stake"]), set(c["nghi"]), c["ten"], set(c["da"])
    A = list(dict.fromkeys([*W, *own, *khoa, *stake, *nghi, *ten, *da]))
    cac = [D[0] - 2, D[0] - 1, *D]
    so_du(M, A, cac, doc)
    st["M"] = M
    kho = Kho(st.setdefault("N", {}))
    for d in [D[0] - 1, *D]:
        if str(d) not in kho.N:
            rows = lenh(d, het)
            A = list(dict.fromkeys([*A, *doi_lon(rows, MIN * sup)]))
            so_du(M, A, cac, doc)
            if X := lech(rows, M, d, sup):
                raise Hong(f"ngày {d}: {len(X)} ví không khớp số dư, lệch nhất {max(X, key=lambda x: abs(x[1]))}")
            kho.them(d, rows, NHO * sup)
    them = {a for d in D for a in doi_lon({o for L in kho.ngay(d).values() for o in L}, MIN * sup)} - set(A) | set(A) - set(W) - set(own) - khoa - stake - nghi - set(ten) - da
    A = list(dict.fromkeys([*A, *sorted(them)]))           # ví từng đổi lớn trong kỳ mà bảng hạng hôm nay không còn
    so_du(M, A, cac, doc)
    vi = mine(A) - khoa - stake - da
    W = [*W, *sorted(them - set(W))]
    dd = Kho({**kho.N})                                    # mấy giờ đầu hôm nay chỉ để ghép nạp rút cuối ngày qua, không lưu lại
    dd.them(today, lenh(today, het), NHO * sup)
    least = MIN / 2 * sup
    lan = NG.Lan(dd, lambda a: "mk" if a in khoa else "hop" if a in stake or a in da else loai(a), lambda a: own[a], least, NEAR, SAU)
    R = lan.xet(nhan(M, D, vi, MIN * sup))
    di = {(t // DAY, a): lan.di(a, t, e) for a, t, e in nhan(M, D, vi, MIN * sup, -1)}
    X = tru(R, M, D, vi, di)
    G = nhom({d: {a: x.get(a, 0) for a in W} for d, x in M.items()}, D, vi, X)
    K = con_lai(R, M[D[0] - 1], M[D[-1]])
    S = Counter()
    for w in K:
        S.update(w[2])
    K7 = con_lai([r for r in R if r[0] >= D[-7] * DAY], M[D[-7] - 1], M[D[-1]])
    S7 = Counter()
    for w in K7:
        S7.update(w[2])
    # [ngày, lượng, 1 nếu chưa thấy lệnh gốc trên chuỗi, % lượng lưu hành lúc đó, hàng đi đâu]. Đợt đã đối chiếu tay trong soi.json thắng đợt ghi cạnh nó.
    mo = {x[0]: x for x in [*(x for x in st.get("mo", []) if all(abs(x[0] - y[0]) > 3 for y in c["mo"])), *c["mo"]]}
    for d in D:                                            # kho khóa vơi đi từ 0,1% nguồn cung trong một ngày là một đợt mở khóa
        v = sum(M[d - 1].get(a, 0) - M[d].get(a, 0) for a in khoa)
        if v >= .001 * sup and not any(abs(d - e) <= 3 for e in mo):
            mo[d] = [d, v, 0, round(v / (sup - sum(M[d - 1].get(a, 0) for a in khoa)) * 100, 2), {}]
        if d in mo and mo[d][4] == {} and str(d + 1) in dd.N:   # chờ đủ 24 giờ sau đó mới biết hàng đi đâu
            mo[d] = [*mo[d][:4], hang_di(dd, khoa, own, da, d)]
    st["mo"] = sorted(mo.values())
    co = set(A)
    gi = lambda a: "khoa" if a in khoa else "stake" if a in stake else "da" if a in da else "nghi" if a in nghi else "san" if a in own else "ten" if a in ten else "vi" if a in vi else "hd"
    r = lambda v: float(f"{v:.6g}")
    luu = {**{d: g for d, g in st.get("G", {}).items() if int(d) >= today - 200}, **{str(d): [[r(v) for v in g] for g in G[d]] for d in D}}
    st["G"] = luu                                          # ngày đã soi thì giữ lại, để các kỳ dài dần cũng so được trên số đã trừ
    st["N"] = {k: v for k, v in kho.N.items() if int(k) >= D[0] - 1}
    return {"d": today - 1, "n": NGAY, "sup": r(sup), "S": {k: r(v) for k, v in S.items()}, "S7": {k: r(v) for k, v in S7.items()},
            "W": [[a, r(v), {k: r(x) for k, x in L.items()}, round(t)] for a, v, L, t in K[:20]], "nw": len(K),
            "san": [r(sum(M[d].get(a, 0) for a in own)) for d in [D[0] - 1, *D]],
            "G": luu,
            "ai": {k: [r(v), n] for k, (v, n) in ai_giu({a: v for a, v in M[D[-1]].items() if a in co}, sup, gi).items()},
            "mo": [[d, r(v), *q] for d, v, *q in st["mo"]], "ke": ky_sau(st["mo"]), "cho": c["san_lon"],
            "qu": [r(M[D[-1]][c["quy"]]), r(M[D[-1]][c["quy"]] - M[D[0] - 1][c["quy"]])], "them": len(them),
            "dv": {str(n): {a: r(v) for a, v in doi_ky(X, D[-n:]).items() if abs(v) >= MIN / 10 * sup} for n in RK.BACK},
            "tong": {str(n): [round(v) for v in tong_ky(M[D[-n] - 1], M[D[-1]], vi, doi_ky(X, D[-n:], 0, 1))] for n in RK.BACK},
            "mk": {str(n): {a: r(v) for a, v in doi_ky(X, D[-n:], 0).items() if v > 0} for n in RK.BACK},
            "nh": {**{a: "khoa" for a in khoa}, **{a: "stake" for a in stake}, **{a: "nghi" for a in nghi}, **ten}}


def chay(i, c, cache, W, own, mine, loai, sup, doc, lenh, say, now=None):
    """Mỗi ngày tính một lần; đang đọc dở thì trả lại bản hôm trước và lượt sau làm tiếp."""
    f, now = cache / f"soi_{i}.json", now or time.time()
    st = json.loads(f.read_text("utf-8")) if f.exists() else {}
    if st.get("v") != V:
        cu, st = st, {"v": V, "mo": st.get("mo", [])}
        g = Path(__file__).with_name(f"soi_seed_{i}.json.gz")   # lệnh chuyển 31 ngày đầu đọc sẵn và đã đối chiếu, để khỏi chờ nhiều lượt
        if g.exists():
            st["N"] = json.loads(gzip.decompress(g.read_bytes()))
        if cu.get("v") in (3, 4, 5):                       # bản 3 tới 5 lưu cùng kiểu, số đã đối chiếu rồi
            st.update({k: cu[k] for k in ("N", "M", "G") if k in cu})
    today = int((now - CHO) // DAY)
    if st.get("ra", {}).get("d") != today - 1:
        t0 = time.time()
        try:
            st["ra"] = mot(c, st, W, own, mine, loai, sup, doc, lenh, today, t0 + SPAN)
            say(f"  soi {i}: {len(st['ra']['W'])} ví, thêm {st['ra']['them']} ví ngoài bảng hạng, {len(st['N'])} ngày lệnh chuyển khớp số dư, {time.time() - t0:.0f}s")
        except Het as e:
            say(f"  soi {i}: chưa đọc xong, đã có {len(st.get('N', {}))} ngày {e}")
        except Hong as e:
            say(f"  soi {i}: không đăng, {e}")
        f.write_text(json.dumps(st, separators=(",", ":")), "utf-8")
    x = st.get("ra")
    return x if x and x["d"] >= today - 4 else None        # quá cũ thì thôi, trang dùng lại cách hiển thị chung


def ghep(x, s, o, live, usd, verdict):
    """Đưa số đã soi vào biểu đồ nhóm hạng (x) và gói số của coin (o), để mọi trang nói cùng một con số."""
    G, k = {int(d): v for d, v in s["G"].items()}, {g: j for j, g in enumerate(RK.GR)}
    for g in x["g"]:
        j, n, mo = k[tuple(g["k"])], g["n"], []
        for q in range(len(n)):
            if x["d0"] + q in G:
                v, a, b = G[x["d0"] + q][j]                # lấy luôn mức đổi tính cùng một danh sách ví với phần trừ
                n[q] = float(f"{v - a - b:.5g}")
                if a or b:
                    mo.append([q, a, b])
        g["tru"] = mo
    x["ad"] = min(G, default=s["d"] + 1)
    w = o["w"]
    for n, S in (("7", s["S7"]), ("30", s["S"])):
        if n in w:                                         # ví hạng 1–100 đổi bao nhiêu sau khi trừ hàng mở khóa và chuyển ví
            v = sum(z[0][0] - z[0][1] - z[0][2] for d, z in G.items() if d > s["d"] - int(n)) / live * 100
            ex = (s["san"][-1] - s["san"][-1 - int(n)]) / live * 100
            p = lambda *c: round(sum(S.get(q, 0) for q in c) / live * 100, 4)
            w[n].update(g=round(v, 4), usd=usd(v), fl=None, ex=round(ex, 4), en=int(n), st=verdict(v, ex), src=[p("san"), p("dex"), p("mk"), p("doi", "vi")])
    w.pop("90", None)
    for z in o.get("l", []):                               # phần mua của từng ví: trừ dời ví và hàng mở khóa, kỳ chưa soi thì để trống
        for n, q in zip((7, 30, 90), z[5]):
            if q:
                x = s["dv"].get(str(n))
                v = None if x is None else q[0] - (x.get(z[0].lower(), 0) + s["mk"][str(n)].get(z[0].lower(), 0)) / live * 100
                q[1] = v and round(max(0, min(q[0], v)) if q[0] > 0 else min(0, max(q[0], v)), 4)
    o["so"] = {"mo": s["mo"], "ke": s["ke"]}
    if "ln" in o:                                          # đường lượng trên sàn: cộng đủ mọi ví sàn nên không nhảy khi danh sách nhãn đổi
        L = {s["d"] - len(s["san"]) + 1 + j: v for j, v in enumerate(s["san"])}
        o["ln"][2] = [round(L[d] / live * 100, 4) if (d := o["ln"][0] + j) in L else None for j in range(len(o["ln"][1]))]
