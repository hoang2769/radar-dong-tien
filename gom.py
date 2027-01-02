"""Bóng gom hàng: từng coin đang được gom hay bị xả, bao nhiêu phần nguồn cung, ví nào làm, có cá voi thật không.

Cách tính, để kiểm lại được:
1. Số dư của mọi ví đọc thẳng từ hợp đồng token (balanceOf) ở cùng một khối. Ethplorer và Binplorer chỉ dùng để biết ví
   nào nằm trong 100 ví đầu; số của họ được đem so với số trên chain rồi ghi lại độ lệch.
2. Số dư ngày cũ = số dư hôm nay trừ ngược từng lệnh chuyển. Ví đọc được trọn lịch sử thì phần còn lại phải bằng đúng 0,
   lần đọc sau phải khớp đúng số dư lần trước; không khớp thì bỏ ví đó, không đoán.
3. "Gom" chỉ tính hàng nhận từ ví sàn hoặc từ sàn phi tập trung. Hàng nhận từ hợp đồng khác (mở khóa, kho dự án) hay từ một
   ví riêng khác (có thể là cùng chủ đổi ví) được tách riêng, không cộng vào.
4. Chỉ nhìn ví lớn của HÔM NAY thì nghiêng về bên gom, vì ví đã bán hết không còn trong danh sách. Nên luôn đặt cạnh phần nguồn
   cung nằm trên ví sàn, và một nhóm ví chốt cứng từ trước rồi mới đo. Hai bên trái nhau thì không gọi là gom.
"""
import calendar, hashlib, json, re, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import holders as HD
import chup as CH
import rank as RK
import san_bu as SB
import soi as SO_
import wallets as W

DAY = 86400
WIN = (7, 30, 90)
HIST = 181                  # số ngày giữ lại cho biểu đồ, bằng số ngày giá web đang có
OWN = (.001, 1e5)            # cá voi của riêng một coin: phần nguồn cung và số USD tối thiểu đang nắm
TRACK, LEAST = 20, .01      # mỗi coin dựng lịch sử cho ngần này ví; ví nắm dưới ngần này % thì bỏ qua
COVER = .6                  # ví đủ lịch sử phải nắm từ ngần này phần hàng của các ví theo dõi thì mới kết luận
MOVE = .05                  # đổi từ ngần này điểm % nguồn cung mới gọi là gom hoặc xả
PAGE = 100 if HD.KEY == "freekey" else 1000
DEEP = 1000                 # ví có hơn ngần này lệnh trong 90 ngày thì coi là không đủ lịch sử
HOURLY = 90 if HD.KEY == "freekey" else 900
RUN, SPAN = (36, 80) if HD.KEY == "freekey" else (200, 90)
FEW, THIN = 3, 1            # dưới 3 ví, hoặc các ví đó nắm dưới 1% nguồn cung thì chưa đủ để kết luận
TINY = 1e-5                 # đổi dưới 0,001% nguồn cung thì khỏi đọc lại lệnh
JUMP = .25                  # một ngày đổi quá mức này là sàn đổi ví, không phải khách nạp rút
BACK = {"ethereum": 50, "binance-smart-chain": 100}   # đọc lùi vài khối để bên liệt kê lệnh kịp ghi hết
ZERO = "0x" + "0" * 40
# Nơi mua bán không lưu ký: lệnh từ đây là mua thật, khác với hợp đồng mở khóa hay kho dự án
DEX = {"0x000000000004444c5dc75cb358380d2e3de08a90", "0x9008d19f58aabd9ed0d60971565aa8510560ab41", "0x66a9893cc07d91d95644aedd05d03f95e1dba8af",
       "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad", "0x68b3465833fb72a70ecdf485e0e4c7bb8665fc45", "0x6131b5fae19ea4f9d964eac0408e4408b66337b5",
       "0xdef171fe48cf0115b1d80b88dc8eab59176fee57", "0xcf5540fffcdc3d510b18bfca6d2b9987b0772559", "0xba12222222228d8ba445958a75a0704d566bf2c8",
       "0xba1333333333a1ba1108e8412f11850a5c319ba9", "0x13f4ea83d0bd40e75c8222255bc855a974568dd4", "0x238a358808379702088667322f80ac48bad5e6c4"}
DEX_NAME = re.compile(r"^(1inch|CoW|0x: (Settler|Mainnet Settler|Exchange|Allowance)|HiFiSwap|ZKSwap|Curve\.fi.*Pool)", re.I)


# ---------- phép tính thuần, có kiểm thử ----------

