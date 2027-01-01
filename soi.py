"""Soi kỹ một coin: ví lớn nhận thêm từ đâu, ai đang giữ, trên sàn thật sự tăng hay giảm. Danh sách coin và ví ở soi.json.

Cách tính, để kiểm lại được:
1. Số dư cuối ngày (UTC) của mọi ví sàn đã biết và mọi ví trong danh sách theo dõi, đọc thẳng từ hợp đồng ở khối cuối ngày.
   Cộng đủ mọi ví sàn nên sàn đổi ví này sang ví kia không làm tổng nhảy.
2. Ngày nào một ví lớn có thêm từ MIN nguồn cung thì đọc lịch sử chuyển của ví đó rồi lần ngược (nguon.py). Tổng các lệnh trong
   ngày phải bằng đúng mức đổi số dư trên chuỗi; lệch thì ghi là chưa rõ, không đoán.
3. Nhóm hạng ví trừ đi phần hàng mở khóa và phần chỉ đổi chỗ. Mỗi ví chỉ trừ tối đa bằng mức số dư của nó đổi trong ngày đó.
"""
import json, time
from collections import Counter, defaultdict
from pathlib import Path

import holders as HD
import nguon as NG
import rank as RK

DAY, HOUR = 86400, 3600
NGAY = 30                   # số ngày lần ngược
MIN = 1e-4                  # phần nguồn cung: ví nhận thêm từ ngần này trong một ngày thì mới lần
NEAR, SAU = 3 * HOUR, 24 * HOUR
CHO = 4 * HOUR              # chờ hết khung ghép nạp rút rồi mới tính ngày vừa qua
SPAN = 200                  # giây tối đa mỗi lượt hỏi lịch sử
TRANG = 80                  # số trang tối đa mỗi lần đọc một ví
LECH = 1e-7                 # sai số cho phép khi đối chiếu, phần nguồn cung
V = 2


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

