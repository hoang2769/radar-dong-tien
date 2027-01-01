"""Sổ tín hiệu chỉ ghi thêm: lúc web báo thì chép giá, đến hạn thì chấm, không sửa dòng cũ.

Mỗi dòng của sổ là: nội dung JSON, dấu tab, mã băm. Mã băm = SHA-256(mã băm dòng trước + nội dung dòng này),
nên sửa hay xóa một dòng cũ thì mọi mã phía sau đều sai. Bản sao được đẩy sang nhánh so-tin-hieu trên GitHub sau
mỗi lần đăng web; nhánh đó chỉ nhận phần nối thêm, bản nào không khớp phần đã có thì bị từ chối.

Ba loại dòng:
  luat  {"n","t","luat":{danh sách: số hiệu cách xét}}      đổi cách xét thì thống kê tính lại từ dòng này, dòng cũ vẫn còn
  báo   {"n","t","k":danh sách,"i":coin,"s":mã,"p":giá,"b":giá Bitcoin}
  chấm  {"n","t","r":số dòng báo,"d":số ngày,"p":giá,"x":% coin,"m":% mức giữa thị trường,"b":% Bitcoin}
        thiếu giá thì "p" là null và "vi" là lý do: "tre" (web nghỉ quá lâu) hoặc "mat" (không còn giá)
Thời gian là giây UTC. Giá lấy từ CoinGecko ngay lúc ghi.
"""
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from statistics import mean, median

DAY = 86400
HAN = (1, 3, 7, 14, 30)
TRE = {1: 3 * 3600}                    # chấm trễ quá mức này thì bỏ, vì con số không còn là của đúng hạn đó
TRE_CHUNG = 12 * 3600
LAI = 30 * DAY                         # cùng coin, cùng danh sách: 30 ngày mới ghi lại, để các lần chấm không chồng nhau
NGUOC = {"xa", "du", "bx"}             # danh sách báo yếu: đúng khi coin kém thị trường
# Đổi cách chọn của danh sách nào thì tăng số của danh sách đó
LUAT = {"gom": 2, "xa": 2, "tien": 1, "tot": 1, "bp": 1, "du": 1, "gem": 1, "vi": 1, "dg": 1, "bc": 2, "bx": 2,      # bc, bx 2: trước 1/1/2027 dòng lệnh mua bán 30 ngày bị tính nhầm thành 0
        "m1": 1, "m2": 1, "m3": 1, "m4": 1}      # bốn mẫu của Bộ lọc coin: view.mau() và LMAU trong web/loc.js phải giống nhau
WEB = "https://hoang2769.github.io/radar-dong-tien/data/"
GIT = "https://raw.githubusercontent.com/hoang2769/radar-dong-tien/so-tin-hieu/"
CG = "https://api.coingecko.com/api/v3"
HIEN = 800                             # số tín hiệu mới nhất đưa vào so.json; phần còn lại nằm trong các tệp tháng


class Hong(Exception):
    pass


def bam(truoc, noi):
    return hashlib.sha256((truoc + noi).encode()).hexdigest()


def doc(txt):
    """Đọc sổ và kiểm cả chuỗi. Trả về (các dòng, mã cuối). Sai một chỗ thì báo Hong."""
    rows, h = [], ""
    for i, line in enumerate(txt.splitlines(), 1):
        noi, _, ma = line.partition("\t")
        h = bam(h, noi)
        r = json.loads(noi)
        if h != ma or r["n"] != i:
            raise Hong(f"dòng {i} không khớp chuỗi")
        rows.append(r)
    return rows, h


