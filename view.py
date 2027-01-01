"""Gộp mọi nguồn thành kết luận cho từng token, và tự chấm lại các danh sách đã đưa ra.

Mỗi token có hai câu trả lời tách biệt:
  a  lướt / bắt đáy: ví lớn đang gom hay xả, giá đang ở đoạn nào
  h  giữ lâu: nội tại dự án (0–100) và tiền có đang quan tâm không
Mỗi dấu hiệu ghi kèm lý do để trang chỉ việc hiện ra. Kết quả: web/data/view.json.
"""
import calendar
import json
import os
import re
import time
import urllib.error
import urllib.request
from statistics import mean, median

import lichsu
import news as N
from verify import fair, supply_year

SITE = "https://hoang2769.github.io/radar-dong-tien/data/view_state.json"
DAY = 86400
MONEY = {"bitcoin", "litecoin", "bitcoin-cash", "monero", "zcash", "dash", "ethereum-classic"}   # đồng tiền, không phải dự án có doanh thu


def usd(x):
    a = abs(x)
    for d, n in ((1e9, "tỷ"), (1e6, "tr"), (1e3, "nghìn")):
        if a >= d:
            return f"${a / d:.{0 if a / d >= 100 else 1}f} {n}".replace(".", ",")
    return f"${a:.0f}"


def pc(x, d=0):
    return f"{x:+.{d}f}%".replace(".", ",").replace("-", "−")


def price_state(c, v):
    """Giá đang ở đoạn nào. Chỉ dùng nến ngày đã đóng."""
    c = [x for x in c if x]
    if len(c) < 60:
        return None
    w = c[-30:]
    vol = v[-len(c):]
    base = mean(vol[-67:-7]) if len(vol) >= 67 else mean(vol[:-7])
    return {"dd": round((c[-1] / max(c) - 1) * 100, 1), "pk": max(c), "rng": round((max(w) / min(w) - 1) * 100, 1),
            "lo": min(w), "hi": max(c[-21:-1]), "r7": round((c[-1] / c[-8] - 1) * 100, 1), "r30": round((c[-1] / c[-31] - 1) * 100, 1),
            "ma": c[-1] > mean(c[-50:]), "sg": round(mean(vol[-7:]) / base, 2) if base else 1.0,
            "new_lo": c[-1] <= min(c[-21:-1])}


def burst(c, v, p):
    """Bứt phá và tăng quá nhanh, chỉ từ giá và khối lượng ngày. Trả về {"bp": [mấy ngày trước, khối lượng gấp mấy]} hoặc {"du": tăng gấp mấy}.
    Đừng đuổi: từng gấp đôi trong 3 ngày, tính trong 14 ngày qua (kể cả giá đang chạy hôm nay).
    Bứt phá: 3 ngày qua có ngày đóng cửa trên đỉnh 20 ngày với khối lượng từ 3 lần trung bình 30 ngày, và giá vẫn giữ trên đỉnh đó."""
    if len(c) < 60 or len(v) != len(c) or not all(c[-60:]):
        return {}
    a, k = [*c, p], len(c)
    top = max(a[j] / a[j - 3] for j in range(k - 13, k + 1))
    if top >= 2:
        return {"du": round(top, 1)}
    for i in range(k - 1, k - 4, -1):
        base, hi = mean(v[i - 30:i]), max(c[i - 20:i])
        if base and c[i] > hi and v[i] >= 3 * base and p > hi:
            return {"bp": [k - 1 - i, round(v[i] / base, 1)]}
    return {}


def wallets(flow):
    """Cộng tiền rút trừ tiền nạp sàn của ví lớn và quỹ, theo từng token, trong khoảng 3 ngày."""
    big, fund, wal = {}, {}, flow.get("wal", {})
    for w in flow.get("whales", []):
        src, frm = (list(w[7:]) + ["", ""])[:2]
        p = {} if frm else wal.get(src or w[5], {})
        # Sàn, hợp đồng và ví nghi của sàn không phải người mua bán
        if p.get("ho") or p.get("k") == "other":
            continue
        d = fund if p.get("k") == "fund" or p.get("mm") else big if p.get("z") and not p.get("c") else None
        if d is not None:
            d[w[1]] = d.get(w[1], 0) + (-w[3] if w[2] else w[3])
    hold = {}
    for f in flow.get("funds", []):
        for i, x in f.get("d") or []:
            hold[i] = hold.get(i, 0) + x
    return big, fund, hold


def one_wallet(i, flow):
    """Một ví có chiếm quá nửa lượng nạp rút ròng 7 ngày của token không. Trả về [phần trăm, ví, 1 nếu chỉ tính trên lệnh lớn thấy được].
    Khi đó dòng tiền là việc của một người (hoặc sàn đổi ví), không phải nhiều người cùng gom."""
    f = (flow.get("t") or {}).get(i) or {}
    n, w, part = (f.get("o7") or 0) - (f.get("i7") or 0), f.get("w1"), 0
    if not w and n:                                        # chưa có tổng theo ví: cộng các lệnh lớn đang hiện trên trang
        by, part = {}, 1
        for x in flow.get("whales", []):
            if x[1] == i:
                a = (x[7] if len(x) > 7 else "") or x[5]
                by[a] = by.get(a, 0) + (-x[3] if x[2] else x[3])
        a = max(by, key=lambda a: by[a] / n, default=None)
        w = [round(by[a] / n * 100), a] if a else None
    return [w[0], w[1], part] if w and w[0] > 50 else None


def one_say(o):
    p = "trên 100%" if o[0] > 100 else f"{o[0]}%"
    return f"{'Tính trên các lệnh lớn thấy được, một' if o[2] else 'Một'} ví chiếm {p} lượng"