class Lich:
    """Lịch sử chuyển một coin của từng ví, từ Ethplorer, nhớ lại để lượt sau khỏi hỏi."""

    def __init__(self, nho, token, he, het, fetch=None, size=None):
        self.Q, self.token, self.he, self.het, self.fetch = nho, token, he, het, fetch or HD.fetch
        self.size = size or (100 if HD.KEY == "freekey" else 1000)

    def trang(self, a, t, lai=0):
        k = f"{a}|{t}"
        if k not in self.Q or lai:
            if time.time() > self.het:
                raise Het
            n = self.size - lai                            # đổi cỡ trang để nguồn không trả lại bản nhớ đệm cũ
            try:
                x = self.fetch(f"https://api.ethplorer.io/getAddressHistory/{a}?token={self.token}&limit={n}&timestamp={t}&apiKey={HD.KEY}")
            except Exception as e:
                raise Het(str(getattr(e, "code", type(e).__name__)))
            self.Q[k] = [[x["timestamp"], x["from"].lower(), x["to"].lower(), int(x["value"]) / self.he] for x in x.get("operations", [])
                         if x.get("from") and x.get("to") and x.get("type") != "approve"]
            self.Q[k].append(int(bool(x.get("operations"))))   # nguồn có thể trả ít hơn số dòng đã xin, nên chỉ trang rỗng mới là hết
            time.sleep(HD.STEP)
        return self.Q[k][:-1], self.Q[k][-1]

    def __call__(self, a, t0, t1, lai=0):
        u, out = -(-int(t1) // 1800) * 1800, {}
        for _ in range(TRANG):
            L, con = self.trang(a, u, lai)
            dem = Counter()
            for x in map(tuple, L):
                dem[x] += 1
                out[x, dem[x]] = x                         # hai lệnh giống hệt nhau trong một giây vẫn là hai lệnh
            if not con or not L or L[-1][0] < t0 or L[-1][0] >= u:
                break
            u = L[-1][0]
        else:
            raise Hong(f"{a[:10]} quá {TRANG} trang")
        return [x for x in out.values() if t0 <= x[0] <= t1]


def lech(lich, a, d, M, lai=0):
    """Tổng các lệnh trong ngày trừ mức đổi số dư trên chuỗi."""
    L = lich(a, d * DAY, (d + 1) * DAY - 1, lai)
    return sum(x[3] for x in L if x[2] == a) - sum(x[3] for x in L if x[1] == a) - (M[d].get(a, 0) - M[d - 1].get(a, 0))


def so_du(M, W, D, doc):
    """Điền số dư cuối ngày còn thiếu. M: {ngày: {ví: số dư}}, chỉ đọc ví chưa có trong ngày đó."""
    for d in D:
        co = M.setdefault(d, {})
        thieu = [a for a in W if a not in co]
        if thieu:
            co.update(zip(thieu, doc(thieu, d)))
    for d in [d for d in M if d not in D]:
        del M[d]


def mot(c, st, W, own, mine, loai, he, sup, doc, today, het, token, fetch=None):
    """Tính một coin. Trả về gói số cho trang, hoặc None nếu chưa đọc xong lịch sử."""
    D = list(range(today - NGAY, today))
    M = {int(d): v for d, v in st.get("M", {}).items()}
    khoa, stake, nghi, ten = set(c["khoa"]), set(c["stake"]), set(c["nghi"]), c["ten"]
    A = list(dict.fromkeys([*W, *own, *khoa, *stake, *nghi, *ten]))
    so_du(M, A, [D[0] - 1, *D], doc)
    st["M"] = M
    vi = mine(A) - khoa - stake                            # đúng các ví rank.py cộng vào nhóm
    lich = Lich(st.setdefault("L", {}), token, he, het, fetch)
    T, bad = nhan(M, D, vi, MIN * sup), []
    U = nhan(M, D, vi, MIN * sup, -1)
    for a, t, _ in T + U:
        d = t // DAY
        if f"{a}|{d}" in st.setdefault("ok", {}):
            continue
        if abs(lech(lich, a, d, M)) > LECH * sup and abs(lech(lich, a, d, M, 7)) > LECH * sup:
            bad.append((a, t))
        else:
            st["ok"][f"{a}|{d}"] = 1
    lan = NG.Lan(lich, lambda a: "mk" if a in khoa else "hop" if a in stake else loai(a), lambda a: own[a], MIN / 2 * sup, NEAR, SAU)
    if len(bad) > max(2, .05 * len(T + U)):
        raise Hong(f"{len(bad)}/{len(T + U)} quãng không khớp số dư trên chuỗi")
    R = lan.xet([x for x in T if (x[0], x[1]) not in bad])
    di = {(t // DAY, a): lan.di(a, t, e) for a, t, e in U if (a, t) not in bad}
    R += [[t + DAY - 1, a, M[t // DAY][a] - M[t // DAY - 1].get(a, 0), {"chua": M[t // DAY][a] - M[t // DAY - 1].get(a, 0)}, []] for a, t in bad if M[t // DAY][a] > M[t // DAY - 1].get(a, 0)]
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
    mo = {x[0]: x for x in [*st.get("mo", []), *c["mo"]]}   # [ngày, lượng, 1 nếu ngày chỉ là ước lượng theo lượng lưu hành, % lượng lưu hành lúc đó]
    for d in D:                                            # kho khóa vơi đi từ 0,1% nguồn cung trong một ngày là một đợt mở khóa
        v = sum(M[d - 1].get(a, 0) - M[d].get(a, 0) for a in khoa)
        if v >= .001 * sup and not any(abs(d - e) <= 3 for e in mo):
            mo[d] = [d, v, 0, round(v / (sup - sum(M[d - 1].get(a, 0) for a in khoa)) * 100, 2)]
    st["mo"] = sorted(mo.values())
    co = set(A)
    gi = lambda a: "khoa" if a in khoa else "stake" if a in stake else "nghi" if a in nghi else "san" if a in own else "ten" if a in ten else "vi" if a in vi else "hd"
    r = lambda v: float(f"{v:.6g}")
    luu = {**{d: g for d, g in st.get("G", {}).items() if int(d) >= today - 200}, **{str(d): [[r(v) for v in g] for g in G[d]] for d in D}}
    st["G"] = luu                                          # ngày đã soi thì giữ lại, để các kỳ dài dần cũng so được trên số đã trừ
    nho = (today - 35) * DAY
    st["L"] = {k: v for k, v in st["L"].items() if int(k.split("|")[1]) > nho}
    st["ok"] = {k: 1 for k in st["ok"] if int(k.split("|")[1]) >= today - 35}
    return {"d": today - 1, "n": NGAY, "sup": r(sup), "S": {k: r(v) for k, v in S.items()}, "S7": {k: r(v) for k, v in S7.items()},
            "W": [[a, r(v), {k: r(x) for k, x in L.items()}, round(t)] for a, v, L, t in K[:20]], "nw": len(K), "bad": len(bad),
            "san": [r(sum(M[d].get(a, 0) for a in own)) for d in [D[0] - 1, *D]],
            "G": luu,
            "ai": {k: [r(v), n] for k, (v, n) in ai_giu({a: v for a, v in M[D[-1]].items() if a in co}, sup, gi).items()},
            "mo": [[d, r(v), *q] for d, v, *q in st["mo"]], "ke": ky_sau(st["mo"]), "cho": c["san_lon"],
            "nh": {**{a: "khoa" for a in khoa}, **{a: "stake" for a in stake}, **{a: "nghi" for a in nghi}, **ten}}


def chay(i, c, cache, W, own, mine, loai, he, sup, doc, token, say, now=None):
    """Mỗi ngày tính một lần; đang đọc dở thì trả lại bản hôm trước và lượt sau làm tiếp."""
    f, now = cache / f"soi_{i}.json", now or time.time()
    st = json.loads(f.read_text("utf-8")) if f.exists() else {}
    if st.get("v") != V:
        st = {"v": V, "mo": st.get("mo", [])}
    today = int((now - CHO) // DAY)
    if st.get("ra", {}).get("d") != today - 1:
        t0 = time.time()
        try:
            st["ra"] = mot(c, st, W, own, mine, loai, he, sup, doc, today, t0 + SPAN, token)
            say(f"  soi {i}: {len(st['ra']['W'])} ví, {len(st['L'])} trang, dài nhất {max(map(len, st['L'].values()), default=1) - 1} dòng, {st['ra']['bad']} quãng không khớp, {time.time() - t0:.0f}s")
        except Het as e:
            say(f"  soi {i}: chưa đọc xong, đã có {len(st.get('L', {}))} trang lịch sử {e}")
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
            w[n].update(g=round(v, 4), usd=usd(v), fl=None, ex=round(ex, 4), en=int(n), st=verdict(v, ex), src=[p("san"), p("dex"), p("mk"), p("doi", "vi", "chua")])
    w.pop("90", None)
    o["so"] = {"mo": s["mo"], "ke": s["ke"]}
    if "ln" in o:                                          # đường lượng trên sàn: cộng đủ mọi ví sàn nên không nhảy khi danh sách nhãn đổi
        L = {s["d"] - len(s["san"]) + 1 + j: v for j, v in enumerate(s["san"])}
        o["ln"][2] = [round(L[d] / live * 100, 4) if (d := o["ln"][0] + j) in L else None for j in range(len(o["ln"][1]))]
