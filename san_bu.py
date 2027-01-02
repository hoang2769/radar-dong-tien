"""Đổi danh sách ví sàn mà không làm đứt lịch sử nạp rút.

Cả web dùng một danh sách ví sàn (holders.names()["san"]). Khi danh sách có thêm ví, sổ nạp rút cũ thiếu phần của các ví đó:
mô-đun này tính phần bù từ chính lệnh chuyển và số dư trên chuỗi rồi cộng vào sổ. Không bù được thì sổ bắt đầu lại, không đoán."""
import gzip
import hashlib
import json
from pathlib import Path

GOI = Path(__file__).with_name("san_bu.json.gz")
HOUR = 3600


def chu_ky(san):
    return hashlib.md5(json.dumps(sorted(san)).encode()).hexdigest()[:8]


def bu_lenh(rows, cu, moi):
    """Phần phải cộng vào sổ theo giờ khi danh sách từ `cu` thành `moi`. rows: [(giây, coin, từ, tới, lượng)], mỗi lệnh một dòng.

    Ví cũ nhận từ ví mới thêm: trước đây tính là nạp, nay là sàn tự chuyển nên trừ ra. -> {giờ: {coin: [nạp, rút]}}"""
    H = {}
    for t, i, a, b, v in rows:
        n = (b in moi and a not in moi) - (b in cu and a not in cu)
        r = (a in moi and b not in moi) - (a in cu and b not in cu)
        if n or r:
            x = H.setdefault(str(int(t) // HOUR * HOUR), {}).setdefault(i, [0, 0])
            x[0] += n * v
            x[1] += r * v
    return H


def cong(st, H, D=None):
    """Cộng phần bù vào sổ. Chỉ sửa giờ, ngày và coin đã có trong sổ, không tạo ra ngày mới."""
    for h, d in H.items():
        for i, (n, r) in d.items():
            if h in st["hours"] and i in st["upto"] and int(h) + HOUR > st.get("since", {}).get(i, 0):
                x = st["hours"][h].setdefault(i, [0, 0])
                x[0], x[1] = max(0, x[0] + n), max(0, x[1] + r)
    for d, x in (D or {}).items():
        for i, v in x.items():
            if st["days"].get(d, {}).get(i) is not None:
                st["days"][d][i] += v


def don(st, moi):
    """Ví vừa nhận ra là của sàn thì không còn là cá voi hay người mua."""
    st["whales"] = [w for w in st["whales"] if w[5].lower() not in moi and (len(w) < 8 or (w[7] or "").lower() not in moi)]
    for d, x in st["wallets"].items():
        st["wallets"][d] = {k: v for k, v in x.items() if k.split("|")[1].lower() not in moi}
    st["book"] = {a: w for a, w in st.get("book", {}).items() if a.lower() not in moi}


def ca():
    """Lệnh lớn của các ví vừa thêm, trong những ngày trước khi đổi danh sách, cùng kiểu với sổ "whales" của onchain.py."""
    return json.loads(gzip.decompress(GOI.read_bytes())).get("ca", []) if GOI.exists() else []


def lam_lai(st):
    for k in ("hours", "days", "wallets", "upto", "since"):
        st[k] = {}
    st["whales"], st["seg"] = [], []


def chuyen(st, moi, doc_lenh, say=print):
    """Đưa sổ sang danh sách `moi`. doc_lenh(khối đầu, khối cuối, {ví}) -> rows, chỉ dùng cho đoạn từ lúc đóng gói tới khối đã đọc."""
    ky = chu_ky(moi)
    if st.get("san") == ky:
        return
    if st["days"]:
        try:
            G = json.loads(gzip.decompress(GOI.read_bytes()))
            if G["toi"] != ky or st.get("san", G["tu"]) != G["tu"]:
                raise ValueError("gói bù không đúng danh sách")
            cu = {a for a in moi if a not in set(G["them"])}
            H = bu_lenh(doc_lenh(G["khoi"] + 1, st["last"], set(G["them"])), cu, moi) if st["last"] > G["khoi"] else {}
            cong(st, G["gio"], G["ngay"])
            cong(st, H)
            cuoi, nay = max(G["ngay"]), max(st["days"])
            for d in [d for d in st["days"] if cuoi < d < nay]:   # ngày trọn sau khi đóng gói: chưa có số dư của ví mới, để trống
                del st["days"][d]
            don(st, moi)
            say(f"  danh sách ví sàn: thêm {len(G['them'])} ví, đã bù sổ cũ")
        except Exception as e:
            say(f"  danh sách ví sàn đổi, không bù được ({type(e).__name__} {str(e)[:60]}): sổ nạp rút bắt đầu lại")
            lam_lai(st)
    st["san"] = ky