def btc_net(c):
    """Nạp trừ rút 7 ngày của BTC hoặc ETH, bỏ những ngày nghi là sàn đổi ví."""
    a = sorted(abs(x) for x in c["net"] if x is not None)
    lim = a[len(a) // 2] * 8
    return sum(x for x in c["net"][-7:] if x is not None and abs(x) <= lim)


def accum(t, ps, oc, w, unlock):
    """Dấu hiệu gom và xả. Trả về giai đoạn và các dấu hiệu [hướng, câu, nặng].
    Chỉ hành động của ví (và kỳ mở khóa) mới có hướng; giá vốn và stablecoin trên chain là bối cảnh, hướng 0.
    Nặng 2 là lớn so với chính token đó, 1 là nhỏ. Phải đủ 2 điểm mới gọi là gom hoặc xả."""
    i, ev, seen, net = t["id"], [], False, None
    big_for = lambda n: 2 if abs(n) >= t["mc"] * .0025 else 1
    f = (oc.get("flow") or {}).get("t", {}).get(i)
    cyc = (oc.get("cycle") or {}).get({"bitcoin": "btc", "ethereum": "eth"}.get(i, ""))
    if cyc:
        seen, n = True, btc_net(cyc)
        if abs(n) >= 2e8:
            ex = next((x for x in reversed(cyc.get("ex") or []) if x), 0) * t["p"]
            ev.append([1 if n < 0 else -1, f"{usd(n)} {'rút khỏi' if n < 0 else 'nạp lên'} sàn trong 7 ngày", 2 if ex and abs(n) >= ex * .01 else 1])
        m = next((x for x in reversed(cyc["mvrv"]) if x is not None), None)
        if m and (m < 1.1 or m > 2.4):
            ev.append([0, f"Giá {'sát hoặc dưới' if m < 1.1 else 'cao hơn nhiều so với'} giá vốn trung bình"])
    elif f and f["res"] > 1e6 and f.get("cov", 99) >= 24:     # chain khác: chưa đủ một ngày thì chưa kết luận
        seen, n, days = True, f["o7"] - f["i7"], max(1, round((f.get("cov") or oc["flow"].get("cov7") or 168) / 24))
        p = net = n / f["res"] * 100
        if abs(n) >= 25e4 and abs(p) >= 1:
            ev.append([1 if n > 0 else -1, f"{usd(n)} {'rút khỏi' if n > 0 else 'nạp lên'} sàn trong {days} ngày ({pc(-p, 1)} lượng trên sàn)", 2 if abs(p) >= 3 and big_for(n) == 2 else 1])
    one = one_wallet(i, oc.get("flow") or {}) if net and not cyc else None
    solo = one and net > 0                                 # chỉ hạ chiều gom: một ví nạp mạnh lên sàn vẫn là rủi ro thật
    if one:
        for e in ev:
            e[1] += f". {one_say(one)} này"
            e[2] = 1 if solo else e[2]
    big, fund, hold = w
    floor = max(3e5, (t.get("vol") or 0) * .005)
    # Lệnh của cá voi đã nằm trong tổng nạp rút. Tổng không nghiêng cùng phía thì lệnh đó đã bị người khác bù lại
    even = lambda n: net is not None and (net * n <= 0 or abs(net) < .3)
    way = lambda n: 0 if even(n) or solo and n > 0 else 1 if n > 0 else -1     # solo: vẫn là lệnh của ví đó, không đếm lần nữa
    tail = lambda n: ", nhưng tổng nạp rút cân bằng" if even(n) else ""
    if abs(big.get(i, 0)) >= floor:
        n = big[i]
        ev.append([way(n), f"Cá voi {'rút về ví' if n > 0 else 'nạp lên sàn'} {usd(n)}{tail(n)}", big_for(n)])
    n = fund.get(i, 0)
    if abs(n) >= floor:
        ev.append([way(n), f"Quỹ và MM {'rút về' if n > 0 else 'nạp lên sàn'} {usd(n)}{tail(n)}", big_for(n)])
    elif abs(hold.get(i, 0)) >= floor:
        n = hold[i]
        ev.append([0 if solo and n > 0 else 1 if n > 0 else -1, f"Quỹ và MM {'tăng' if n > 0 else 'giảm'} nắm giữ {usd(n)}", 1])   # có thể chỉ là chuyển ví nội bộ
    ch = next((c for c in oc.get("chains") or [] if c.get("id") == i and (i != "ethereum" or c["name"] == "Ethereum")), None)
    if ch and len(ch["st"]) > 8 and ch["st"][-1] > 3e8:
        g = (ch["st"][-1] / ch["st"][-8] - 1) * 100
        seen = True
        if abs(g) >= 3:
            ev.append([0, f"Stablecoin trên chain {pc(g, 1)} trong 7 ngày"])
    if unlock and unlock[0] <= 14 and unlock[1] >= 1:
        ev.append([-1, f"Mở khóa {unlock[1]:.1f}% lượng lưu hành trong {max(1, unlock[0])} ngày tới".replace(".", ","), 2 if unlock[1] >= 3 else 1])
    up, dn = (sum(e[2] for e in ev if e[0] == k) for k in (1, -1))
    if not ps:
        ph = "moi"
    elif not seen and not ev:
        ph = "mu"                                         # không có số liệu ví
    elif up and dn:
        ph = "tron"
    elif up == 1 or dn == 1:
        ph = "nhe"                                        # một dấu hiệu nhỏ, chưa đủ để kết luận
    elif dn:
        ph = "xa"
    elif up and ps["r7"] > 5 and (ps["sg"] >= 1.5 or t["p"] >= ps["hi"]):
        ph = "keo"
    elif up and ps["new_lo"]:
        ph = "roi"                                        # có gom nhưng giá vẫn thủng đáy
    elif up and ps["dd"] <= -30:
        ph = "gom"
    elif up:
        ph = "cao"                                        # có rút sàn nhưng giá chưa rơi, không phải vùng đáy
    else:
        ph = "im"
    return ph, ev


def evidence(t, s, ps, oc, wal, unlock, rank=None, sup=None, coh=None, known=False, mixed=False):
    """Bảng bằng chứng: bảy số liệu, mỗi số liệu tự nói 1 (nghiêng gom), 0 (đứng giữa), −1 (nghiêng xả) hoặc None (chưa có số).
    Ba nhóm khác nguồn: ví trên blockchain (vi, san, ca), lệnh trên sàn (lenh, kl), giá và nguồn cung (gia, mk).
    Chỉ kết luận khi có từ bốn số liệu, chênh từ ba, ví cùng chiều, và có ít nhất hai nhóm nguồn cùng chiều.
    Các ngưỡng đặt theo lẽ thường, chưa chứng minh báo trước giá; sổ chấm (bc, bx) đang tự kiểm."""
    i, out = t["id"], []
    add = lambda k, d, x: out.append([k, d, x])
    sign = lambda x, a: 1 if x >= a else -1 if x <= -a else 0
    # 1. Số dư ví lớn, 30 ngày
    v = [x for x in ((rank or {}).get("g") or [{}])[0].get("n", [])[-30:] if x is not None]
    if i == "bitcoin" and coh is not None:
        add("vi", 1 if coh > .6 else -1 if coh < .4 else 0, f"Điểm chung của các nhóm ví dưới 10k BTC là {coh:.2f}, mức đứng yên là 0,50".replace(".", ","))
    elif len(v) >= 20 and sup:
        n, m = sum(v), max(v, key=abs)
        one = n and m / n > .5
        q = (n - m if one else n) / sup * 100
        add("vi", sign(q, .2), f"100 ví lớn nhất {'nắm thêm' if q > 0 else 'nắm bớt'} {abs(q):.2f}% nguồn cung trong 30 ngày".replace(".", ",") + (", đã bỏ một ngày chuyển lớn bất thường" if one else ""))
    else:
        add("vi", None, "Chỉ có số coin đang stake, nên không dùng để kết luận" if mixed == "sk" else
            "Có số ví lớn nhưng chưa tách được ví sàn, nên không dùng để kết luận" if mixed else "Chưa đọc được số dư ví lớn của coin này")
    # 2. Nạp rút sàn, 7 ngày
    f = ((oc.get("flow") or {}).get("t") or {}).get(i)
    cyc = (oc.get("cycle") or {}).get({"bitcoin": "btc", "ethereum": "eth"}.get(i, ""))
    n = res = None
    if cyc:
        n, res = -btc_net(cyc), next((x for x in reversed(cyc.get("ex") or []) if x), 0) * t["p"]
    elif f and f["res"] > 1e6 and f.get("cov", 99) >= 24:
        n, res = f["o7"] - f["i7"], f["res"]
    if n is None or not res:
        n = None
        add("san", None, "Chưa đọc được nạp rút sàn của coin này")
    else:
        p, one = n / res * 100, None if cyc else one_wallet(i, oc.get("flow") or {})
        d = sign(p, 1) if abs(n) >= 25e4 else 0
        add("san", 0 if one and d > 0 else d, f"{usd(n)} {'rút khỏi' if n > 0 else 'nạp lên'} sàn trong 7 ngày, bằng {abs(p):.1f}% lượng trên sàn".replace(".", ",")
            + (". Một ví chiếm phần lớn nên không tính là gom" if one and d > 0 else ""))
    # 3. Cá voi, quỹ và MM, 3 ngày
    big, fund, _ = wal
    if n is None or cyc:
        add("ca", None, "Chưa theo dõi được cá voi của coin này")
    else:
        q, floor = big.get(i, 0) + fund.get(i, 0), max(3e5, (t.get("vol") or 0) * .005)
        if abs(q) < floor:
            add("ca", 0, "Không có lệnh cá voi hay quỹ đáng kể trong 3 ngày")
        else:
            even = n * q <= 0
            add("ca", 0 if even else sign(q, floor), f"Cá voi và quỹ {'rút về ví' if q > 0 else 'nạp lên sàn'} {usd(q)}" + (", nhưng tổng nạp rút lại ngược chiều" if even else " trong 3 ngày"))
    # 4. Lệnh mua bán chủ động, 30 ngày
    a = (t.get("sc") or {}).get("accum")
    if a is None or t.get("x"):
        add("lenh", None, "Coin không có trên Binance")
    else:
        n30, v30 = (t[k].get(30, t[k].get("30")) or 0 for k in ("n", "v"))      # lúc dựng web khóa là số, đọc lại từ tệp thì khóa là chữ
        r = n30 / v30 * 100 if v30 else 0
        add("lenh", 1 if a >= 60 and r > 0 else -1 if a <= 40 and r < 0 else 0, f"{'Mua' if r > 0 else 'Bán'} chủ động nhiều hơn {abs(r):.1f}% khối lượng trong 30 ngày".replace(".", ","))
    # 5. Khối lượng dồn vào ngày tăng hay ngày giảm
    c, w = s["c"], s["v"]
    up = sum(w[k] for k in range(-30, 0) if len(c) > 31 and c[k] and c[k - 1] and c[k] > c[k - 1])
    dn = sum(w[k] for k in range(-30, 0) if len(c) > 31 and c[k] and c[k - 1] and c[k] < c[k - 1])
    if not up or not dn:
        add("kl", None, "Chưa đủ 30 ngày khối lượng")
    else:
        r = up / dn
        add("kl", 1 if r >= 1.3 else -1 if r <= 1 / 1.3 else 0, f"Khối lượng ngày tăng bằng {r:.1f} lần ngày giảm trong 30 ngày".replace(".", ","))
    # 6. Giá
    if not ps:
        add("gia", None, "Chưa đủ 60 ngày giá")
    elif ps["new_lo"]:
        add("gia", -1, "Vừa thủng đáy 20 ngày")
    elif ps["ma"]:
        add("gia", 1, "Đứng trên giá trung bình 50 ngày")
    else:
        add("gia", 0, "Chưa thủng đáy mới, nhưng còn dưới giá trung bình 50 ngày")
    # 7. Mở khóa, 30 ngày tới
    if unlock and unlock[0] <= 30 and unlock[1] >= 1:
        add("mk", -1, f"Sắp mở khóa {unlock[1]:.1f}% lượng lưu hành trong {max(1, unlock[0])} ngày".replace(".", ","))
    elif known or (t.get("circ") or 0) >= 98:
        add("mk", 0, "Không có đợt mở khóa lớn trong 30 ngày tới")
    else:
        add("mk", None, "Chưa có lịch mở khóa của coin này")
    D = {k: d for k, d, _ in out}
    P, N, K = (sum(d == 1 for d in D.values()), sum(d == -1 for d in D.values()), sum(d is not None for d in D.values()))
    G = [[D[k] or 0 for k in g] for g in (("vi", "san", "ca"), ("lenh", "kl"), ("gia", "mk"))]
    side = lambda z: sum(sum(g) * z > 0 for g in G)
    if K < 4 or all(D[k] is None for k in ("vi", "san", "ca")):
        r = "thieu"
    elif P - N >= 3 and sum(G[0]) > 0 and side(1) >= 2:
        r = "gom"
    elif N - P >= 3 and sum(G[0]) < 0 and side(-1) >= 2:
        r = "xa"
    elif P >= 2 and N >= 2:
        r = "trai"
    else:
        r = "chua"
    return [r, P, N, K, out]


def quality(t, fund, sup, unlock, vol30, dev=None):
    """Nội tại: từng mục 1 tốt, 0 trung bình, -1 xấu, None không áp dụng hoặc thiếu số."""
    i, r, out = t["id"], fund.get(t["id"]), []
    add = lambda k, name, txt: out.append([k, name, txt])
    if i in MONEY:
        add(None, "Doanh thu", "Là đồng tiền, không xét doanh thu")
    elif not r or r["r"] < 2e4:
        add(-1, "Doanh thu", "Không ghi nhận doanh thu đáng kể")
    else:
        y, p = r["r"] * 12, t["mc"] / (r["r"] * 12)
        add(1 if r["r"] >= 1e6 else 0 if r["r"] >= 2e5 else -1, "Doanh thu", f"{usd(r['r'])} trong 30 ngày")
        if r["r0"] >= 5e4:
            g = (r["r"] / r["r0"] - 1) * 100
            if fair("tăng doanh thu", g):
                add(1 if g >= 15 else -1 if g <= -30 else 0, "Tăng trưởng", f"Doanh thu {pc(g)} so với tháng trước")
        add(1 if p <= 25 else 0 if p <= 100 else -1, "Định giá", f"Vốn hóa gấp {p:,.0f} lần doanh thu năm".replace(",", "."))
        if "hr" in r:
            q = r["hr"] * 12 / t["mc"] * 100 if t["mc"] else 0
            if fair("trả người giữ", q):
                add(1 if q >= 3 else 0, "Trả cho người giữ", f"Mua lại và chia lãi {q:.1f}% vốn hóa mỗi năm".replace(".", ",") if q >= .1 else "Chưa ghi nhận doanh thu nào về người giữ token")
    if r and r.get("tvl0", 0) > 1e7:
        g = (r["tvl"] / r["tvl0"] - 1) * 100
        if fair("tăng tiền gửi", g):
            add(1 if g >= 5 else -1 if g <= -20 else 0, *(("Giá trị qua cầu nối", f"Cầu nối đang giữ {usd(r['tvl'])}, {pc(g)} so với tháng trước") if r.get("br") else
                                                          ("Tiền gửi vào dự án", f"TVL {usd(r['tvl'])}, {pc(g)} so với tháng trước")))
    y = supply_year(sup or {})
    if y is False:                                         # nguồn trả số vô lý: không cộng, không trừ
        y = None
        add(None, "Lạm phát", "Chưa rõ, số lượng lưu hành ở nguồn nhảy bất thường")
    elif y is not None:
        done = y > 12 and (t.get("circ") or 0) >= 95
        add(1 if y <= 3 else 0 if y <= 12 or done else -1, "Lạm phát", f"Nguồn cung {pc(y, 1)} trong 1 năm" + (", nay đã lưu hành gần hết" if done else ""))
    if t.get("circ") is not None and fair("lưu hành", t["circ"]):
        add(1 if t["circ"] >= 80 else 0 if t["circ"] >= 50 else -1, "Đã lưu hành", f"{t['circ']:.0f}% tổng cung")
    if unlock and unlock[0] <= 30 and unlock[1] >= .5:
        add(-1 if unlock[1] >= 2 else 0, "Mở khóa sắp tới", f"{unlock[1]:.1f}% trong {max(1, unlock[0])} ngày".replace(".", ","))
    if r and r.get("hk"):
        add(-1, "Từng bị hack", f"{usd(r['hk'][1])}, {time.strftime('%m/%Y', time.gmtime(r['hk'][0]))}")
    if dev:
        ago = int((time.time() - dev["l"]) // DAY)
        # Kho im lặng lâu có thể chỉ vì dự án đã chuyển sang kho khác, nên không trừ điểm
        add(1 if dev["n"] >= 3 else 0 if ago <= 90 else None, "Đội ngũ lập trình", f"{dev['n']} kho mã nguồn cập nhật trong 30 ngày" if dev["n"] else f"Mã nguồn công khai đã {ago} ngày không cập nhật, có thể đã chuyển kho")
    add(1 if vol30 >= 2e7 else 0 if vol30 >= 2e6 else -1, "Thanh khoản", f"{usd(vol30)} mỗi ngày trên {t.get('x') or 'Binance'}")
    k = [x[0] for x in out if x[0] is not None]
    if len(k) < 4:
        return None, out
    q = round(sum((x + 1) / 2 for x in k) / len(k) * 100)
    # Không có doanh thu, hoặc đang pha loãng mạnh mà còn nhiều token chưa ra, thì không gọi là dự án khỏe
    dilute = y is not None and y > 30 and (t.get("circ") or 0) < 80
    return (min(q, 50) if out[0][0] == -1 or dilute else q), out


def trust(ph, ev, days, led, checks):
    """Độ tin cậy của từng kết luận: 3 cao, 2 vừa, 1 thấp.
    Nhãn ví chỉ được 'cao' khi chính danh sách đó đã chấm đủ 20 lần sau 30 ngày và có tác dụng thật."""
    a, L = None, (led.get(ph) or {}).get("30") or [0, None, None]
    if ph in ("gom", "xa", "keo", "tron", "roi", "cao", "nhe"):
        pts = sum(e[2] for e in ev if e[0])
        proven = L[0] >= 20 and L[1] is not None and (L[1] > 0) == (ph == "gom") and (L[2] >= 55 if ph == "gom" else L[2] <= 45)
        a = 1 if ph in ("nhe", "tron") or pts < 3 or days < 6 else 3 if proven else 2
    n = sum(x[0] is not None for x in checks)
    return [a, None if n < 4 else 3 if n >= 7 else 2 if n >= 5 else 1]


def attention(ps, c, b, share):
    """Tiền có đang quan tâm không: mạnh hơn Bitcoin, trên trung bình 50 ngày, thị phần khối lượng tăng."""
    if not ps or len(c) < 91 or not c[-91]:
        return None, []
    r = lambda x, n: x[-1] / x[-1 - n] - 1
    a, q = (r(c, 90) - r(b, 90)) * 100, (r(c, 30) - r(b, 30)) * 100
    L = [[1 if a > 0 else -1, "90 ngày so với Bitcoin", pc(a)], [1 if q > 0 else -1, "30 ngày so với Bitcoin", pc(q)],
         [1 if ps["ma"] else -1, "Giá so với trung bình 50 ngày", "ở trên" if ps["ma"] else "ở dưới"]]
    if share:
        L.append([1 if share > 1 else -1, "Phần khối lượng của thị trường", f"gấp {share:.1f} lần 3 tháng trước".replace(".", ",")])
    return sum(x[0] > 0 for x in L), L


def quadrant(q, m):
    if q is None or m is None:
        return "thieu"
    return ("tot" if m >= 3 else "cho") if q >= 60 else ("luot" if m >= 3 else "tranh")


def gem(t, x, nx):
    """Tám điều kiện độc lập cho token nhỏ (20–500 triệu USD). Đặt theo lẽ thường, không chỉnh theo giá quá khứ."""
    if not 2e7 <= (t["mc"] or 0) <= 5e8 or x["q"] is None:
        return None
    rev = next((c[0] for c in x["qc"] if c[1] == "Doanh thu"), 0)
    return [int(bool(k)) for k in (x["q"] >= 60, (rev or 0) > 0, (x["m"] or 0) >= 2, (t.get("circ") or 0) >= 60, not nx or nx[0] > 30 or nx[1] < 1,
                                   (t.get("vol") or 0) >= max(1e6, t["mc"] * .02), x["ph"] != "xa", (t.get("d30") or 0) < 60 and "du" not in x)]


def score(t, oc, own, raw=False):
    """Điểm gom 0–100 (50 là cân bằng), trung bình của tối đa ba phần độc lập: lệnh mua bán chủ động 30 ngày,
    tiền rút khỏi sàn 7 ngày so với vốn hóa, và phần nguồn cung ví lớn nắm thêm. Dưới hai phần thì không chấm.
    Một ví chiếm quá nửa lượng rút ròng thì phần nạp rút chỉ còn giữ tỷ lệ do các ví khác góp. raw: bỏ qua phép hạ này."""
    lin = lambda x, a: round(max(0, min(100, 50 + x / a * 50)))
    i, cyc = t["id"], (oc.get("cycle") or {}).get({"bitcoin": "btc", "ethereum": "eth"}.get(t["id"], ""))
    f, w, out = (oc.get("flow") or {}).get("t", {}).get(i), (own.get(i) or {}).get("w"), None
    if cyc:
        out = -btc_net(cyc)
    elif f and f["res"] > 1e6 and f.get("cov", 99) >= 24:
        out = f["o7"] - f["i7"]
    one = one_wallet(i, oc.get("flow") or {}) if out and out > 0 and not cyc and not raw else None
    p = [None if (t.get("sc") or {}).get("accum") is None else round(t["sc"]["accum"]), None if out is None else lin(out / t["mc"] * 100, .5),
         lin(w["d"], .5) if w and w["n"] >= 3 else None]
    if one:
        p[1] = round(50 + (p[1] - 50) * max(0, 1 - one[0] / 100))
    L = [x for x in p if x is not None]
    return [round(mean(L)), *p] if len(L) > 1 else None


def lone(t, oc, own):
    """Lý do hạ điểm gom khi một ví rút gần hết, để trang hiện ra. p: phần trăm, w: ví, big: 1 nếu chỉ tính trên lệnh lớn thấy được, old: điểm trước khi hạ."""
    a, b, one = score(t, oc, own), score(t, oc, own, True), one_wallet(t["id"], oc.get("flow") or {})
    if a and one and a[2] is not None and a[2] != b[2]:
        return {"p": one[0], "w": one[1], "big": one[2], "old": b[0], "t": one_say(one) + " rút ròng, nên điểm gom đã bị hạ"}


def sectors(radar, S):
    """Phần khối lượng của từng ngành, 7 ngày so với 30 ngày trước đó. Bỏ BTC và ETH vì át hết các token khác."""
    T = [t for t in radar["tokens"] if t["id"] in S and t["id"] not in ("bitcoin", "ethereum")]
    all7, all30 = (sum(sum(S[t["id"]]["v"][a:b]) for t in T) or 1 for a, b in ((-7, None), (-37, -7)))
    ch = lambda t, n: (S[t["id"]]["c"][-1] / S[t["id"]]["c"][-1 - n] - 1) * 100 if len(S[t["id"]]["c"]) > n and S[t["id"]]["c"][-1 - n] else None
    med = lambda L, n: median([x for x in (ch(t, n) for t in L) if x is not None] or [0])
    m7, out = med(T, 7), []
    for s in radar["sectors"]:
        L = [t for t in T if s["id"] in t["sec"]]
        if len(L) < 3:
            continue
        a, b = sum(sum(S[t["id"]]["v"][-7:]) for t in L) / all7, sum(sum(S[t["id"]]["v"][-37:-7]) for t in L) / all30
        g, r7, r30 = (a / b - 1) * 100 if b else 0, med(L, 7), med(L, 30)
        st = "nong" if g >= 15 and r30 >= 40 else "vao" if g >= 15 and r7 > max(0, m7) else "ket" if g >= 15 else "rut" if g <= -15 else "thuong"
        lead = sorted(L, key=lambda t: -(sum(S[t["id"]]["v"][-7:]) / 7 / (mean(S[t["id"]]["v"][-37:-7]) or 1e18)))
        lead = [t["id"] for t in lead if (ch(t, 7) or 0) > 0 and sum(S[t["id"]]["v"][-7:]) > 7e6][:4]
        out.append({"id": s["id"], "n": s["name"], "a": round(a * 100, 1), "g": round(g), "r7": round(r7, 1), "r30": round(r30, 1), "st": st, "lead": lead})
    return sorted(out, key=lambda x: -x["g"]), round(m7, 1)


def news(tokens, fetch, cache):
    """Tin có nhắc tên dự án ngay trên tiêu đề, 14 ngày qua. Phần tải và nhận tên coin nằm ở news.py, trang Tin tức dùng chung."""
    return N.by_coin(tokens, N.pull(fetch, cache))


def projects(tokens, get, cache, n=8):
    """Trang chủ, X, diễn đàn bỏ phiếu và đỉnh giá lịch sử. Mỗi lần chạy lấy vài token, giữ 30 ngày."""
    f = cache / "projects.json"
    st, now = json.loads(f.read_text("utf-8")) if f.exists() else {}, time.time()
    todo = sorted((t for t in tokens if now - st.get(t["id"], {}).get("t", 0) > 30 * DAY), key=lambda t: st.get(t["id"], {}).get("t", 0))[:n]
    for t in todo:
        try:
            d = get(f"https://api.coingecko.com/api/v3/coins/{t['id']}?localization=false&tickers=false&market_data=true&community_data=false&developer_data=false", 1)
        except Exception:
            break                                          # hết lượt miễn phí thì để lần sau
        L, g = d.get("links") or {}, lambda x: next((u for u in x or [] if str(u).startswith("https://")), "")
        s = re.search(r"snapshot\.(?:org|box)/#/(?:s:)?([\w.\-]+)", L.get("snapshot_url") or "")
        m = d.get("market_data") or {}
        st[t["id"]] = {"t": round(now), "w": g(L.get("homepage")), "x": re.sub(r"\W", "", L.get("twitter_screen_name") or ""),
                       "g": g((L.get("repos_url") or {}).get("github")), "sn": s.group(1) if s else "",
                       "ath": (m.get("ath") or {}).get("usd"), "ad": ((m.get("ath_date") or {}).get("usd") or "")[:10]}
        time.sleep(2.5)
    f.write_text(json.dumps(st, ensure_ascii=False), "utf-8")
    return st


def coders(proj, cache, get, n=60):
    """Đội ngũ còn làm việc không: số kho mã nguồn công khai có cập nhật trong 30 ngày, và lần cập nhật gần nhất. Giữ 7 ngày."""
    f = cache / "coders.json"
    st, now = json.loads(f.read_text("utf-8")) if f.exists() else {}, time.time()
    moved = {"solana": "anza-xyz"}                         # CoinGecko còn ghi kho cũ đã đóng
    org = {i: moved.get(i, m[1]) for i, p in proj.items() if (m := re.match(r"https://github\.com/([\w.\-]+)", p.get("g") or ""))}
    for i in sorted((i for i in org if now - st.get(i, {}).get("t", 0) > 7 * DAY or st[i].get("o") != org[i]), key=lambda i: st.get(i, {}).get("t", 0))[:n]:
        try:
            L = [r for r in get(f"https://api.github.com/users/{org[i]}/repos?sort=pushed&per_page=50") if not r.get("fork")]
        except urllib.error.HTTPError as e:
            if e.code == 404:
                st[i] = {"t": round(now), "o": org[i], "n": None}
                continue
            break
        P = [calendar.timegm(time.strptime(r["pushed_at"], "%Y-%m-%dT%H:%M:%SZ")) for r in L if r.get("pushed_at")]
        st[i] = {"t": round(now), "o": org[i], "n": sum(now - x < 30 * DAY for x in P), "l": max(P, default=0) or None}
    f.write_text(json.dumps(st), "utf-8")
    return {i: x for i, x in st.items() if i in org and x.get("n") is not None and x.get("l")}


def github(url):
    h = {"User-Agent": "radar", "Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    return json.loads(_open(urllib.request.Request(url, headers=h)))


def votes(proj, post):
    """Các cuộc bỏ phiếu của dự án trên Snapshot trong 21 ngày qua."""
    sp = {p["sn"]: i for i, p in proj.items() if p.get("sn")}
    if not sp:
        return {}
    q = ("query($s:[String],$t:Int){proposals(first:300,orderBy:\"created\",orderDirection:desc,where:{space_in:$s,created_gte:$t})"
         "{id title state end space{id}}}")
    r = post("https://hub.snapshot.org/graphql", {"query": q, "variables": {"s": list(sp), "t": int(time.time()) - 21 * DAY}})
    out = {}
    for p in r["data"]["proposals"]:
        i = sp.get(p["space"]["id"])
        if i and len(out.setdefault(i, [])) < 4:
            out[i].append([p["end"], p["title"][:160], f"https://snapshot.box/#/s:{p['space']['id']}/proposal/{p['id']}", p["state"]])
    return out


def _open(req):
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def fetch(url):
    return _open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; rss-reader)"}))


def post(url, body):
    return json.loads(_open(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})))


