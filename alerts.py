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
PHASE = {"gom": "🟢 {}: bằng chứng nghiêng về gom", "xa": "🔴 {}: bằng chứng nghiêng về xả"}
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
    hold = set((oc.get("verify") or {}).get("hold") or ())     # số chưa khớp nguồn thứ hai: không gợi ý mua bán từ số đó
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
        if not t or i in hold or i in STABLE or not f["res"] or abs(net) < (3e5 if t["s"] in watch else 1e6):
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
        if t["id"] in hold:                                # nói rõ để người theo dõi biết vì sao im lặng, thay vì báo số có thể sai
            out.append((f"h{t['id']}", f"⏸ {t['s']}: số liệu đang được kiểm tra lại, tạm chưa báo tín hiệu\n{SITE}#dung"))
            continue
        if t.get("d1") is not None and abs(t["d1"]) >= 8:
            out.append((f"p{t['id']}{t['d1'] > 0}", f"{'📈' if t['d1'] > 0 else '📉'} {t['s']} {pct(t['d1'])} trong 24 giờ"))
        v = ((oc.get("view") or {}).get("tk") or {}).get(t["id"]) or {}
        r = v.get("bc") or [""]
        if r[0] in PHASE:                                  # chỉ báo khi cả bảng bằng chứng cùng nghiêng một phía
            out.append((f"g{t['id']}{r[0]}", f"{PHASE[r[0]].format(t['s'])} ({r[1]} gom, {r[2]} xả, trên {r[3]} số liệu)\n"
                        + "\n".join(f"{'▲' if d > 0 else '▼'} {x}" for _, d, x in r[4] if d) + f"\n{SITE}#token-{t['id']}"))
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


