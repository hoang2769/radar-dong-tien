"""Gửi cảnh báo qua Telegram sau mỗi lần cập nhật dữ liệu.

Chỉ chạy khi có biến môi trường TELEGRAM_TOKEN. TELEGRAM_CHAT không bắt buộc: thiếu thì lấy cuộc trò chuyện
riêng đầu tiên với bot. WATCH là danh sách token theo dõi, ví dụ "BTC,ETH,SOL".
"""
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
STATE = ROOT / "cache" / "alerts.json"
SITE = "https://hoang2769.github.io/radar-dong-tien/"
STABLE = {"tether": "USDT", "usd-coin": "USDC"}
PHASE = {"gom": "ví lớn đang gom", "keo": "có gom và giá bắt đầu chạy", "xa": "có nguy cơ xả"}
COOL = 12 * 3600          # mỗi sự kiện chỉ báo một lần trong 12 giờ
BIG, BIG_STABLE = 5e6, 5e7


def usd(x):
    a = abs(x)
    for d, n in ((1e9, "tỷ"), (1e6, "triệu"), (1e3, "nghìn")):
        if a >= d:
            return f"${a / d:.1f} {n}".replace(".", ",")
    return f"${a:.0f}"


def pct(x):
    return f"{x:+.1f}%".replace(".", ",")


