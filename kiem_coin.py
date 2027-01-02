"""Bài kiểm một coin trước khi coi là "chuẩn": python3 kiem_coin.py chainlink (hay tat-ca)

So số đang hiện trên web với nguồn gốc (chuỗi, Binance, CoinGecko, DefiLlama) và tìm số tự mâu thuẫn nhau. Chỉ đọc, không sửa gì.
Coin nào còn dòng HỎNG thì chưa được thêm vào soi.json trên web."""
import json
import os
import sys
import time
import urllib.request as U
from collections import defaultdict

import alerts as AL
import holders as HD
import rank as RK
import soi as SO

WEB = os.environ.get("KIEM_WEB", "https://hoang2769.github.io/radar-dong-tien/data/")
DAY = 86400


def get(u):
    for k in range(4):
        try:
            return json.load(U.urlopen(U.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40))
        except Exception as e:
            loi = e
            time.sleep(3 * (k + 1))
    raise loi


# ---------- phép tính thuần, có kiểm thử ----------

def gan(a, b, sai):
    """a và b lệch nhau không quá `sai` (phần của b)."""
    return abs(a - b) <= sai * max(abs(b), 1e-12)


def trung(fx):
    """Lệnh cá voi bị ghi hai lần: cùng giao dịch, ví và chiều mà có hai mốc giờ. fx: [[giây, chiều, usd, sàn, ví, tx, …]]"""
    g = defaultdict(set)
    for r in fx:
        g[r[5], r[1], r[4]].add(r[0])
    return [k for k, t in g.items() if len(t) > 1]


def co_that(r, logs, token, san, gia, he):
    """Lệnh cá voi r có đúng là một lần chuyển giữa ví riêng và ví sàn trong giao dịch đó không. Cho phép trị giá lệch 20% vì giá đổi từ lúc ghi."""
    for x in logs:
        if x["address"].lower() == token and len(x["topics"]) == 3 and x["topics"][0] == SO.TRANSFER:
            a, b = ("0x" + t[-40:] for t in x["topics"][1:])
            vao = b in san and a not in san
            if (vao if r[1] else a in san and b == r[4]) and san[b if r[1] else a] == r[3] and gan(int(x["data"], 16) / he * gia, r[2], .2):
                return True
    return False


def doi_vi(R):
    """Cặp ví một bên bớt, một bên thêm gần bằng nhau trong bảng thay đổi: nhiều khả năng cùng một chủ dời ví."""
    A, B = [r for r in R if r[1] < 0], [r for r in R if r[1] > 0]
    return [(a[0], b[0]) for a in A for b in B if gan(-a[1], b[1], .05)]


# ---------- kiểm ----------