def rebuild(bal, me, ops, full):
    """Trừ ngược các lệnh khỏi số dư `bal`. ops: [(giây, từ, đến, lượng)] mới trước cũ sau, đã bỏ lệnh sau mốc đọc số dư.

    Trả về (ngày, dư, cũ nhất) với ngày = {ngày: [dư cuối ngày, {bên gửi: lượng nhận}]}, dư = số dư trước lệnh cũ nhất đã tính.
    full = False (còn lệnh cũ hơn chưa đọc): bỏ các lệnh cùng giây với lệnh cuối, vì có thể mới thấy một phần.
    Số dư có lúc âm nghĩa là thiếu lệnh, trả về None."""
    cut = None if full or not ops else ops[-1][0]
    out, last = {}, None
    for t, a, b, v in ops:
        if bal < 0 and t != last:                          # trong cùng một giây thứ tự lệnh có thể lẫn, nên chỉ xét khi sang giây khác
            return None
        last = t
        if t == cut:
            break
        d = out.setdefault(t // DAY, [bal, {}])
        if a == b:
            continue
        if b == me:
            d[1][a] = d[1].get(a, 0) + v
            bal -= v
        elif a == me:
            bal += v
    if bal < 0:
        return None
    if cut is not None:
        out.setdefault(cut // DAY, [bal, {}])
    return out, bal, cut


def at(days, day, cov):
    """Số dư cuối ngày `day`. days: {ngày: [dư, …]}; cov: ngày sớm nhất biết chắc, 0 là biết trọn lịch sử. Không biết thì None."""
    if cov and day < cov:
        return None
    k = max((d for d in days if d <= day), default=None)
    return 0 if k is None else days[k][0]


def known(w, now, day, today, tiny=0):
    """Số dư cuối ngày `day`, hoặc None. Ví vừa đổi mà chưa đọc lệnh mới thì từ ngày đọc lần trước tới hôm qua là chưa biết."""
    if day >= today:
        return now
    if abs(now - w["b"]) > tiny and day >= w["t"] // DAY:
        return None
    return at(w["d"], day, w["c"])


def daily(A, W_, now_, today, n, tiny=0):
    """Nhóm ví A đổi số dư mỗi ngày: {ngày: [ròng, phần nhận từ nơi không phải chỗ mua bán, ví góp nhiều nhất, ví đó đổi]}.

    Ngày nào các ví biết đủ số nắm chưa tới 60% phần của nhóm thì bỏ trống, không nội suy."""
    size = {a: max([now_[a], *(v[0] for v in W_[a]["d"].values())] if a in W_ else [now_[a]]) for a in A}
    tot, out = sum(size.values()), {}
    for d in range(today - n + 1, today + 1):
        net = oth = got = 0
        top = (None, 0)
        for a in A:
            w = W_.get(a)
            x, y = (known(w, now_[a], d - 1, today, tiny), known(w, now_[a], d, today, tiny)) if w else (None, None)
            if x is None or y is None:
                continue
            got += size[a]
            net += y - x
            oth += w["d"].get(d, [0] * 5)[3]
            if abs(y - x) > abs(top[1]):
                top = (a, y - x)
        if tot and got >= COVER * tot:
            out[d] = [net, oth, *top]
    return out


def day_flows(X, today):
    """Rút trừ nạp mỗi ngày, theo số coin, chỉ những ngày đọc đủ 24 giờ. X: sổ exflow. -> {coin: {ngày: ròng}}, dương là rời sàn."""
    out, D = {}, defaultdict(dict)
    for h, x in X.get("hours", {}).items():
        for i, (a, b) in x.items():
            D[int(h) // DAY][i] = D[int(h) // DAY].get(i, 0) + b - a
    for name, x in X.get("days", {}).items():
        d = day_no(name)
        cov = sum(max(0, min(b, (d + 1) * DAY) - max(a, d * DAY)) for a, b in X.get("seg", []))
        if d < today and cov >= DAY - 600:
            for i in x:
                out.setdefault(i, {})[d] = D[d].get(i, 0)
    return out


def day_no(name):
    return calendar.timegm(time.strptime(name, "%Y-%m-%d")) // DAY


def gained(d, other):
    """Phần gom thật: tăng thêm trừ hàng nhận từ nơi không phải mua. Nhận rồi chuyển đi tiếp thì không thành xả."""
    return max(d - other, 0) if d > 0 else d


def window(w, now, today, n):
    """Một ví đổi thế nào trong n ngày: (đổi, gom, nhận từ sàn, từ DEX, từ nơi khác, từ ví lớn khác) hoặc None nếu thiếu lịch sử."""
    old = known(w, now, today - n, today)
    if old is None:
        return None
    s, x, o, t = (sum(v[k] for d, v in w["d"].items() if d > today - n) for k in range(1, 5))
    late = now - w["b"]                                    # đổi sau lần đọc lệnh gần nhất: chưa biết từ đâu nên không tính là gom
    o += max(late, 0)
    return now - old, gained(now - old, o), s, x, o, t


def started(days, cov, now, up=True):
    """Ngày bắt đầu đợt gom (hoặc xả): lần đổi đầu tiên sau đáy (đỉnh) gần nhất."""
    K = sorted(days)
    if not K:
        return None
    L = ([] if cov else [(K[0] - 1, 0)]) + [(k, days[k][0]) for k in K]   # biết trọn lịch sử thì trước lệnh đầu là 0
    ext = (min if up else max)(b for _, b in L)
    i = max(j for j, (_, b) in enumerate(L) if b == ext)
    return L[i + 1][0] if i + 1 < len(L) else None


def paid(days, since, price):
    """Giá trung bình lúc nhận hàng từ sàn và DEX, theo giá đóng cửa ngày. Là ước tính. price(ngày) -> giá hoặc None."""
    q = u = 0
    for d, v in days.items():
        p, x = price(d), v[1] + v[2]
        if d > since and x and p:
            q, u = q + x, u + x * p
    return u / q if q else None


def split(share, ex_all, circ=100):
    """Chia nguồn cung thành các phần, cộng lại đúng 100. share: {loại: %} của 100 ví đầu; ex_all: % trên mọi ví sàn đã biết.

    Trả về (các phần, hàng trôi nổi). Trôi nổi = trên sàn + ví nhỏ ngoài 100 ví đầu, không vượt lượng đang lưu hành."""
    g = {k: max(0, share.get(k, 0)) for k in ("lon", "nhieu", "quy", "hd", "san")}
    top = sum(g.values())
    if ex_all is not None and ex_all > g["san"] and top - g["san"] + ex_all <= 100:
        g["san"] = ex_all
    s = sum(g.values())
    if s > 100.5:
        return None, None                                  # số liệu tự mâu thuẫn thì bỏ, không ép cho vừa
    if s > 100:
        g = {k: v * 100 / s for k, v in g.items()}
    g["con"] = max(0, 100 - sum(g.values()))
    return g, min(g["san"] + g["con"], circ)


def on_exchange(E, today, n, first=0):
    """Phần nguồn cung trên sàn đổi bao nhiêu trong n ngày. E: {ngày: %}. Trả về (đổi, số ngày thật có) hoặc (None, 0)."""
    K = sorted(d for d in E if first <= d <= today)
    for a, b in zip(K[::-1][1:], K[::-1]):
        if E[a] and abs(E[b] / E[a] - 1) > JUMP:           # sàn đổi ví: chỉ dùng phần sau đó
            K = [d for d in K if d >= b]
            break
    if len(K) < 2:
        return None, 0
    a = max((d for d in K if d <= today - n), default=K[0])
    return E[K[-1]] - E[a], K[-1] - a


def verdict(g, ex, least=MOVE):
    """gom / xa / trai (hai số trái nhau) / yen. g: điểm % ví lớn gom; ex: điểm % trên sàn đổi, None là chưa có để đối chiếu."""
    if g is None:
        return None
    if g >= least:
        return "trai" if ex is not None and ex >= least else "gom"
    if g <= -least:
        return "trai" if ex is not None and ex <= -least else "xa"
    return "yen"


def fish(row, bal, tags):
    """Cỡ cá của một lệnh nạp rút: 0, 1 hoặc 2. row: [giây, coin, 1 nạp/0 rút, usd, sàn, ví, tx, ví gốc, từ sàn].

    Cần có tx, biết ví đứng sau và đo được số dư. Với lệnh nạp, chính số tiền vừa gửi cũng là số dư ví từng có.
    Hợp đồng, ví giống tạo lập thị trường, ví có thể là của chính sàn, và tiền chuyển từ sàn này sang sàn kia thì không tính."""
    _, _, into, usd, _, _, tx, src, frm = row
    if not tx or frm or into and not src or tags:
        return 0
    return W.size(max(bal or 0, usd if into else 0))


def own_fish(row, tags, share, usd):
    """Cá voi của riêng một coin: 0.5 nếu ví nắm từ 0,1% nguồn cung và từ 100 nghìn USD coin đó, dù tổng tài sản chưa tới 1 triệu."""
    return .5 if share >= OWN[0] and usd >= OWN[1] and fish(row, 1e12, tags) else 0


def day_sum(rows, now, hours=24):
    """Tóm tắt cá trong 24 giờ: {r|n: [số ví cá voi, số ví siêu cá voi, usd, số cá voi của riêng coin]}, r là rút, n là nạp."""
    out = {}
    for k, into in (("r", 0), ("n", 1)):
        R = [r for r in rows if r[1] == into and r[0] > now - hours * 3600]
        z = {}
        for r in R:
            z[r[4]] = max(z.get(r[4], 0), r[6])
        if R:
            out[k] = [sum(x == 1 for x in z.values()), sum(x == 2 for x in z.values()), round(sum(r[2] for r in R)), sum(x == .5 for x in z.values())]
    return out


# ---------- đọc dữ liệu ----------

class Chain:
    """Đọc số dư trên một chain, mọi lệnh ở cùng một khối."""
    def __init__(self, c, url, post, encode, decode, multi):
        self.c, self.url, self.post, self.enc, self.dec, self.multi = c, url, post, encode, decode, multi
        head = int(self.one("eth_blockNumber", []), 16)
        b = self.one("eth_getBlockByNumber", [hex(head - BACK[c]), False])
        self.block, self.ts = b["number"], int(b["timestamp"], 16)

    def one(self, m, p):
        r = self.post(self.url, {"jsonrpc": "2.0", "id": 1, "method": m, "params": p})
        if r.get("result") is None:
            raise RuntimeError(str(r.get("error", {}).get("message", "node không trả lời"))[:100])
        return r["result"]

    def many(self, calls, block=None):
        P = [calls[i:i + 700] for i in range(0, len(calls), 700)]
        with ThreadPoolExecutor(4) as ex:
            return [x for g in ex.map(lambda c: self.dec(self.one("eth_call", [{"to": self.multi, "data": self.enc(c)}, block or self.block])), P) for x in g]

    def code(self, A):
        """0 ví thường, 1 hợp đồng, 2 bể thanh khoản DEX. Địa chỉ không đọc được thì vắng mặt."""
        out = {}
        try:                                               # hỏi cỡ mã của 700 địa chỉ trong một lần (node giới hạn 768); 23 byte là ví thường có gắn ủy quyền (EIP-7702)
            for i in range(0, len(A), 700):
                r = self.one("eth_call", [{"data": SIZES + "".join("0" * 24 + a[2:].lower() for a in A[i:i + 700])}, "latest"])[2:]
                if len(r) != 64 * len(A[i:i + 700]):
                    raise ValueError("thiếu kết quả")
                out.update({a: int(int(r[64 * k:64 * k + 64], 16) not in (0, 23)) for k, a in enumerate(A[i:i + 700])})
        except Exception:                                  # node không cho kiểu hỏi này thì hỏi từng địa chỉ
            out = {}
        for i in range(0, 0 if out else len(A), 100):
            for x in self.post(self.url, [{"jsonrpc": "2.0", "id": j, "method": "eth_getCode", "params": [a, "latest"]} for j, a in enumerate(A[i:i + 100])]):
                if "result" in x:
                    out[A[i + x["id"]]] = int(x["result"] not in ("0x", "") and not x["result"].startswith("0xef0100"))
        C = [a for a in out if out[a]]

        def pool(L):                                       # hợp đồng ngốn hết tài nguyên khi bị hỏi thì chia đôi để tìm ra, coi như không phải bể
            try:
                return self.many([(a, "0dfe1681") for a in L], "latest") if L else []
            except Exception as e:
                if "gas" not in str(e):
                    raise
                return [None] if len(L) < 2 else pool(L[:len(L) // 2]) + pool(L[len(L) // 2:])
        for a, t0 in zip(C, pool(C)):
            if t0:                                         # có hàm token0() là bể của Uniswap, PancakeSwap và các bản sao
                out[a] = 2
        return out


# Đoạn mã chạy tạm trên node, không ghi gì lên blockchain: nhận danh sách địa chỉ, trả về cỡ mã (extcodesize) của từng địa chỉ
SIZES = "0x601f380380601f60003960005b80513b8152602001818110600c57506000f3"
bal = lambda a: "70a08231" + "0" * 24 + a[2:].lower()


def history(c, a, token, upto, page, skip=()):
    """Một trang lệnh chuyển của ví, mới nhất trước. Nguồn nhớ tạm kết quả mà bỏ quên mốc giờ, nên mỗi trang đổi `limit`
    và kiểm lại mốc giờ trong câu trả lời."""
    n = PAGE - page % 20
    d = HD.fetch(f"{HD.API[c]}/getAddressHistory/{a}?token={token}&limit={n}&timestamp={upto}&apiKey={HD.KEY}")
    L = d["operations"]
    ops = [(x["timestamp"], x["from"].lower(), x["to"].lower(), int(x["value"])) for x in L if x.get("from") and x.get("to") and x.get("type") != "approve"]
    T = [x["timestamp"] for x in L]
    if T and (max(T) > upto or T != sorted(T, reverse=True)):
        raise ValueError("mốc giờ sai")
    return ops, len(L) < n


def sync(w, c, a, token, now, ts, today, load=history, sleep=time.sleep):
    """Đọc lệnh của một ví và cập nhật sổ. Trả về [ngày mới có tên bên gửi] để xếp loại, hoặc None nếu không khớp.

    w: {"b": dư lần trước, "t": giây lần trước, "d": …, "c": ngày biết sớm nhất, "e": [giây, dư] để đọc tiếp phần cũ, "n": số lệnh, "q": số trang đã hỏi}"""
    if w and w["b"] != now:                                # có lệnh mới từ lần đọc trước: đọc bù rồi phải khớp đúng số dư cũ
        ops, full, page = [], False, 0
        upto = ts
        while page < 3:
            L, full = load(c, a, token, upto, w["q"] + page)
            sleep(HD.STEP)
            if ops:                                        # trang sau lặp lại lệnh cùng giây với lệnh cuối trang trước
                ops = [x for x in ops if x[0] > upto]
            ops, page = ops + L, page + 1
            if full or not L or L[-1][0] <= w["t"]:
                break
            upto = L[-1][0]
        else:
            return None
        r = rebuild(now, a, [x for x in ops if x[0] > w["t"]], True)
        if not r or r[1] != w["b"]:
            return None
        w.update(b=now, t=ts, q=w["q"] + page)
        return r[0]
    if w:                                                  # đọc tiếp phần cũ hơn
        t, b = w["e"]
        ops, full = load(c, a, token, t, w["q"])
    else:
        w.update(b=now, t=ts, d={}, n=0, q=0, c=0)
        b = now
        ops, full = load(c, a, token, ts, 0)
    sleep(HD.STEP)
    r = rebuild(b, a, ops, full)
    if not r or full and r[1] != 0:                        # đọc trọn lịch sử mà không về đúng 0: token tự đổi số dư hoặc nguồn thiếu lệnh
        return None
    w["n"], w["q"] = w["n"] + len(ops), w["q"] + 1
    w["c"] = 0 if full else r[2] // DAY
    w["e"] = None if full or w["c"] <= today - WIN[-1] - 1 or w["n"] >= DEEP else [r[2], r[1]]
    return r[0]


def merge(w, days, group, older=False):
    """Cộng các ngày mới đọc vào sổ của ví. group(bên gửi) -> 1 sàn, 2 DEX, 3 nơi khác, 4 ví lớn khác cùng coin.

    older: đang đọc ngược phần cũ, nên ngày trùng thì số dư cuối ngày đã có là đúng, chỉ cộng thêm lượng nhận."""
    for d, (b, src) in days.items():
        x, new = w["d"].get(d), [b, 0, 0, 0, 0]
        for a, v in src.items():
            new[group(a)] += v
        w["d"][d] = new if not x else [x[0] if older else b, *(p + q for p, q in zip(x[1:], new[1:]))]


def trim(w, today):
    """Bỏ các ngày quá cũ, giữ một mốc để còn biết số dư lúc bắt đầu khung."""
    K = sorted(d for d in w["d"] if d <= today - HIST - 1)
    for d in K[:-1]:
        w["d"].pop(d)
        w["c"] = K[-1]                                     # phần cũ hơn đã bỏ, từ đây không còn "trọn lịch sử"


def groups(own, name, code, tracked):
    """Hàm xếp loại bên gửi. Chưa đọc được mã thì coi là nơi khác, để không gọi nhầm là mua."""
    def g(a):
        if a in own:
            return 1
        if a in DEX or DEX_NAME.match(name.get(a, "")) or code.get(a) == 2:
            return 2
        return 4 if a in tracked else 3
    return g


# ---------- chạy ----------

def update(tokens, plat, post, rpc, enc, dec, multi, cache, out_dir, flow, series, say):
    """series: {id: {"t0": mili giây, "c": [giá đóng cửa ngày]}}, để ước tính giá trung bình lúc nhận hàng."""
    hf, f = cache / "holders.json", cache / "gom.json"
    H = json.loads(hf.read_text("utf-8"))
    seed = Path(__file__).with_name("gom_seed.json")   # lịch sử ví dựng sẵn, để lượt đầu không phải bắt đầu từ số không
    st = json.loads((f if f.exists() else seed).read_text("utf-8")) if f.exists() or seed.exists() and cache.name == "cache" else {}
    for k in ("w", "ex", "whale", "meas", "fix", "bad", "xn"):
        st.setdefault(k, {})
    C = st.setdefault("code", {c: {} for c in HD.API})
    for i in st["w"].values():
        for w in i.values():
            w["d"], w["b"] = {int(d): v for d, v in w["d"].items()}, int(w["b"])
            if w["e"]:
                w["e"][1] = int(w["e"][1])
    J, now = HD.names(), time.time()
    today, T = int(now // DAY), {t["id"]: t for t in tokens if t.get("p") and t.get("mc")}
    own, name = J["san"], J["hd"] | J["quy"]
    seen = Counter(a for h in H["t"].values() for a, _ in h.get("top", []))
    many = {a for a, k in seen.items() if k >= HD.MANY}
    flow, S = flow or {}, series or {}
    sent = {a.lower() for L in json.loads((HD.ROOT / "exchange_wallets.json").read_text("utf-8")).values() for a in L}
    sig = hashlib.md5(json.dumps(sorted(sent)).encode()).hexdigest()[:8]
    if st.get("exsig") != sig:                             # đổi danh sách ví sàn thì các ngày trước không so được nữa
        st["ex0"] = today if "exsig" in st else 0
        st["exsig"] = sig

    def price(i):
        s = S.get(i)
        return lambda d: s["c"][k] if s and 0 <= (k := d - s["t0"] // (DAY * 1000)) < len(s["c"]) else None

    # 1. Số dư đọc thẳng trên chain cho mọi ví trong danh sách, ví đang theo dõi và nhóm ví đã chốt
    N, live, unit, Q, chk, err = {}, {}, {}, {}, {"n": 0, "bad": 0, "max": 0}, []
    for c in HD.API:
        L = [i for i, h in H["t"].items() if i in T and h.get("c") == c and h.get("top") and now - h["t"] < 4 * DAY]
        if not L:
            continue
        try:
            Q[c] = q = Chain(c, rpc[c], post, enc, dec, multi)
            calls, want = [], {}
            for i in L:
                a = plat[i][c].lower()
                A = want[i] = list(dict.fromkeys([x for x, _ in H["t"][i]["top"]] + list(st["w"].get(i, {})) + [x for F in st["fix"].get(i, []) for x in F[1]]))
                calls += [(a, "18160ddd"), (a, "313ce567"), *((a, bal(x)) for x in [*sorted(HD.BURN), *A])]
            R, k, nb = q.many(calls), 0, len(HD.BURN)
            for i in L:
                A = want[i]
                r = R[k:k + 2 + nb + len(A)]
                k += len(r)
                if not r[0] or r[1] is None or None in r:  # thiếu dù chỉ một ví thì tổng sai, để lần sau
                    continue
                live[i], unit[i], N[i] = r[0] - sum(r[2:2 + nb]), r[1], dict(zip(A, r[2 + nb:]))
                src = live[i] + (0 if any(x == ZERO for x, _ in H["t"][i]["top"]) else r[2 + sorted(HD.BURN).index(ZERO)])
                for x, s in H["t"][i]["top"]:              # đối chiếu với số của Ethplorer, Binplorer (họ không trừ phần nằm ở địa chỉ 0)
                    v = N[i][x] / src * 100
                    chk["n"] += 1
                    if abs(v - s) > max(.001, s * .01):
                        chk["bad"] += 1
                        if abs(v - s) > chk["max"]:
                            chk["max"], chk["who"] = round(abs(v - s), 3), [i, x, round(s, 3), round(v, 3)]
        except Exception as e:
            err.append(f"{c}: {type(e).__name__} {str(e)[:60]}")
            Q.pop(c, None)
    pct = lambda i, v: v / live[i] * 100
    SJ = json.loads((HD.ROOT / "soi.json").read_text("utf-8"))   # coin được soi kỹ: ví nào của dự án, ví nào nhiều khả năng của sàn
    BI = {i: biet(c) for i, c in SJ.items()}
    K = {i: {a: BI.get(i, {}).get(a) or HD.kind(a, own, {"fund": J["quy"], "other": J["hd"]}, H["code"].get(H["t"][i]["c"], {}), many) for a in N[i]} for i in N}

    # 2. Chọn ví để dựng lịch sử, rồi đọc lệnh trong hạn mức còn lại của giờ này
    track = {}
    for i in N:
        L = sorted((a for a in N[i] if K[i][a][0] in ("lon", "quy")), key=lambda a: -N[i][a])
        w = st["w"].setdefault(i, {})
        track[i] = [a for a in L if a in w] + [a for a in L[:TRACK] if a not in w and pct(i, N[i][a]) >= LEAST]
    B = {i: {a: d for a, d in x.items() if today - d < 7} for i, x in st["bad"].items()}
    st["bad"] = B
    # Coin có cá voi nạp rút, hoặc có ví rút đều khỏi sàn từ 1 triệu USD, được xem trước như coin lớn gấp ba
    warm = {b[0] for b in flow.get("buyers", []) if not b[3] and b[2] >= 1e6} | set(st["whale"])
    todo, enough = [], {}
    for i in N:                                            # cần đọc mấy ví đầu để phủ 70% phần hàng đang theo dõi
        s, k, tot = 0, 0, sum(N[i][a] for a in track[i])
        L = sorted(track[i], key=lambda a: -N[i][a])
        while k < len(L) and s < .7 * tot:
            s, k = s + N[i][L[k]], k + 1
        enough[i] = set(L[:k])
    lack = lambda i: sum(a not in st["w"][i] for a in enough[i])
    for r, i in enumerate(sorted(N, key=lambda i: lack(i) / (T[i]["mc"] * (3 if i in warm else 1)) ** .25)):   # coin lớn, coin gần xong làm trước
        for j, a in enumerate(track[i]):
            w = st["w"][i].get(a)
            if a in B.get(i, {}):
                continue
            if w is None:
                todo.append(((1 if a in enough[i] else 2, r, j), i, a))
            elif abs(N[i][a] - w["b"]) > TINY * live[i]:   # mỗi ngày đọc bù một lần, để biết đúng ngày nào đổi
                if w["t"] // DAY < today or abs(pct(i, N[i][a] - w["b"])) >= MOVE:
                    todo.append(((0, -abs(pct(i, N[i][a] - w["b"])), 0), i, a))
            elif w["b"] == N[i][a] and w["e"]:
                todo.append(((1.5 if a in enough[i] else 3, r, j), i, a))
    hits = [x for x in [*H.get("hits", []), *st.get("hits", [])] if x > now - 3600]
    room = max(0, min(RUN, HOURLY - len(hits)))
    todo = sorted(todo)
    fresh = [x for x in todo if x[0][0] == 0]
    todo = (fresh[:room // 2] + [x for x in todo if x[0][0]] + fresh[room // 2:])[:room]
    HD.HITS.clear()
    raw, why, miss = [], [], Counter()

    def side(c):
        t0 = time.time()
        for _, i, a in todo:
            if H["t"][i]["c"] != c or c not in Q or miss[c] >= 3:
                continue
            if time.time() - t0 > SPAN:
                break
            w = st["w"][i].get(a)
            older = bool(w) and w["b"] == N[i][a]
            w = w if w else {}
            try:
                days = sync(w, c, a, plat[i][c].lower(), N[i][a], Q[c].ts, today)
            except Exception as e:
                miss[c] += 1
                why.append(str(getattr(e, "code", type(e).__name__)))
                time.sleep(HD.STEP)
                continue
            if days is None:                               # không khớp: bỏ sổ cũ, tuần sau thử lại từ đầu
                st["w"][i].pop(a, None)
                B.setdefault(i, {})[a] = today
            else:
                raw.append((i, a, w, days, older))
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(side, HD.API))
    st["hits"] = [*[x for x in st.get("hits", []) if x > now - 3600], *HD.HITS]
    HD.HITS.clear()
    for c, q in Q.items():                                 # bên gửi là hợp đồng, bể DEX hay ví riêng
        A = {x for i, _, _, days, _ in raw if H["t"][i]["c"] == c for _, src in days.values() for x in src}
        try:
            C[c] |= q.code([a for a in A if a not in own and a not in C[c] and a != ZERO])
        except Exception as e:
            err.append(f"mã {c}: {type(e).__name__}")
    for i, a, w, days, older in raw:
        merge(w, days, groups(own, name, C[H["t"][i]["c"]], set(track[i])), older)
        trim(w, today)
        st["w"][i][a] = w

    # 3. Trên sàn theo ngày, nhóm ví chốt cứng, dấu cá, rồi ghép lại
    ex_days(st, H, N, live, unit, K, sent, plat, Q, cache, today, err)
    whales(st, cache, T, plat, H, flow, Q.get("ethereum"), now, err, own)
    try:
        flows = day_flows(json.loads((cache / "exflow.json").read_text("utf-8")), today)
    except Exception:
        flows = {}
    for i, x in flows.items():
        st["xn"].setdefault(i, {}).update({str(d): v for d, v in x.items()})
    def mine(i):                                           # ví được cộng vào nhóm hạng: không phải ví sàn, không phải hợp đồng
        c = H["t"][i]["c"]

        def f(A):
            code = {**H["code"].get(c, {}), **C.setdefault(c, {})}
            if new := [a for a in A if a not in code]:
                got = Q[c].code(new)
                C[c].update(got)
                code.update(got)
            return {a for a in A if HD.kind(a, own, {"fund": J["quy"], "other": J["hd"]}, code, many)[0] not in ("san", "hd")}
        return f
    try:
        D, QC = RK.update({i: {"c": H["t"][i]["c"], "a": plat[i][H["t"][i]["c"]].lower(), "mine": mine(i),
                           "w": [x for x, _ in H["t"][i]["top"]] + H["t"][i].get("more", []) + list(N[i])} for i in sorted(N, key=lambda i: -T[i]["mc"])},
                      enc, dec, multi, cache, say)
        if CH.LIVE:                                        # BNB Chain: số dư tự ghi mỗi ngày
            CH.LIVE.fill({i: {"c": H["t"][i]["c"], "mine": mine(i)} for i in N}, D, QC, say)
    except Exception as e:
        D, QC = {}, {}
        err.append(f"nhóm hạng: {type(e).__name__} {str(e)[:60]}")
    SO = {}
    for i, c in SJ.items():   # coin được soi kỹ
        if i in N and H["t"][i]["c"] == "ethereum":
            try:
                he, rk = 10 ** unit[i], json.loads((cache / "rank.json").read_text("utf-8"))
                node = RK.Node(RK.NODE["ethereum"])
                a0 = plat[i]["ethereum"].lower()

                def doc(A, d):                             # số dư cuối ngày d
                    R = []
                    for k in range(0, len(A), RK.SIZE):
                        R += dec(node.ask("eth_call", [{"to": multi, "data": enc([(a0, bal(a)) for a in A[k:k + RK.SIZE]])}, hex(rk["b"]["ethereum"][str(d)])]))
                    if None in R:
                        raise SO_.Het("số dư thiếu")
                    return [v / he for v in R]

                def lenh(d, het):                          # mọi lệnh chuyển trong ngày d; hôm nay thì tới khối mới nhất
                    B = rk["b"]["ethereum"]
                    b0, t0 = B[str(d - 1)] + 1, d * DAY
                    if str(d) in B:
                        return SO_.doc_lenh(node, a0, b0, B[str(d)], t0, t0 + DAY, he, het)
                    b1 = min(int(node.ask("eth_blockNumber", []), 16) - 5, b0 + int((time.time() - t0) / 12))
                    return SO_.doc_lenh(node, a0, b0, b1, t0, t0 + (b1 - b0 + 1) * 12, he, het)

                def loai(a):
                    code = {**H["code"].get("ethereum", {}), **C["ethereum"]}
                    if a not in code and a not in own:
                        code.update(new := Q["ethereum"].code([a]))
                        C["ethereum"].update(new)
                    return "san" if a in own else "dex" if a in DEX or DEX_NAME.match(name.get(a, "")) or code.get(a) == 2 else "hop" if code.get(a, 1) else "vi"
                if x := SO_.chay(i, c, cache, rk["t"][i]["w"], own, mine(i), loai, live[i] / he, doc, lenh, say, now):
                    SO[i] = x
                    if T[i].get("circ"):                   # hai nguồn độc lập: kho dự án trên chuỗi và lượng chưa lưu hành theo CoinGecko
                        cl = x["sup"] * (1 - T[i]["circ"] / 100) - x["ai"]["khoa"][0]
                        say(f"  soi {i}: lượng chưa lưu hành lệch kho dự án {cl / 1e6:+.2f} triệu" + (", CẦN XEM LẠI danh sách kho" if abs(cl) > .002 * x["sup"] else ""))
            except Exception as e:
                err.append(f"soi {i}: {type(e).__name__} {str(e)[:60]}")
    (out_dir / "gom").mkdir(exist_ok=True)
    out, days, clus, RG = {}, {}, [], {}
    for i in T:                                            # mỗi coin một tệp riêng cho biểu đồ theo ngày, chỉ tải khi mở coin đó
        X = st["xn"][i] = {d: v for d, v in st["xn"].get(i, {}).items() if int(d) > today - HIST}
        if i in N and H["t"][i]["c"] != "ethereum":        # chain khác chỉ có số dư ví sàn theo ngày: lấy chênh lệch hai ngày liền nhau
            E = {int(d): v for d, v in st["ex"].get(i, {}).items()}
            X |= {str(d): (E[d - 1] - v) / 100 * live[i] / 10 ** unit[i] for d, v in E.items() if d < today and d > st["exi"].get(i, 0) and E.get(d - 1) and abs(v / E[d - 1] - 1) <= JUMP}
        x = chart(track[i], st["w"].get(i, {}), N[i], K[i], live[i], unit[i], today) if i in N else {}
        if i in N and (r := RK.chart(D.get(i, {}), N[i], K[i], live[i], unit[i], today, 5 if H["t"][i]["c"] == "ethereum" else CH.LEAST)):
            x["r"] = r | ({} if H["t"][i]["c"] == "ethereum" else {"sn": 1})
            RG[i] = x["r"]
            q, m = QC.get(i, ({}, None))
            if (q := RK.packs(q, unit[i])):
                x["r"]["q"] = q
                clus += [[i, d, *y] for d, L in q if d >= today - 30 for y in L]
            if m and m.get("w"):
                x["r"]["m"] = RK.moved(m, unit[i])
                if i in SO:                                # mấy giờ đầu ngày phần soi kỹ chưa tới hôm qua: giữ bảng trước cho khớp
                    giu = st.setdefault("mdv", {})
                    if doi_vi(x["r"]["m"], SO[i]):
                        giu[i] = x["r"]["m"]
                    x["r"]["m"] = giu.get(i, x["r"]["m"])
        elif i in N and CH.LIVE and CH.LIVE.st.get(i, {}).get("D"):   # BNB Chain đang ghi, chưa đủ ngày để vẽ
            o = CH.LIVE.st[i]
            x["r"] = {"w": [min(o["D"]) + 1, min(1000, len(o["w"]))]}
        if i in SO:
            x["s"] = {k: v for k, v in SO[i].items() if k not in ("G", "S7", "dv", "mk", "tong")}
        if X:
            x["x"] = sorted([int(d), sig6(v)] for d, v in X.items())
        else:
            st["xn"].pop(i, None)
        if x:
            (out_dir / "gom" / (i + ".json")).write_text(json.dumps(x, separators=(",", ":"), allow_nan=False), "utf-8")
            days[i] = [sum(v is not None for v in x["g"][0]["n"]) if "g" in x else 0, len(X),
                       sum(abs(v or 0) * 10 ** unit[i] > TINY * live[i] for v in x["g"][0]["n"][-90:]) if "g" in x else 0,
                       sum(v is not None for v in x["r"]["g"][0]["n"]) if "g" in x.get("r", {}) else 0]   # số ngày có đủ số, số ngày có nạp rút, số ngày ví lớn có đổi, số ngày có nhóm hạng
    for i in N:
        F = st["fix"].setdefault(i, [])
        if not F or today - F[-1][0] >= 7:                 # mỗi tuần chốt một nhóm ví, sau đó dù bán hết vẫn đo tiếp
            F.append([today, {a: str(v) for a, v in N[i].items() if K[i][a][0] == "lon" and pct(i, v) >= LEAST}])
        st["fix"][i] = [[d, {a: v for a, v in A.items() if a not in BI.get(i, {})}] for d, A in F if d >= today - WIN[-1] - 7]
        out[i] = coin(i, T[i], H["t"][i], N[i], K[i], live[i], unit[i], st, track[i], today, now, price(i), flow.get("wal", {}), {a: n for a, (_, n) in BI.get(i, {}).items()} | SJ.get(i, {}).get("ten", {}))
        if i in SO and i in RG and "w" in out[i]:
            SO_.ghep(RG[i], SO[i], out[i], live[i] / 10 ** unit[i], lambda p, i=i: round(p / 100 * live[i] / 10 ** unit[i] * T[i]["p"]), verdict)
            p = out_dir / "gom" / (i + ".json")
            p.write_text(json.dumps({**json.loads(p.read_text("utf-8")), "r": RG[i]}, separators=(",", ":"), allow_nan=False), "utf-8")
    for i in list(st["w"]):
        if i not in T:
            for k in ("w", "ex", "whale", "fix", "bad", "xn", "exw", "exi"):
                st.get(k, {}).pop(i, None)
    # Coin có lệnh cá voi nhưng chưa có danh sách ví: vẫn đưa dấu cá ra
    for i in st["whale"]:
        if i in T and i not in out and (x := fishes(st, i, now)):
            out[i] = x
    keep = {**st, "w": {i: {a: {**w, "b": str(w["b"]), "e": w["e"] and [w["e"][0], str(w["e"][1])]} for a, w in x.items()} for i, x in st["w"].items()}}
    f.write_text(json.dumps(keep, separators=(",", ":")), "utf-8")
    full = [x for x in out.values() if "g" in x]
    data = {"built": round(time.time() * 1000), "day": today, "chk": {**chk, "at": {c: [int(q.block, 16), q.ts] for c, q in Q.items()}}, "min": MOVE, "h": days,
            "wins": [n for n in WIN if any(str(n) in x["w"] for x in full)], "t": out,
            "cl": sorted(clus, key=lambda x: -abs(x[3] * (T[x[0]].get("p") or 0)))[:120]}
    tmp = out_dir / "gom.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8")
    tmp.replace(out_dir / "gom.json")
    try:                                                   # trang Người nắm giữ dùng đúng cách chia này, để hai nơi không ra hai số
        p = out_dir / "holders.json"
        X = json.loads(p.read_text("utf-8"))
        for i, x in out.items():
            if "g" in x and i in X["t"]:
                X["t"][i]["g"] = {k: round(x["g"][k], 2) for k in X["t"][i]["g"]}
        p.write_text(json.dumps(X, ensure_ascii=False, separators=(",", ":")), "utf-8")
    except Exception as e:
        say(f"  bóng gom hàng: chưa ghép được vào holders.json, {type(e).__name__}")
    n = Counter((x["w"].get("30") or x["w"].get("7") or {}).get("st") for x in full)
    say(f"  bóng gom hàng: {len(full)} coin, đọc thêm {len(raw)}/{len(todo)} ví, {sum(map(len, st['w'].values()))} ví có lịch sử, "
        f"{n['gom']} gom, {n['xa']} xả, {n['trai']} trái nhau; {chk['bad']}/{chk['n']} ví lệch nguồn" + "".join("; " + x for x in [*err, *why[:3]]))
    return {"n": len(full)}


def moc_san(st, nhan, today):
    """Danh sách ví sàn có nhãn vừa thêm hay bớt ví đáng kể thì các ngày trước thiếu ví đó: ghi mốc để không so qua mốc.

    nhan: {coin: {ví: % nguồn cung}}. Lần đầu chạy chưa biết hôm trước gồm ví nào nên coi như danh sách vừa đổi."""
    cu, moc = st.setdefault("exw", {}), st.setdefault("exi", {})
    for i, x in nhan.items():
        y = cu.get(i) or {}
        if sum(v for a, v in x.items() if a not in y) + sum(v for a, v in y.items() if a not in x) >= MOVE:
            moc[i] = today
        cu[i] = {a: round(v, 4) for a, v in x.items()}


def ex_days(st, H, N, live, unit, K, sent, plat, Q, cache, today, err):
    """Phần nguồn cung nằm trên mọi ví sàn đã biết, mỗi ngày một số."""
    try:
        X = json.loads((cache / "exflow.json").read_text("utf-8"))["days"]
    except Exception:
        X = {}
    D = {day_no(d): v for d, v in X.items()}
    nhan = {i: {a: v / live[i] * 100 for a, v in N[i].items() if K[i][a][0] == "san" and a not in sent} for i in N}   # ví sàn chỉ có nhãn
    for i in N:                                            # Ethereum: sổ nạp rút đã đọc đủ mọi ví sàn, không cộng thêm ví có nhãn
        if H["t"][i]["c"] == "ethereum":
            nhan[i] = {}
            if i in st.get("exw", {}):                     # lần đầu chuyển sang một danh sách: lấy lại các ngày cũ từ sổ đã bù
                st["exw"].pop(i)
                st.get("exi", {}).pop(i, None)
                st["ex"][i] = {}
    more = {i: sum(x.values()) for i, x in nhan.items()}
    moc_san(st, {i: x for i, x in nhan.items() if H["t"][i]["c"] != "ethereum"}, today)
    for i in N:
        E = st["ex"].setdefault(i, {})
        if H["t"][i]["c"] == "ethereum":
            for d, v in D.items():
                if i in v and (d == today or more[i] < .001 and str(d) not in E):
                    E[str(d)] = round(v[i] * 10 ** unit[i] / live[i] * 100 + more[i], 5)
    q, L = Q.get("binance-smart-chain"), [i for i in N if H["t"][i]["c"] == "binance-smart-chain"]
    if q and L:
        A = sorted(sent)
        try:
            R = q.many([(plat[i][q.c].lower(), bal(a)) for i in L for a in A])
            for j, i in enumerate(L):
                v = R[j * len(A):(j + 1) * len(A)]
                if None not in v:
                    st["ex"][i][str(today)] = round(sum(v) / live[i] * 100 + more[i], 5)
        except Exception as e:
            err.append(f"ví sàn BNB Chain: {type(e).__name__}")
    for i, E in st["ex"].items():
        st["ex"][i] = {d: v for d, v in E.items() if int(d) > today - HIST}


def biet(c):
    """Ví đã biết chủ của một coin trong soi.json -> {ví: (loại, tên)}. Các ví này không phải cá voi."""
    return {**{a: ("nhieu", f"Nhiều khả năng của {c['san_lon']}") for a in c["nghi"]}, **{a: ("hd", "Đang stake") for a in c["stake"]},
            **{a: ("hd", "Quỹ và ví dự án") for a in c["da"]}, **{a: ("hd", "Dự án khóa") for a in c["khoa"]}}


def doi_vi(m, s):
    """Tách phần không phải mua bán khỏi bảng ví thay đổi: mỗi dòng thêm [lượng dời ví hoặc nhận từ kho dự án, 1 nếu chủ yếu là hàng mở khóa],
    tổng hai bên chỉ còn phần mua bán, tính trên mọi ví. s["tong"]: {số ngày: [thêm, bớt, số ví thêm, số ví bớt]}, s["dv"], s["mk"]: {số ngày: {ví: lượng}}"""
    if m["d"] != s["d"] or any(n not in s.get("tong", {}) for n in m["w"]):
        return False
    for n, w in m["w"].items():
        for r in w["r"]:
            mk = s.get("mk", {}).get(n, {}).get(r[0], 0)
            x = s["dv"][n].get(r[0], 0) + mk
            r.append(float(f"{max(-abs(r[1]), min(abs(r[1]), x)) if x * r[1] > 0 else 0:.5g}"))
            r.append(int(r[1] > 0 and mk > 0 and mk > x / 2))
        u, v, w["n"][0], w["n"][1] = s["tong"][n]
        w["s"], w["dv"] = [u, v], 1
    return True


def sach(x, own):
    """Dọn sổ cá voi của một coin: mỗi giao dịch một lần, bỏ ví nay đã biết là của sàn. x: {ngày: [[giây, chiều, usd, sàn, ví, tx, …]]}"""
    t0 = {}
    for L in x.values():
        for r in L:
            k = r[5], r[1], r[4]
            t0[k] = min(t0.get(k, r[0]), r[0])
    return {d: [r for r in L if r[4] not in own and r[0] == t0[r[5], r[1], r[4]]] for d, L in x.items()}


def whales(st, cache, T, plat, H, flow, q, now, err, own=()):
    """Sổ lệnh nạp rút của cá voi, giữ 180 ngày. Mỗi dòng: [giây, 1 nạp/0 rút, usd, sàn, ví, tx, cỡ, số dư đo được]."""
    try:
        rows = json.loads((cache / "exflow.json").read_text("utf-8"))["whales"]
    except Exception:
        rows = []
    rows = [r + ["", ""][:max(0, 9 - len(r))] for r in {(r[6], r[1], r[2], r[5], r[3]): r for r in W.mot_lan([*rows, *flow.get("whales", [])])}.values()]
    if own and st.get("ca") != SB.chu_ky(own):             # vừa đổi danh sách ví sàn: thêm một lần các lệnh lớn trước đó của ví mới
        st["ca"] = SB.chu_ky(own)
        co = {r[6] for r in rows}
        rows += [r for r in SB.ca() if r[6] not in co]
    st["whale"] = {i: sach(x, own) for i, x in st["whale"].items()}
    wal, M = flow.get("wal", {}), st["meas"]
    who = lambda r: (r[7] or r[5]).lower()
    ok = [r for r in rows if r[1] in T and r[6] and not r[8] and (not r[2] or r[7])]
    for a, p in wal.items():
        M[a] = [p["b"], round(now), 1 if p.get("c") or p.get("mm") or p.get("ho") or p.get("k") == "other" else 0]
    need = [a for a in dict.fromkeys(map(who, ok)) if a not in wal and now - M.get(a, [0, 0])[1] > 5 * DAY]
    sup = H.get("sup", {}).get("ethereum", {})
    if need and q:
        # Đo trên 150 token lớn nhất cộng ETH và stablecoin. Token nhỏ bị bỏ qua nên số đo chỉ có thể thấp hơn thật
        held = {r[1] for r in ok}
        L = [i for i in sorted(T, key=lambda i: -T[i]["mc"]) if i in sup and (plat.get(i) or {}).get("ethereum")]
        L = list(dict.fromkeys(L[:150] + [i for i in L if i in held]))
        coins = [(plat[i]["ethereum"].lower(), 10 ** sup[i][1], T[i]["p"]) for i in L] + \
                [("0xdac17f958d2ee523a2206206994597c13d831ec7", 1e6, 1), ("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", 1e6, 1)]
        eth, k = T.get("ethereum", {}).get("p", 0), len(coins)
        try:
            for n in range(0, len(need), 60):
                P = need[n:n + 60]
                R = q.many([(t, bal(a)) for a in P for t, _, _ in coins] + [(q.multi, "4d2301cc" + "0" * 24 + a[2:]) for a in P])
                code = q.code(P)
                for j, a in enumerate(P):
                    usd = sum((x or 0) / u * p for x, (_, u, p) in zip(R[j * k:(j + 1) * k], coins)) + (R[len(P) * k + j] or 0) / 1e18 * eth
                    M[a] = [round(usd), round(now), 1 if code.get(a, 1) else 0]
        except Exception as e:
            err.append(f"đo ví: {type(e).__name__} {str(e)[:60]}")
    tops = {(i, a.lower()): v for i, h in H["t"].items() if h.get("c") == "ethereum" for a, v in h.get("top", [])}
    for r in ok:
        a = who(r)
        if a not in M:
            continue
        b, _, tag = M[a]
        u, p = sup.get(r[1]), T[r[1]]["p"]
        n = int(u[0]) / 10 ** u[1] * p if u else 0         # trị giá cả nguồn cung
        s = max(r[3] / n if now - r[0] < DAY else 0, tops.get((r[1], a), 0) / 100) if n else 0
        z = fish(r, b, tag) or own_fish(r, tag, s, s * n)
        L = st["whale"].setdefault(r[1], {}).setdefault(str(r[0] // DAY), [])
        if z and a not in own and not any(x[5] == r[6] and x[1] == r[2] and x[4] == a and (x[2] == r[3] or x[0] != r[0]) for d in (-1, 0, 1) for x in st["whale"][r[1]].get(str(r[0] // DAY + d), [])):
            L.append([r[0], r[2], r[3], r[4], a, r[6], z, max(b, r[3] if r[2] else 0)])
    for i, x in list(st["whale"].items()):
        st["whale"][i] = {d: L for d, L in x.items() if L and int(d) > now // DAY - HIST}
        if not st["whale"][i]:
            st["whale"].pop(i)
    st["meas"] = {a: m for a, m in M.items() if now - m[1] < 10 * DAY}


def fishes(st, i, now):
    """Phần cá voi của một coin: tóm tắt 24 giờ, từng ngày, và các lệnh gần nhất."""
    x = st["whale"].get(i, {})
    L = sorted((r for d in x.values() for r in d), key=lambda r: -r[0])
    if not L:
        return {}
    days = {int(d): [*(sum(r[2] for r in v if r[1] == k) for k in (0, 1)), *(max((r[6] for r in v if r[1] == k), default=0) for k in (0, 1))] for d, v in x.items()}
    top = sorted(L[:12] + sorted(L[12:], key=lambda r: -r[2])[:12], key=lambda r: -r[0])
    return {"f": day_sum(L, now), "fd": [[d, *v] for d, v in sorted(days.items())], "fx": top, "fn": len(L)}


def sig6(v):
    return float(f"{v:.6g}")


def chart(track, W_, now_, kinds, live, unit, today):
    """Dữ liệu biểu đồ theo ngày của một coin: từng nhóm ví đổi bao nhiêu coin mỗi ngày.

    {"d0": ngày đầu, "a": [ví], "t": [[số thứ tự ví góp nhiều nhất, ví đó đổi]], "g": [{"k": [hạng từ, hạng tới] hoặc "all", "quy", "n": ròng, "o": phần không phải mua}]}"""
    big = sorted((a for a in track if kinds[a][0] == "lon"), key=lambda a: -now_[a])
    G = [("all", big), *(([k + 1, min(k + n, len(big))], big[k:k + n]) for k, n in ((0, 5), (5, 5), (10, 10), (20, 80)) if big[k:k + n]),
         ("quy", [a for a in track if kinds[a][0] == "quy"])]
    R = [(k, daily(A, W_, now_, today, HIST, TINY * live)) for k, A in G if A]
    if not R or R[0][0] != "all" or not any(d < today for d in R[0][1]):
        return {}
    base = [a for a in big if a in W_]
    if len(base) < FEW or sum(now_[a] for a in base) < THIN / 100 * live:
        return {}
    d0, u = min(R[0][1]), 10 ** unit
    D, seen = range(d0, today + 1), []

    def who(x):
        if not x or not x[2]:
            return None
        if x[2] not in seen:
            seen.append(x[2])
        return [seen.index(x[2]), sig6(x[3] / u)]
    get = lambda x, d, k: sig6(x[d][k] / u) if d in x else None
    t = [who(R[0][1].get(d)) for d in D]
    return {"d0": d0, "a": seen, "t": t, "g": [{"k": k, "c": [sum(a in W_ for a in A), round(sum(now_[a] for a in A if a in W_) / live * 100, 2)], "n": [get(x, d, 0) for d in D], "o": [get(x, d, 1) for d in D]} for (k, x), A in zip(R, [A for _, A in G if A])]}


def coin(i, t, h, now_, kinds, live, unit, st, track, today, now, price, wal, bi=None):
    """Mọi con số của một coin để trang vẽ. now_: {ví: số dư thô trên chain}."""
    pct, W_ = lambda v: v / live * 100, st["w"].get(i, {})
    share = defaultdict(float)
    for a, _ in h["top"]:
        share[kinds[a][0]] += pct(now_[a])
    circ = min(100, t["mc"] / t["p"] / (live / 10 ** unit) * 100)
    E = {int(d): v for d, v in st["ex"].get(i, {}).items()}
    e0 = max(st.get("ex0", 0), st.get("exi", {}).get(i, 0))
    g, fl = split(share, next((E[d] for d in (today, today - 1, today - 2) if d in E), None), circ)
    usd = lambda p: round(p / 100 * live / 10 ** unit * t["p"])
    o = {"c": h["c"], "at": round(h["t"] * 1000), "sup": live / 10 ** unit, "g": g and {k: round(v, 3) for k, v in g.items()}, "fl": fl and round(fl, 2), "w": {}, **fishes(st, i, now)}
    if not g:
        o.pop("g")
        return {k: v for k, v in o.items() if k in ("c", "at", "f", "fd", "fx", "fn")}
    big = [a for a in track if kinds[a][0] == "lon"]
    o["t10"] = round(pct(sum(sorted((v for a, v in now_.items() if kinds[a][0] in ("lon", "nhieu", "quy")), reverse=True)[:10])), 2)
    held = sum(now_[a] for a in big)
    base = 0
    for n in WIN:
        R = {a: window(W_[a], now_[a], today, n) for a in big if a in W_}
        R = {a: r for a, r in R.items() if r}
        cov = sum(now_[a] for a in R) / held if held else 0
        hs = pct(sum(now_[a] for a in R))
        if len(R) < FEW or hs < THIN or cov < COVER:
            continue
        base, G = n, sum(r[1] for r in R.values())
        ex, en = on_exchange(E, today, n, e0)
        m = pct(G)
        o["w"][str(n)] = {"st": verdict(m, ex), "g": round(m, 4), "d": round(pct(sum(r[0] for r in R.values())), 4), "usd": usd(m),
                          "fl": round(m / (fl + max(m, 0)) * 100, 2) if fl else None, "ex": ex if ex is None else round(ex, 4), "en": en,
                          "n": len(R), "hs": round(hs, 2), "cov": round(cov * 100), "src": [round(pct(sum(r[k] for r in R.values())), 4) for k in range(2, 6)],
                          "up": sum(pct(r[1]) >= .001 for r in R.values()), "dn": sum(pct(r[1]) <= -.001 for r in R.values())}
    F = [x for x in st["fix"].get(i, []) if x[0] < today]
    o["fix"] = [[today - d, len(A), round(pct(sum(now_.get(a, 0) for a in A) - sum(map(int, A.values()))), 4)] for d, A in F]
    # Ngày bắt đầu và đường theo ngày, chỉ cộng những ví biết đủ lịch sử trong cả khung
    if base:
        L = [a for a in big if a in W_ and W_[a]["c"] <= today - base]
        D = list(range(today - base, today))
        line = [sum(at(W_[a]["d"], d, W_[a]["c"]) for a in L) for d in D] + [sum(now_[a] for a in L)]
        o["ln"] = [D[0], [round(pct(v), 4) for v in line], [round(E[d], 4) if d in E and d >= e0 else None for d in [*D, today]], len(L)]
        up = o["w"][str(base)]["g"] >= 0
        s0 = started({d: [v] for d, v in zip([*D, today], line)}, D[0], line[-1], up)
        o["s0"] = s0
    R = []
    for a in track + sorted((a for a in now_ if kinds[a][0] == "nhieu"), key=lambda a: -now_[a])[:6]:
        w, v = W_.get(a), now_[a]
        if not v and not w or a in st["bad"].get(i, {}) and pct(v) < LEAST:
            continue
        x = [window(w, v, today, n) for n in WIN] if w else [None] * 3
        b = max(wal.get(a, {}).get("b") or 0, st["meas"].get(a, [0])[0], usd(pct(v)))
        last = next((r for r in x[::-1] if r), None)
        up = bool(last) and last[1] > 0
        s = started(w["d"] | ({} if v == w["b"] else {today: [v]}), w["c"], v, up) if last and pct(abs(last[0])) >= .01 else None
        p = paid(w["d"], (s or 0) - 1, price) if up else None
        R.append([a, kinds[a][0], kinds[a][1], W.size(b), round(pct(v), 4), [r and [round(pct(r[0]), 4), round(pct(r[1]), 4)] for r in x], s,
                  p and float(f"{p:.4g}"), last and [round(pct(q), 4) for q in last[2:]], w["c"] if w else None])
    o["l"] = R[:28]
    if bi:                                                 # tên ví đã biết chủ, để bảng ví gọi đúng tên
        o["nh"] = {a: bi[a] for a, _ in h["top"] if a in bi}
    return o