def state(cache):
    f = cache / "view_state.json"
    if f.exists():
        return json.loads(f.read_text("utf-8"))
    try:
        return json.loads(fetch(SITE))
    except Exception:
        return {"log": [], "from": int(time.time() // DAY)}


def build(radar, S, oc, sup, led=None, dev=None, own=None, hold=(), ranks=None, coh=None):
    """Phần tính toán thuần, không gọi mạng. S: series.json, sup: unlock.json.
    hold: coin có số liệu chưa khớp nguồn thứ hai, không đưa vào danh sách gợi ý nào."""
    W, today, fund = wallets(oc.get("flow") or {}), int(time.time() // DAY), oc.get("fund") or {}
    b = S["bitcoin"]["c"]
    tot = lambda a, z: sum(sum(s["v"][a:z]) for s in S.values()) or 1
    v30, v90, tk = tot(-30, None), tot(-120, -30), {}
    for t in radar["tokens"]:
        s = S.get(t["id"])
        if not s or not t.get("mc"):
            continue
        u = (sup.get("t") or {}).get(t["id"]) or {}
        N = sorted((d - today, a * t["p"] / t["mc"] * 100) for d, a, _ in u.get("n", []) if d >= today)
        nx = next((x for x in N if x[1] >= .5 and fair("mở khóa", x[1])), None)
        ps = price_state(s["c"], s["v"])
        old = sum(s["v"][-120:-30])
        sh = (sum(s["v"][-30:]) / v30) / (old / v90) if len(s["v"]) >= 120 and old else None
        ph, ev = accum(t, ps, oc, W, nx)
        q, checks = quality(t, fund, u, nx, mean(s["v"][-30:]), (dev or {}).get(t["id"]))
        m, ml = attention(ps, s["c"], b, sh)
        if t["id"] == "bitcoin":                          # Bitcoin là mốc so sánh, xem bằng chu kỳ
            q, m, ml = None, None, []
        x = tk[t["id"]] = {"ph": ph, "ev": ev, "q": q, "qc": checks, "m": m, "mc": ml, **burst(s["c"], s["v"], t["p"]), "qd": quadrant(q, m), "ps": ps,
                       "sp": [float(f"{x:.3g}") for x in s["c"][-91::3] if x],
                       "tr": trust(ph, ev, 7 if t["id"] in ("bitcoin", "ethereum") else (((oc.get("flow") or {}).get("t", {}).get(t["id"]) or {}).get("cov") or (oc.get("flow") or {}).get("cov7") or 0) / 24, led or {}, checks)}
        g, sp = (ranks or {}).get(t["id"]) or (None, None)
        mixed = "sk" if g and g.get("nb") and g["nb"].get("sk") else bool(g and g.get("nb") and not g["nb"]["e"])
        if mixed:         # nguồn không cho biết ví nào là ví sàn: đủ để xem, chưa đủ làm bằng chứng
            g = None
        x["bc"] = evidence(t, s, ps, oc, W, nx, g, sp or t["mc"] / t["p"], coh, bool(u), mixed)
        w = ((own or {}).get(t["id"]) or {}).get("w")
        if w and w["n"] >= 5:                              # đủ 5 ngày mới tính là ví lớn đang gom thêm
            x["vi"] = w["d"]
        if ph == "im":                                     # chưa đo được số coin ví lớn giữ thì không được nói là họ đứng yên
            f = ((oc.get("flow") or {}).get("t") or {}).get(t["id"])
            x["nw"] = 0 if w and w["n"] >= 3 or t["id"] in ("bitcoin", "ethereum") else 1 if f and f["res"] > 1e6 and f.get("cov", 99) >= 24 else 2
        if (g := score(t, oc, own or {})):
            x["dg"] = g
            if (why := lone(t, oc, own or {})):
                x["dgw"] = why
        if (g := gem(t, x, nx)):
            x["gem"] = g
    sec, m7 = sectors(radar, S)
    liq = {t["id"] for t in radar["tokens"] if (t.get("vol") or 0) >= 3e6 and t["id"] not in hold}
    for s in sec:
        s["lead"] = [i for i in s["lead"] if i not in hold]
    key = {t["id"]: t["mc"] for t in radar["tokens"]}
    pick = lambda f, k: [i for i in sorted((i for i in tk if i in liq and f(tk[i])), key=k)]
    net = lambda x: sum(e[0] * e[2] for e in x["ev"] if e[0])
    lists = {"gom": pick(lambda x: x["ph"] == "gom", lambda i: (-net(tk[i]), -key[i])),
             "xa": pick(lambda x: x["ph"] == "xa", lambda i: (net(tk[i]), -key[i])),
             "tien": pick(lambda x: x["ps"] and x["ps"]["sg"] >= 1.5 and x["ps"]["r7"] > 0 and x["ps"]["ma"], lambda i: -tk[i]["ps"]["sg"]),
             "bp": pick(lambda x: "bp" in x, lambda i: -key[i]), "du": pick(lambda x: "du" in x, lambda i: -tk[i]["du"]),
             "gem": sorted((i for i, x in tk.items() if i not in hold and x.get("gem") and x["gem"][0] and sum(x["gem"]) >= 7), key=lambda i: (-sum(tk[i]["gem"]), -tk[i]["q"])),
             "dg": pick(lambda x: x.get("dg", [0])[0] >= 65 and "dgw" not in x, lambda i: -tk[i]["dg"][0]),
             "bc": pick(lambda x: x["bc"][0] == "gom", lambda i: (tk[i]["bc"][2] - tk[i]["bc"][1], -key[i])),
             "bx": pick(lambda x: x["bc"][0] == "xa", lambda i: (tk[i]["bc"][1] - tk[i]["bc"][2], -key[i])),
             "vi": pick(lambda x: x.get("vi", 0) >= .5, lambda i: -tk[i]["vi"]),
             "tot": pick(lambda x: x["qd"] == "tot", lambda i: (-tk[i]["q"], -key[i]))}
    return {"tk": tk, "sec": sec, "m7": m7, "ls": lists | mau(radar["tokens"], tk)}


def mau(tokens, tk):
    """Coin khớp bốn mẫu có sẵn của trang Bộ lọc coin, cùng điều kiện với LMAU trong web/loc.js. Thiếu số nào thì không khớp."""
    out = {"m1": [], "m2": [], "m3": [], "m4": []}
    for t in sorted(tokens, key=lambda t: -(t["mc"] or 0)):
        x = tk.get(t["id"])
        if not x or not x.get("ps"):
            continue
        E = {k: d for k, d, _ in x["bc"][4]}
        g, vi, ps, mk = (t.get("rk") or {}).get("g") or 9, E.get("vi"), x["ps"], E.get("mk")
        sau = (t["p"] / max(t["p"], ps["pk"]) - 1) * 100 <= -30
        liq = (t.get("vol") or 0) >= 3e6
        for k, ok in (("m1", 1e8 <= (t["mc"] or 0) < 1e9 and (vi or 0) > 0 and g <= 3 and mk is not None and mk >= 0),
                      ("m2", liq and sau and not ps["new_lo"] and vi is not None and vi >= 0),
                      ("m3", (x.get("q") or 0) >= 60 and sau and (t.get("circ") or 0) >= 50),
                      ("m4", liq and ps["ma"] and (x.get("m") or 0) >= 3 and g <= 3)):
            if ok:
                out[k].append(t["id"])
    return out


def back(st, today, tk):
    """Ghi chiều của bảy bằng chứng mỗi ngày, giữ 9 ngày; b7 là bảng của đúng 7 ngày trước, để thấy mục nào vừa đổi."""
    H = st.setdefault("bh", {})
    if st.get("bhv") != 2:                                # dòng lệnh mua bán ghi trước ngày sửa lỗi luôn là 0: coi như không có số, để không báo nhầm là vừa đổi
        for h in H.values():
            for i, z in h.items():
                h[i] = z[:3] + "?" + z[4:]
        st["bhv"] = 2
    H[str(today)] = {i: "".join("?" if d is None else "0+-"[d] for _, d, _ in x["bc"][4]) for i, x in tk.items() if x.get("bc")}
    for d in [d for d in H if int(d) < today - 8]:
        del H[d]
    for i, x in tk.items():
        if (b := H.get(str(today - 7), {}).get(i)):
            x["b7"] = b


def update(radar, S, get, cache, out_dir, warn, say):
    read = lambda n: json.loads((out_dir / n).read_text("utf-8")) if (out_dir / n).exists() else {}
    oc, sup = read("onchain.json"), read("unlock.json")
    today = int(time.time() // DAY)
    st = state(cache)
    def part(name, fn):
        f = cache / f"view_{name}.json"
        try:
            r = fn()
            f.write_text(json.dumps(r, ensure_ascii=False), "utf-8")
            return r
        except Exception as e:
            warn.append(f"Tin dự án ({name}): không tải được ({type(e).__name__})")
            return json.loads(f.read_text("utf-8")) if f.exists() else {}
    try:
        so = lichsu.mo(cache)
    except Exception as e:                                 # không đọc được bản đã công bố thì thà không ghi còn hơn mở sổ khác
        so = None
        warn.append(f"Sổ tín hiệu: lượt này không ghi được ({type(e).__name__}: {e})")
    proj = part("proj", lambda: projects(radar["tokens"], get, cache))
    dev = part("dev", lambda: coders(proj, cache, github))
    G, R = read("gom.json").get("t") or {}, {}
    for t in radar["tokens"]:                              # số dư từng ngày của 100 ví lớn nhất, cùng nguồn với biểu đồ ở mục Ví
        try:
            if (r := read(f"gom/{t['id']}.json").get("r")):
                R[t["id"]] = r, (G.get(t["id"]) or {}).get("sup")
        except ValueError:
            continue
    coh = [x for x in ((read("majors.json").get("btc") or {}).get("coh") or {}).get("all") or [] if x is not None]
    V = build(radar, S, oc, sup, lichsu.led(so[1]) if so else {}, dev, read("holders.json").get("t"), set(read("verify.json").get("hold") or ()), R, coh[-1] if coh else None)
    back(st, today, V["tk"])
    if so:
        try:
            rows = lichsu.update(radar["tokens"], V["ls"], get, cache, out_dir, say, so)
        except Exception as e:
            warn.append(f"Sổ tín hiệu: lượt này không ghi được ({type(e).__name__}: {e})")
            so = None
    if not so:
        rows = lichsu.giu(cache, out_dir)
    V["led"] = lichsu.led(rows)
    txt = json.dumps(st, separators=(",", ":"))
    (cache / "view_state.json").write_text(txt, "utf-8")
    (out_dir / "view_state.json").write_text(txt, "utf-8")

    V["proj"] = proj
    V["news"] = part("news", lambda: news(radar["tokens"], fetch, cache))
    V["vote"] = part("vote", lambda: votes(V["proj"], post))
    V["at"] = int(time.time() * 1000)
    tmp = out_dir / "view.json.tmp"
    tmp.write_text(json.dumps(V, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8")
    tmp.replace(out_dir / "view.json")
    (cache / "view_last.json").write_bytes((out_dir / "view.json").read_bytes())
    say("  Kết luận: " + ", ".join(f"{k} {len(v)}" for k, v in V["ls"].items()) + f"; tin {len(V['news'])}, bỏ phiếu {len(V['vote'])}, hồ sơ {len(V['proj'])}, mã nguồn {len(dev)}")