def kiem(i):
    KQ = []
    ok = lambda c, ten, chi="": KQ.append((bool(c), ten, chi))
    c = json.loads((HD.ROOT / "soi.json").read_text("utf-8")).get(i)
    R, G, OC = get(WEB + "radar.json"), get(WEB + "gom.json"), get(WEB + "onchain.json")
    x = get(WEB + f"gom/{i}.json")
    t, g, f, s = next(t for t in R["tokens"] if t["id"] == i), G["t"].get(i, {}), OC["flow"]["t"].get(i, {}), x.get("s")
    # giá, vốn hóa, nguồn cung
    cg = get(f"https://api.coingecko.com/api/v3/coins/{i}?localization=false&tickers=false&community_data=false&developer_data=false")
    m = cg["market_data"]
    ok(gan(t["p"], m["current_price"]["usd"], .02), "giá khớp CoinGecko", f"{t['p']} / {m['current_price']['usd']}")
    ok(gan(t["mc"], m["market_cap"]["usd"], .03), "vốn hóa khớp CoinGecko")
    if t.get("pair"):
        K = get(f"https://data-api.binance.vision/api/v3/klines?symbol={t['pair']}&interval=1d&limit=32")[:-1]
        net = [2 * float(k[10]) - float(k[7]) for k in K]
        for n in (7, 30):
            ok(gan(t["n"][str(n)], sum(net[-n:]), .02), f"mua ròng {n} ngày khớp Binance", f"{t['n'][str(n)] / 1e6:.2f} / {sum(net[-n:]) / 1e6:.2f} tr")
    if r := OC.get("fund", {}).get(i):
        L = [v[1] for v in get(f"https://api.llama.fi/summary/fees/{r.get('slug', i)}?dataType=dailyRevenue")["totalDataChart"]]
        ok(any(gan(r["r"], sum(L[-30 - k:len(L) - k]), .02) for k in range(3)), "doanh thu 30 ngày khớp DefiLlama")
    # cá voi
    D = trung(g.get("fx", []))
    ok(not D, "không lệnh cá voi nào bị ghi hai lần", f"{len(D)} lệnh trùng")
    if not s:
        ok(False, "đã có phần soi kỹ (soi.json)")
        return KQ
    # số dư trên chuỗi
    own, node = HD.names()["san"], RK.Node(RK.NODE["ethereum"])
    a0 = next(p["ethereum"] for p in [cg["platforms"]] if p.get("ethereum")).lower()
    import onchain as O
    he = 10 ** cg["detail_platforms"]["ethereum"]["decimal_place"]
    giay = lambda b: int(node.ask("eth_getBlockByNumber", [hex(b), False])["timestamp"], 16)
    head = int(node.ask("eth_blockNumber", []), 16)

    def khoi(t1):                                          # khối cuối cùng trước giây t1
        b = head - int((giay(head) - t1) / 12)
        while (q := giay(b)) >= t1 or t1 - q > 12 * 40:
            b -= max(1, int((q - t1) / 12)) if q >= t1 else -max(1, int((t1 - q) / 12) - 2)
        while giay(b + 1) < t1:
            b += 1
        return b

    def so_du(A, b):
        A, v = list(A), []
        for k in range(0, len(A), RK.SIZE):
            v += O.decode_calls(node.ask("eth_call", [{"to": O.MULTICALL, "data": O.encode_calls([(a0, RK.bal(a)) for a in A[k:k + RK.SIZE]])}, hex(b)]))
        return sum(v) / he
    b1 = khoi((s["d"] + 1) * DAY)
    for k, A, ten in (("khoa", c["khoa"], "kho khóa"), ("da", c["da"], "ví dự án"), ("stake", c["stake"], "stake"), ("nghi", c["nghi"], "ví suy luận"), ("san", own, "ví sàn")):
        v, w = so_du(A, b1), s["ai"].get(k, [0])[0]
        ok(gan(w, v, 1e-4), f"{ten} khớp chuỗi", f"{w / 1e6:.2f} / {v / 1e6:.2f} tr")
    ok(gan(sum(v[0] for v in s["ai"].values()), s["sup"], 1e-4), "các nhóm cộng lại bằng tổng cung")
    chua = m["total_supply"] - m["circulating_supply"]
    ok(abs(chua - s["ai"]["khoa"][0]) <= .002 * s["sup"], "kho khóa bằng lượng chưa lưu hành", f"lệch {(chua - s['ai']['khoa'][0]) / 1e6:+.2f} tr")
    ok(all(abs(sum(q[4].values()) - q[1]) <= 1e-3 * q[1] and not q[4].get("") for q in s["mo"] if len(q) > 4), "biết hết hàng mở khóa đi đâu")
    ok(time.time() // DAY - s["d"] <= 1, "phần soi kỹ tính tới hết hôm qua")
    # các số trên web có nói ngược nhau không
    gia, d0 = t["p"], s["d"] - s["n"]
    FX = g.get("fx", [])
    sai = [r for r in FX if not co_that(r, node.ask("eth_getTransactionReceipt", [r[5]])["logs"], a0, own, t["p"], he)]
    ok(not sai, "từng lệnh cá voi đang hiện có thật trên chuỗi", f"{len(FX) - len(sai)}/{len(FX)} lệnh" + "".join(f"; {r[5][:10]}" for r in sai))
    if f.get("res"):
        ok(gan(f["res"], s["san"][-1] * gia, .03), "hai mục cùng một lượng trên sàn", f"{f['res'] / gia / 1e6:.1f} / {s['san'][-1] / 1e6:.1f} tr")
    M = {int(d): v for d, v in x.get("x", [])}
    L = [d for d in M if 0 < d - d0 < len(s["san"])]
    sai = [d for d in L if (y := s["san"][d - d0 - 1] - s["san"][d - d0]) * M[d] < 0 and max(abs(y), abs(M[d])) > 2e-5 * s["sup"]]
    ok(not sai, "nạp rút từng ngày cùng chiều với số dư sàn", f"{len(sai)}/{len(L)} ngày ngược chiều")
    nh = s["nh"]
    B = [r[0][:8] for r in g.get("l", []) if r[1] == "lon" and nh.get(r[0].lower()) in ("khoa", "da", "stake", "nghi")]
    ok(not B, "ví đã biết chủ không nằm trong nhóm cá voi", ", ".join(B))
    for n, w in x["r"].get("m", {}).get("w", {}).items():
        P = [p for p in doi_vi(w["r"]) if max(abs(r[1]) for r in w["r"] if r[0] in p) >= 1e-4 * s["sup"]]
        ok(w.get("dv") or not P, f"bảng ví thay đổi {n} ngày đã tách phần dời ví", f"{len(P)} cặp gần bằng nhau")
        z, j = {r[0].lower(): r for r in w["r"] if len(r) > 4}, {"7": 0, "30": 1}.get(n)
        if j is not None:
            B = [r[0][:8] for r in g["l"] if (q := z.get(r[0].lower())) and r[5][j] and abs(q[4]) >= .95 * abs(q[1]) and abs(r[5][j][1] or 0) > .05 * abs(r[5][j][0])]
            ok(not B, f"ví chỉ dời coin trong {n} ngày không bị ghi là mua bán", ", ".join(B))
    R1, d1 = x["r"], x["r"]["m"]["d"]
    for n in ("1", "7", "30"):                             # hai cách tính độc lập trên cùng 1.000 ví: cộng từng ngày theo nhóm hạng, và trừ số dư hai đầu kỳ
        a = sum(v or 0 for z in R1["g"] if z["k"][0] in (1, 101, 201, 301, 501) and z["k"][1] in (100, 200, 300, 500, 1000) for q, v in enumerate(z["n"]) if d1 - int(n) < R1["d0"] + q <= d1)
        b = sum(R1["m"]["w"][n]["s"])
        ok(abs(a - b) <= 5e-4 * s["sup"], f"bóng theo hạng và bảng từng ví khớp nhau trong {n} ngày", f"{a / 1e6:+.2f} / {b / 1e6:+.2f} tr")
    return KQ


def bao(chu):
    """Gửi kết quả qua bot Telegram của trang. Không có khóa hay chưa biết cuộc trò chuyện thì thôi."""
    khoa, chat, f = os.environ.get("TELEGRAM_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT", "").strip(), AL.STATE
    chat = chat or (json.loads(f.read_text("utf-8")).get("chat") if f.exists() else "")
    if not khoa or not chat:
        return print("Chưa gửi được Telegram: thiếu khóa hoặc cuộc trò chuyện")
    try:
        U.urlopen(U.Request(f"https://api.telegram.org/bot{khoa}/sendMessage", json.dumps({"chat_id": chat, "text": chu[:4000]}).encode(), {"Content-Type": "application/json"}), timeout=20)
    except Exception as e:                                 # không in chi tiết: địa chỉ gọi có chứa khóa
        print("Không gửi được Telegram:", type(e).__name__)


def main(a):
    """a: mã một coin, hoặc "tat-ca": mọi coin trong soi.json rồi báo Telegram nếu có mục lệch."""
    hong = []
    for i in json.loads((HD.ROOT / "soi.json").read_text("utf-8")) if a == "tat-ca" else [a]:
        try:
            KQ = kiem(i)
        except Exception as e:
            KQ = [(False, "chạy được bài kiểm", f"{type(e).__name__} {str(e)[:80]}")]
        for c, ten, chi in KQ:
            print("đạt " if c else "HỎNG", ten, f"({chi})" if chi else "")
        print(f"{i}: {sum(c for c, *_ in KQ)}/{len(KQ)} đạt")
        hong += [f"• {i}, cần đúng: {ten}" + (f" ({chi})" if chi else "") for c, ten, chi in KQ if not c]
    if hong and a == "tat-ca":
        bao("🔎 Kiểm số liệu hôm nay có mục chưa khớp:\n" + "\n".join(hong))
    return bool(hong)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