def events(radar, oc, watch, old, since):
    """Trả về [(khóa, câu)] những việc đáng báo. `old`: trạng thái lần trước của token theo dõi."""
    T, out = {t["id"]: t for t in radar["tokens"]}, []
    flow = oc.get("flow") or {}
    wal = flow.get("wal", {})
    for ts, i, inn, v, ex, dep, tx, *more in flow.get("whales", []):
        src, frm = (more + ["", ""])[:2]
        a, w = src or dep, {} if frm else wal.get(src or dep, {})
        # Ví bạn theo dõi thì báo mọi lệnh lớn; quỹ và MM có tên thì báo từ 1 triệu
        low = a.upper() in watch or w.get("k") == "fund" and v >= 1e6
        # Lệnh so với tổng khối lượng mua bán 24 giờ của chính token đó
        vol = 0 if i in STABLE else T.get(i, {}).get("vol") or 0
        im = v / vol * 100 if vol else 0
        if ts > since and (low or im >= 5 and v >= 1e5 or v >= (BIG_STABLE if i in STABLE else BIG)):
            kind = w.get("n") or (f"có thể là ví của {w['ho']}" if w.get("ho") else "ví nạp, chưa rõ chủ" if inn and not src else "" if w.get("c") else ["", "cá voi", "siêu cá voi"][w.get("z", 0)] + (f" giữ {usd(w['b'])}" if w.get("z") else ""))
            out.append(("w" + tx + i, f"🐋 {usd(v)} {STABLE.get(i) or T.get(i, {}).get('s', i)} "
                                      f"{'nạp lên' if inn else 'rút khỏi'} {ex}"
                                      + (f"\nBằng {im:.1f}% khối lượng 24 giờ của token".replace(".", ",") if im >= 1 else "")
                                      + (f"\nTừ: {frm}" if frm else f"\nVí: {kind or 'chưa rõ'} ({a[:6]}…{a[-4:]})\nhttps://intel.arkm.com/explorer/address/{a}")
                                      + f"\nhttps://etherscan.io/tx/{tx}"))
    for i, f in flow.get("t", {}).items():
        t, net = T.get(i), f["i"] - f["o"]
        if not t or i in STABLE or not f["res"] or abs(net) < (3e5 if t["s"] in watch else 1e6):
            continue
        p = net / f["res"] * 100
        if abs(p) >= (1.5 if t["s"] in watch else 4):
            out.append((f"f{i}{net > 0}", f"{'🔴' if net > 0 else '🟢'} {t['s']}: {usd(net)} "
                                          f"{'nạp lên sàn, có thể để bán' if net > 0 else 'rút khỏi sàn'} trong 24 giờ ({pct(p)} lượng trên sàn)"))
    ul = oc.get("unlock") or {}
    for i, x in (ul.get("t") or {}).items():
        for day, amt, n in x["n"] if i in T else []:
            t = T[i]
            left, v, p = day - int(time.time() // 86400), amt * t["p"], amt * t["p"] / t["mc"] * 100 if t["mc"] else 0
            if 0 <= left <= 2 and v >= 5e5 and (p >= 1 or t["s"] in watch):
                out.append((f"u{i}{day // 10}", f"🔓 {t['s']} dự kiến mở khóa khoảng ngày {time.strftime('%d/%m', time.gmtime(day * 86400))}: "
                                               f"{usd(v)}, bằng {p:.1f}% lượng lưu hành (đã lặp {n} tháng liền)".replace(".", ",")))
    lab = oc.get("lab") or {}
    for k, x in (lab.get("s") or {}).items():
        if x["v"] != "ok":
            continue
        out.append((f"l{k}", f"🧪 Phòng thử: cách \"{x['name']}\" đang có lãi cả quá khứ lẫn chạy thật ({x['l']['n']} lệnh), chờ bạn duyệt\n{SITE}#lab"))
        for p in x["pos"]:
            if p["t"] / 1000 > since - 4 * 3600 and p["live"]:
                out.append((f"o{k}{p['c']}{p['t']}", f"🧪 {x['name']} (giả lập): {'LONG' if p['s'] > 0 else 'SHORT'} {p['c']} quanh {p['e']:g}, cắt lỗ {p['sl']:.4g}"
                                                    + (f", chốt lời {p['tp']:.4g}" if p["tp"] else "") + f"\nLý do: {p['why']}"))
    for t in T.values():
        if t["s"] not in watch:
            continue
        if t.get("d1") is not None and abs(t["d1"]) >= 8:
            out.append((f"p{t['id']}{t['d1'] > 0}", f"{'📈' if t['d1'] > 0 else '📉'} {t['s']} {pct(t['d1'])} trong 24 giờ"))
        v = ((oc.get("view") or {}).get("tk") or {}).get(t["id"]) or {}
        if v.get("ph") in ("gom", "keo", "xa"):
            out.append((f"g{t['id']}{v['ph']}", f"{'🔴' if v['ph'] == 'xa' else '🟢'} {t['s']}: {PHASE[v['ph']]}\n" + "\n".join("• " + e[1] for e in v["ev"] if e[0]) + f"\n{SITE}#token-{t['id']}"))
        if v.get("bp"):
            out.append((f"b{t['id']}", f"🚀 {t['s']} vừa vượt đỉnh 20 ngày, khối lượng gấp {v['bp'][1]:g} lần. Thử lại quá khứ: vẫn trượt nhiều hơn trúng, nhớ đặt cắt lỗ\n{SITE}#token-{t['id']}"))
        if v.get("du"):
            out.append((f"d{t['id']}", f"⛔ {t['s']} đã tăng gấp {v['du']:g} lần trong 3 ngày. Đừng mua đuổi: trước đây chỉ 16% còn lời sau 30 ngày\n{SITE}#token-{t['id']}"))
        for end, title, link, stt in (oc.get("view") or {}).get("vote", {}).get(t["id"], []):
            if stt == "active":
                out.append((f"v{link[-20:]}", f"🗳 {t['s']} đang bỏ phiếu: {title}\n{link}"))
        if old.get(t["id"]) and old[t["id"]] != t["st"]:
            out.append((f"s{t['id']}{t['st']}", f"🔔 {t['s']} đổi trạng thái: {old[t['id']]} → {t['st']}"))
    return out


def brief(radar, oc, watch):
    """Bản tóm tắt buổi sáng."""
    T, L = {t["id"]: t for t in radar["tokens"]}, ["☀️ Tóm tắt buổi sáng"]
    b = T.get("bitcoin")
    if b:
        L.append(f"Bitcoin: {b['d1'] or 0:+.1f}% trong 24 giờ, {b['st'].lower()}".replace(".", ","))
    if oc.get("fng"):
        L.append(f"Tâm lý thị trường: {oc['fng'][-1][1]}/100")
    m = [x for x in ((oc.get("cycle") or {}).get("btc") or {}).get("mvrv", []) if x is not None]
    if m:
        L.append(f"Bitcoin so với giá vốn trung bình: {pct((m[-1] - 1) * 100)}")
    F = (oc.get("flow") or {}).get("t", {})
    if "tether" in F:
        n = sum(F[i]["i"] - F[i]["o"] for i in STABLE if i in F)
        L.append(f"Stablecoin {'vào' if n > 0 else 'rời'} sàn 24 giờ: {usd(n)}")
    N = sorted(((f["i"] - f["o"], T[i]["s"]) for i, f in F.items() if i in T and i not in STABLE and i != "ethereum"))
    if N:
        L.append("Rút khỏi sàn nhiều: " + (", ".join(f"{s} {usd(n)}" for n, s in N[:3] if n < 0) or "không có"))
        L.append("Nạp lên sàn nhiều: " + (", ".join(f"{s} {usd(n)}" for n, s in N[::-1][:3] if n > 0) or "không có"))
    ls = (oc.get("view") or {}).get("ls") or {}
    for k, name in (("gom", "Ví lớn đang gom"), ("xa", "Nguy cơ xả"), ("tot", "Dự án tốt, đang có tiền")):
        if ls.get(k):
            L.append(f"{name}: " + ", ".join(T[i]["s"] for i in ls[k][:6] if i in T))
    lab = oc.get("lab") or {}
    if lab.get("days"):
        d, S = lab["days"][-1], lab["s"]
        L.append(f"Phòng thử futures (giả lập) hôm qua: đóng {d['n']} lệnh, đang mở {sum(len(x['pos']) for x in S.values())}")
        if d.get("p"):
            r = sorted(((p, S[k]["name"]) for p, k in zip(d["p"], lab["k"]) if k != "rand"), reverse=True)
            L.append("Tốt nhất: " + f"{r[0][1]} {pct(r[0][0])}" + ". Kém nhất: " + f"{r[-1][1]} {pct(r[-1][0])}")
    W = [t for t in T.values() if t["s"] in watch]
    if W:
        L.append("Đang theo dõi: " + ", ".join(f"{t['s']} {pct(t['d1'] or 0)}" for t in W[:12]))
    return "\n".join(L + [SITE])


def pick(ev, sent, now):
    """Bỏ sự kiện đã báo trong 12 giờ qua, mỗi lần gửi tối đa 12 việc."""
    new = [(k, x) for k, x in ev if now - sent.get(k, 0) > (5 * 86400 if k[0] in "ulogv" else COOL)]   # mỗi kỳ mở khóa chỉ báo một lần
    return new[:12]


def main():
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    if not token:
        print("Chưa có TELEGRAM_TOKEN, bỏ qua cảnh báo")
        return 0
    api = os.environ.get("TELEGRAM_API", "https://api.telegram.org")

    def call(method, **body):
        r = urllib.request.Request(f"{api}/bot{token}/{method}", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=20) as f:
            return json.load(f)["result"]

    st = json.loads(STATE.read_text("utf-8")) if STATE.exists() else {}
    now = time.time()
    try:
        chat = os.environ.get("TELEGRAM_CHAT", "").strip() or st.get("chat")
        if not chat:
            chat = next((u["message"]["chat"]["id"] for u in call("getUpdates") if u.get("message", {}).get("chat", {}).get("type") == "private"), None)
        if not chat:
            print("Chưa thấy cuộc trò chuyện nào: hãy mở bot và bấm Start")
            return 0
        radar = json.loads((ROOT / "web/data/radar.json").read_text("utf-8"))
        u = ROOT / "web/data/unlock.json"
        f = ROOT / "web/data/onchain.json"
        oc = json.loads(f.read_text("utf-8")) if f.exists() else {}
        b = ROOT / "web/data/lab.json"
        oc["lab"] = json.loads(b.read_text("utf-8")) if b.exists() else {}
        b = ROOT / "web/data/view.json"
        oc["view"] = json.loads(b.read_text("utf-8")) if b.exists() else {}
        oc["unlock"] = json.loads(u.read_text("utf-8")) if u.exists() else {}
        watch = set(re.findall(r"[^\s,;]+", os.environ.get("WATCH", "").upper()))
        first, vn = "at" not in st, time.gmtime(now + 7 * 3600)
        msgs, today = [], time.strftime("%Y-%m-%d", vn)
        if first or (vn.tm_hour >= 7 and st.get("day") != today):
            msgs.append(("✅ Đã kết nối với Radar dòng tiền.\n\n" if first else "") + brief(radar, oc, watch))
        sent = {k: t for k, t in st.get("sent", {}).items() if now - t < 6 * 86400}
        # Lần đầu chỉ xét 2 giờ gần nhất, tránh dội cả loạt tin cũ
        new = pick(events(radar, oc, watch, st.get("st", {}), max(st.get("at", now - 7200), now - 12 * 3600) - 1800), sent, now)
        if new:
            msgs.append("\n\n".join(x for _, x in new))
        for m in msgs:
            call("sendMessage", chat_id=chat, text=m[:4000], disable_web_page_preview=True)
    except (urllib.error.URLError, OSError, KeyError, ValueError) as e:
        # Không in chi tiết lỗi: địa chỉ gọi có chứa token
        print("Không gửi được Telegram:", type(e).__name__, getattr(e, "code", ""))
        return 1
    st = {"chat": chat, "at": now, "day": today if vn.tm_hour >= 7 else st.get("day"),
          "sent": {**sent, **{k: now for k, _ in new}}, "st": {t["id"]: t["st"] for t in radar["tokens"] if t["s"] in watch}}
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(st), "utf-8")
    print(f"Đã gửi {len(msgs)} tin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