def number(s):
    """1.234,5 hay 1,234.5 hay 2,1 đều đọc được."""
    s = s.replace("$", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    try:
        x = float(s.replace(",", "."))
    except ValueError:
        return None
    return x if 0 < x < 1e12 else None


def orders(text, symbols):
    """Đọc tin /lenh: mỗi dòng một lệnh 'NEAR mua 2.1 cat 1.85', dòng 'theo BTC ETH' là danh sách theo dõi.
    Trả về (lệnh, theo dõi, các dòng không hiểu)."""
    P, W, bad = [], [], []
    for ln in re.sub(r"^/lenh\S*", "", text.strip(), flags=re.I).splitlines():
        w = ln.split()
        if not w:
            continue
        if w[0].lower() == "theo":
            W += [x.upper().strip(",") for x in w[1:] if x.upper().strip(",") in symbols]
            continue
        m = re.fullmatch(r"(\S+)\s+(mua|long|short)\s+(\S+)\s+(?:cat|cắt)\s+(\S+)", ln.strip(), re.I)
        e, sl = (number(m[3]), number(m[4])) if m else (None, None)
        d = -1 if m and m[2].lower() == "short" else 1
        if not m or m[1].upper() not in symbols or not e or not sl:
            bad.append(ln.strip()[:40])
            continue
        P.append({"s": m[1].upper(), "d": d, "e": e, "sl": sl})
    return P[:30], W[:60], bad


def inbox(updates, chat, symbols):
    """Tin /lenh mới nhất của đúng chủ bot. Người lạ nhắn cho bot thì bỏ qua."""
    out = None
    for u in updates:
        m = u.get("message") or {}
        if str((m.get("chat") or {}).get("id")) == str(chat) and str(m.get("text", "")).lower().startswith("/lenh"):
            out = orders(m["text"], symbols)
    return out


def held(P, radar):
    """Cảnh báo cho lệnh thật: thủng cắt lỗ và lời gấp 2 lần rủi ro. Lệnh đã dời cắt lỗ về giá vào thì chỉ canh cắt lỗ."""
    T, out = {}, []
    for t in radar["tokens"]:
        T.setdefault(t["s"].upper(), t)
    for p in P:
        t = T.get(p["s"])
        if not t or not t.get("p"):
            continue
        x, d, n = t["p"], p["d"], f"{p['s']} {'short ' if p['d'] < 0 else ''}vào {p['e']:g}"
        r, key = (p["e"] - p["sl"]) * d, f"{p['s']}{p['e']:g}{p['sl']:g}"
        if (x - p["sl"]) * d <= 0:
            out.append((f"xs{key}", f"🛑 {n}: giá {x:.4g} đã thủng cắt lỗ {p['sl']:g} ({pct((x / p['e'] - 1) * 100 * d)}). Kiểm tra và đóng lệnh\n{SITE}#mine"))
        elif r > 0 and (x - p["e"]) * d >= 2 * r:
            out.append((f"xt{key}", f"🎯 {n}: giá {x:.4g}, lời gấp 2 lần số chịu mất ({pct((x / p['e'] - 1) * 100 * d)}). Có thể chốt một nửa và dời cắt lỗ về giá vào\n{SITE}#mine"))
    return out


def brief(radar, oc, watch):
    """Bản tóm tắt buổi sáng."""
    T, L = {t["id"]: t for t in radar["tokens"]}, ["☀️ Tóm tắt buổi sáng"]
    hold = set((oc.get("verify") or {}).get("hold") or ())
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
    N = sorted(((f["i"] - f["o"], T[i]["s"]) for i, f in F.items() if i in T and i not in hold and i not in STABLE and i != "ethereum"))
    if N:
        L.append("Rút khỏi sàn nhiều: " + (", ".join(f"{s} {usd(n)}" for n, s in N[:3] if n < 0) or "không có"))
        L.append("Nạp lên sàn nhiều: " + (", ".join(f"{s} {usd(n)}" for n, s in N[::-1][:3] if n > 0) or "không có"))
    ls = (oc.get("view") or {}).get("ls") or {}
    for k, name in (("bc", "Bằng chứng nghiêng về gom"), ("bx", "Bằng chứng nghiêng về xả"), ("tot", "Dự án tốt, đang có tiền")):
        if any(i in T and i not in hold for i in ls.get(k) or ()):
            L.append(f"{name}: " + ", ".join(T[i]["s"] for i in [i for i in ls[k] if i in T and i not in hold][:6]))
    lab = oc.get("lab") or {}
    if lab.get("days"):
        d, S = lab["days"][-1], lab["s"]
        L.append(f"Phòng thử futures (giả lập) hôm qua: đóng {d['n']} lệnh, đang mở {sum(len(x['pos']) for x in S.values())}")
        if d.get("p"):
            r = sorted(((p, S[k]["name"]) for p, k in zip(d["p"], lab["k"]) if k != "rand"), reverse=True)
            L.append("Tốt nhất: " + f"{r[0][1]} {pct(r[0][0])}" + ". Kém nhất: " + f"{r[-1][1]} {pct(r[-1][0])}")
    W = [t for t in T.values() if t["s"] in watch]
    if W:
        L.append("Đang theo dõi: " + ", ".join(f"{t['s']} " + ("đang kiểm tra lại" if t["id"] in hold else pct(t["d1"] or 0)) for t in W[:12]))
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
        ups = call("getUpdates", offset=st.get("upd", 0))
        chat = os.environ.get("TELEGRAM_CHAT", "").strip() or st.get("chat")
        if not chat:
            chat = next((u["message"]["chat"]["id"] for u in ups if u.get("message", {}).get("chat", {}).get("type") == "private"), None)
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
        b = ROOT / "web/data/verify.json"
        oc["verify"] = json.loads(b.read_text("utf-8")) if b.exists() else {}
        oc["unlock"] = json.loads(u.read_text("utf-8")) if u.exists() else {}
        watch = set(re.findall(r"[^\s,;]+", os.environ.get("WATCH", "").upper()))
        # Đọc tin /lenh của chủ bot: danh sách lệnh đang giữ và coin theo dõi, chỉ lưu trong bộ nhớ đệm, không lên trang
        got = inbox(ups, chat, {t["s"].upper() for t in radar["tokens"]})
        if ups:
            st["upd"] = ups[-1].get("update_id", -1) + 1
        if got:
            st["pos"], st["fav"] = got[0], got[1]
        pos = st.get("pos") or []
        watch |= set(st.get("fav") or []) | {p["s"] for p in pos}
        first, vn = "at" not in st, time.gmtime(now + 7 * 3600)
        msgs, today = [], time.strftime("%Y-%m-%d", vn)
        if got:
            msgs.append(f"✅ Đã nhận {len(pos)} lệnh" + (f" và {len(got[1])} coin theo dõi" if got[1] else "") + ". Mỗi 30 phút mình kiểm tra một lần, nên vẫn cần đặt cắt lỗ thật trên sàn."
                        + ("\nKhông đọc được: " + "; ".join(got[2]) if got[2] else ""))
        if first or (vn.tm_hour >= 7 and st.get("day") != today):
            msgs.append(("✅ Đã kết nối với KBA Crypto.\n\n" if first else "") + brief(radar, oc, watch))
        sent = {k: t for k, t in st.get("sent", {}).items() if now - t < 6 * 86400}
        # Lần đầu chỉ xét 2 giờ gần nhất, tránh dội cả loạt tin cũ
        new = pick(held(pos, radar) + events(radar, oc, watch, st.get("st", {}), max(st.get("at", now - 7200), now - 12 * 3600) - 1800), sent, now)
        if new:
            msgs.append("\n\n".join(x for _, x in new))
        for m in msgs:
            call("sendMessage", chat_id=chat, text=m[:4000], disable_web_page_preview=True)
    except (urllib.error.URLError, OSError, KeyError, ValueError) as e:
        # Không in chi tiết lỗi: địa chỉ gọi có chứa token
        print("Không gửi được Telegram:", type(e).__name__, getattr(e, "code", ""))
        return 1
    st = {"chat": chat, "upd": st.get("upd", 0), "pos": pos, "fav": st.get("fav") or [], "at": now, "day": today if vn.tm_hour >= 7 else st.get("day"),
          "sent": {**sent, **{k: now for k, _ in new}}, "st": {t["id"]: t["st"] for t in radar["tokens"] if t["s"] in watch}}
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(st), "utf-8")
    print(f"Đã gửi {len(msgs)} tin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
