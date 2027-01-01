"""Ví lớn nhận thêm coin từ đâu: lần ngược từng lệnh để tách mua khỏi hàng mở khóa và hàng chỉ đổi chỗ.

Năm loại, xếp từ chắc tới không chắc:
  mk   hàng vừa rời hợp đồng giữ phần chưa lưu hành của dự án, kể cả khi đi vòng qua sàn
  doi  rút từ sàn, nhưng trong cùng vài giờ có ví lớn khác nạp vào chính sàn đó chừng ấy coin. Cộng lại thì không ai mua thêm
  san  rút từ sàn mà không thấy khoản nạp nào bù. Có thể là mua, không chắc tuyệt đối
  dex  nhận từ sàn phi tập trung
  vi   nhận từ ví khác đã giữ coin từ trước: OTC, lưu ký hay cùng một chủ thì chuỗi không cho biết
"""

HOUR = 3600
LOAI = ("mk", "doi", "san", "dex", "vi")


def gop(ops, a, into, gap=HOUR):
    """Gộp các lệnh của cùng một bên gửi (hoặc nhận) cách nhau dưới `gap` giây thành một khoản: [[giây đầu, giây cuối, bên kia, lượng]]."""
    out = []
    for t, f, to, v in sorted(ops):
        me, you = (to, f) if into else (f, to)
        if me != a or you == a or v <= 0:
            continue
        x = next((x for x in reversed(out) if x[2] == you and t - x[1] <= gap), None)
        if x:
            x[1], x[3] = t, x[3] + v
        else:
            out.append([t, t, you, v])
    return out


def bu(rut, nap, near=6 * HOUR, gan=.03):
    """Ghép khoản rút khỏi sàn với khoản nạp vào cùng sàn, mỗi khoản nạp chỉ dùng một lần. Cặp có lượng lệch nhau không quá `gan`
    được ghép trước vì là dấu vết rõ nhất, sau đó mới tới cặp gần giờ nhất.

    rut, nap: [(giây, lượng)]. -> với mỗi khoản rút: [(số thứ tự khoản nạp, phần ghép được)]"""
    con_r, con_n, out = [v for _, v in rut], [v for _, v in nap], [[] for _ in rut]
    for _, _, i, j in sorted((abs(r[1] - n[1]) > gan * max(r[1], n[1]), abs(r[0] - n[0]), i, j)
                             for i, r in enumerate(rut) for j, n in enumerate(nap) if abs(r[0] - n[0]) <= near):
        v = min(con_r[i], con_n[j])
        if v > 0:
            out[i].append((j, v))
            con_r[i] -= v
            con_n[j] -= v
    return out


class Lan:
    """lich(ví, từ giây, tới giây) -> [(giây, từ, tới, lượng)]. loai(ví) -> 'mk' | 'san' | 'dex' | 'hop' | 'vi'. ten(ví sàn) -> tên sàn."""

    def __init__(self, lich, loai, ten, least, near=6 * HOUR, sau=48 * HOUR, buoc=4):
        self.lich, self.loai, self.ten, self.least, self.near, self.sau, self.buoc = lich, loai, ten, least, near, sau, buoc

    def goc(self, a, t, v, k=0):
        """`v` coin rời ví `a` lúc `t` thì vốn từ đâu tới. -> [(loại, lượng, ví gốc, giây, ví sàn)]"""
        c = self.loai(a)
        if c == "hop":                                         # ví hợp đồng, kho stake: không phải chỗ mua bán
            return [("vi", v, a, t, None)]
        if c != "vi":
            return [(c, v, a, t, a)]
        if k >= self.buoc:
            return [("vi", v, a, t, None)]
        out, con = [], v
        for t0, t1, f, x in sorted(gop(self.lich(a, t - self.sau, t), a, True), key=lambda z: -z[1]):   # coin vừa vào thì coi là ra trước
            if con < self.least:
                break
            if x < self.least or t1 > t:
                continue
            y = min(x, con)
            out += self.goc(f, t1, y, k + 1)
            con -= y
        return out + ([("vi", con, a, t, None)] if con > 0 else [])

    def xet(self, nhan):
        """nhan: [(ví, từ giây, tới giây)] là các quãng ví lớn nhận nhiều. -> [[giây, ví nhận, lượng, {loại: lượng}, [[loại, ví gốc, lượng, giây đầu của ngày coin rời ví gốc], …]]]"""
        R, W = [], {}
        for a, t0, t1 in nhan:
            for s, e, f, v in gop(self.lich(a, t0, t1), a, True):
                if v >= self.least:
                    R.append([e, a, v, self.goc(f, e, v)])
        for i, r in enumerate(R):                              # mọi khoản rút từ sàn, ghép chung để không dùng một khoản nạp hai lần
            for j, (c, v, a, t, s) in enumerate(r[3]):
                if c == "san":
                    W.setdefault(self.ten(s), []).append((t, v, i, j, s))
        thay = {}
        for L in W.values():
            nap = {}
            for t, _, _, _, s in L:
                for s0, e0, f, v in gop(self.lich(s, t - self.near, t + self.near), s, True):
                    if v >= self.least and self.loai(f) != "san":
                        nap[s, f, s0] = max(nap.get((s, f, s0), (0, 0)), (v, e0))
            N = [(e0, v, f) for (s, f, s0), (v, e0) in sorted(nap.items(), key=lambda z: z[1][1])]
            N = [n for k, n in enumerate(N) if not any(m[2] == n[2] and abs(m[0] - n[0]) <= HOUR for m in N[:k])]
            for (t, v, i, j, s), P in zip(L, bu([(x[0], x[1]) for x in L], [(n[0], n[1]) for n in N], self.near)):
                new, con = [], v
                for k, y in P:
                    for c, z, a, u, *_ in self.goc(N[k][2], N[k][0], y):
                        new.append(("mk" if c == "mk" else "doi", z, a, u))
                    con -= y
                thay[i, j] = new + ([("san", con, s, t)] if con > 1e-9 * v else [])
        out = []
        for i, (t, a, v, L) in enumerate(R):
            D, G = {}, {}
            for j, x in enumerate(L):
                for c, y, g, u in thay.get((i, j), [x[:4]]):
                    D[c] = D.get(c, 0) + y
                    k = (c, g, int(u // 86400))
                    G[k] = G.get(k, 0) + y
            out.append([t, a, v, D, sorted(([c, g, y, d * 86400] for (c, g, d), y in G.items()), key=lambda z: -z[2])])
        return sorted(out)

    def toi(self, f, v, t, k=0):
        """`v` coin tới ví `f` lúc `t` rồi đi đâu: bao nhiêu trong đó lên sàn hoặc DEX trong khung `sau`. Ví nạp của sàn không có tên nên phải xem nó chuyển tiếp."""
        c = self.loai(f)
        if c in ("san", "dex"):
            return v
        if c != "vi" or k >= 2:
            return 0
        return min(v, sum(self.toi(b, x, s, k + 1) for s, _, b, x in gop(self.lich(f, t, t + self.sau), f, False) if x >= self.least))

    def di(self, a, t0, t1):
        """Phần ví `a` chuyển sang ví khác mà không lên sàn: là chuyển ví, chưa phải bán."""
        return sum(v - self.toi(b, v, s) for s, _, b, v in gop(self.lich(a, t0, t1), a, False) if v >= self.least)