def noi_them(txt, moi):
    """Nối các dòng mới vào cuối sổ."""
    n, h = txt.count("\n"), txt.rstrip("\n").rpartition("\t")[2] if txt else ""
    for r in moi:
        n += 1
        noi = json.dumps({"n": n, **r}, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        h = bam(h, noi)
        txt += f"{noi}\t{h}\n"
    return txt


def thang(t):
    return time.strftime("%Y-%m", time.gmtime(t))


def chia(txt):
    """Tách sổ thành tệp tháng, giữ đúng thứ tự."""
    out = {}
    for line in txt.splitlines(True):
        m = thang(json.loads(line.partition("\t")[0])["t"])
        out[m] = out.get(m, "") + line
    return out


def g5(x):
    return float(f"{x:.5g}")


def buoc(rows, snap, now, lists, gia, ma):
    """Phần tính thuần. gia: {coin: giá lúc này}, ma: {coin: mã}, snap: {số dòng báo: bảng giá mọi coin lúc báo}.
    Trả về các dòng cần nối thêm (chưa có số thứ tự); bảng giá của lần báo mới do nơi gọi lưu."""
    moi, luat, last, bao, xong = [], {}, {}, {}, set()
    for r in rows:
        if "luat" in r:
            luat = r["luat"]
        elif "k" in r:
            bao[r["n"]] = r
            last[r["k"], r["i"]] = r["t"]
        else:
            xong.add((r["r"], r["d"]))
    if luat != LUAT:
        moi.append({"t": now, "luat": LUAT})
    btc = gia.get("bitcoin")
    for n, r in bao.items():
        for d in HAN:
            den = r["t"] + d * DAY
            if (n, d) in xong or now < den:
                continue
            tre = now - den > TRE.get(d, TRE_CHUNG)
            p = gia.get(r["i"])
            if tre:
                moi.append({"t": now, "r": n, "d": d, "p": None, "vi": "tre" if p else "mat"})
            elif p and btc:
                S = snap.get(str(r["t"])) or {}
                z = [gia[i] / a - 1 for i, a in S.items() if a and gia.get(i)]
                if len(z) < 50:                    # mất bảng giá lúc báo thì không có gì để so, coi như thiếu giá
                    moi.append({"t": now, "r": n, "d": d, "p": None, "vi": "tre"})
                else:
                    moi.append({"t": now, "r": n, "d": d, "p": g5(p), "x": round((p / r["p"] - 1) * 100, 2), "m": round(median(z) * 100, 2), "b": round((btc / r["b"] - 1) * 100, 2)})
    if btc:
        for k, L in lists.items():
            for i in L:
                if gia.get(i) and now - last.get((k, i), 0) >= LAI:
                    moi.append({"t": now, "k": k, "i": i, "s": ma.get(i, i), "p": g5(gia[i]), "b": g5(btc)})
    return moi


def dung(k, e):
    return e < 0 if k in NGUOC else e > 0


def thong_ke(rows):
    """Mỗi danh sách, mỗi hạn: số lần chấm, % đúng, mức hơn kém giữa và trung bình so với thị trường, số ngày báo khác nhau, số lần thiếu giá.
    Chỉ tính các lần báo theo cách xét hiện tại."""
    luat, tu, bao, E = {}, {}, {}, {}
    for r in rows:
        if "luat" in r:
            for k, v in r["luat"].items():
                if luat.get(k) != v:
                    tu[k] = r["n"]
            luat = r["luat"]
        elif "k" in r:
            bao[r["n"]] = r
        elif r["r"] in bao:
            E.setdefault((bao[r["r"]]["k"], r["d"]), []).append((bao[r["r"]], r))
    out = {}
    for k in LUAT:
        o = out[k] = {"n": sum(b["k"] == k and b["n"] > tu.get(k, 0) for b in bao.values())}
        for d in HAN:
            z = [(b, r) for b, r in E.get((k, d), []) if b["n"] > tu.get(k, 0)]
            e = [r["x"] - r["m"] for _, r in z if r["p"] is not None]
            o[str(d)] = [len(e), round(sum(dung(k, x) for x in e) / len(e) * 100) if e else None, round(median(e), 2) if e else None, round(mean(e), 2) if e else None,
                         len({b["t"] // DAY for b, r in z if r["p"] is not None}), len(z) - len(e)]
    return out


def led(rows):
    """Dạng gọn cho dòng ghi chú ở từng trang và cho độ tin cậy: [số lần, hơn kém trung bình, % số lần hơn thị trường]."""
    out = {}
    for k, o in thong_ke(rows).items():
        out[k] = {"n": o["n"]}
        for d in ("7", "30"):
            n, w, _, tb, *_ = o[d]
            out[k][d] = [n, tb, None if w is None else 100 - w if k in NGUOC else w]
    return out


def tom(rows, h, thangs, now):
    """so.json: thứ trang web đọc."""
    kq, bao = {}, [r for r in rows if "k" in r]
    for r in rows:
        if "r" in r:
            kq.setdefault(r["r"], {})[r["d"]] = [r["x"], r["m"]] if r["p"] is not None else r["vi"]
    return {"at": now * 1000, "tu": rows[0]["t"] if rows else now, "n": len(rows), "h": h, "nb": len(bao), "f": thangs, "st": thong_ke(rows), "ng": sorted(NGUOC),
            "s": [[r["n"], r["t"], r["k"], r["i"], r["s"], r["p"], [kq.get(r["n"], {}).get(d) for d in HAN]] for r in bao[::-1][:HIEN]]}


def tai(url):
    """Trả về None khi nguồn nói rõ là chưa có tệp; lỗi khác thì ném ra, để không vô tình mở sổ mới."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"}), timeout=25) as r:
            return r.read().decode()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def tai_so(goc, tai=tai):
    """Tải cả sổ từ một nơi đã đăng: tệp muc-luc.json rồi từng tháng."""
    m = tai(goc + "muc-luc.json")
    if m is None:
        return None
    phan = [tai(f"{goc}{t}.txt") for t in json.loads(m)]
    if None in phan:
        raise Hong("thiếu tệp tháng")
    return "".join(phan)


def mo(cache, tai=tai):
    """Mở sổ: bản đang có, bản trên web và bản sao ở GitHub phải nối tiếp nhau; lấy bản dài nhất.
    Bản chưa công bố mà lệch với bản đã công bố thì bỏ, vì người xem đã thấy bản kia."""
    f = cache / "so.txt"
    ban = [x for x in (tai_so(WEB + "so/", tai), tai_so(GIT, tai)) if x]
    for x in ban:
        doc(x)
    ban.sort(key=len)
    if len(ban) == 2 and not ban[1].startswith(ban[0]):
        raise Hong("bản trên web và bản sao ở GitHub không khớp nhau")
    cong = ban[-1] if ban else ""
    co = f.read_text("utf-8") if f.exists() else ""
    if len(co) >= len(cong) and co.startswith(cong):
        try:
            return co, doc(co)[0]
        except (Hong, ValueError, KeyError):
            pass
    return cong, doc(cong)[0]


def gia_moi(ids, get):
    """Giá ngay lúc này của mọi coin cần ghi hay cần chấm, kể cả coin đã rớt khỏi bảng của web."""
    out = {}
    for i in range(0, len(ids), 250):
        for i_, x in get(f"{CG}/simple/price?vs_currencies=usd&ids=" + ",".join(ids[i:i + 250]), 5).items():
            if x.get("usd"):
                out[i_] = x["usd"]
    return out


def dang(txt, snap, now, out_dir):
    """Ghi mọi tệp mà trang web và bản sao cần."""
    rows, h = doc(txt)
    P = chia(txt)
    (out_dir / "so").mkdir(parents=True, exist_ok=True)
    for t, x in P.items():
        (out_dir / "so" / f"{t}.txt").write_text(x, "utf-8")
    (out_dir / "so" / "muc-luc.json").write_text(json.dumps(sorted(P)), "utf-8")
    (out_dir / "so_gia.json").write_text(json.dumps(snap, separators=(",", ":")), "utf-8")
    (out_dir / "so.json").write_text(json.dumps(tom(rows, h, sorted(P), now), ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8")
    return rows


def giu(cache, out_dir):
    """Lượt không ghi được thì vẫn đăng lại sổ đang có, để trang không bị trống."""
    f, g = cache / "so.txt", cache / "so_gia.json"
    if not f.exists() or not g.exists():
        return []
    return dang(f.read_text("utf-8"), json.loads(g.read_text("utf-8")), int(f.stat().st_mtime), out_dir)


def update(tokens, lists, get, cache, out_dir, say, so, now=None):
    """so: kết quả của mo(). Chỉ ghi khi đã lấy được giá; không lấy được thì lần sau ghi."""
    txt, rows = so
    f = cache / "so_gia.json"
    if f.exists():
        snap = json.loads(f.read_text("utf-8"))
    else:
        snap = json.loads(tai(WEB + "so_gia.json") or "{}")
    ma = {t["id"]: t["s"] for t in tokens}
    han = (now or time.time()) - (max(HAN) + 1) * DAY
    mo_ = {r["i"] for r in rows if "k" in r and r["t"] > han}
    gia = gia_moi(sorted(set(ma) | mo_ | {"bitcoin"}), get)
    now = int(now or time.time())
    moi = buoc(rows, snap, now, lists, gia, ma)
    if moi:
        txt = noi_them(txt, moi)
    if any("k" in r for r in moi):
        snap[str(now)] = {i: g5(gia[i]) for i in ma if gia.get(i)}
    snap = {t: x for t, x in snap.items() if int(t) > han}
    rows = dang(txt, snap, now, out_dir)
    f.write_text(json.dumps(snap, separators=(",", ":")), "utf-8")
    (cache / "so.txt").write_text(txt, "utf-8")
    say(f"  Sổ tín hiệu: {len(rows)} dòng, thêm {sum('k' in r for r in moi)} lần báo và {sum('r' in r for r in moi)} lần chấm")
    return rows


def sao(nguon, dich):
    """Chép sổ sang thư mục của nhánh so-tin-hieu. Từ chối nếu bản mới không nối tiếp bản đã lưu."""
    nguon, dich = Path(nguon), Path(dich)
    lay = lambda p: "".join((p / f"{t}.txt").read_text("utf-8") for t in json.loads((p / "muc-luc.json").read_text("utf-8"))) if (p / "muc-luc.json").exists() else ""
    moi, cu = lay(nguon), lay(dich)
    doc(moi)
    if not moi.startswith(cu):
        raise Hong("bản mới không nối tiếp bản đã lưu, không ghi đè")
    for t, x in chia(moi).items():
        (dich / f"{t}.txt").write_text(x, "utf-8")
    (dich / "muc-luc.json").write_text(json.dumps(sorted(chia(moi))), "utf-8")
    (dich / "README.md").write_text("# Sổ tín hiệu của KBA Crypto\n\nBản sao tự động, chỉ ghi thêm. Mỗi dòng là nội dung JSON, dấu tab, rồi SHA-256(mã dòng trước + nội dung dòng này).\n"
                                    "Cách đọc từng loại dòng nằm ở đầu tệp lichsu.py của nhánh main.\n", "utf-8")
    return moi.count("\n")


if __name__ == "__main__":
    print(sao(sys.argv[1], sys.argv[2]), "dòng")
