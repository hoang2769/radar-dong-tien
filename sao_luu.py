"""Sao lưu mỗi ngày các lịch sử mà web tự gom và không tải lại được.

Bình thường các tệp này chỉ nằm trong bộ nhớ đệm của GitHub Actions, có thể bị xóa bất cứ lúc nào. Mỗi ngày một gói
sl-<ngày>.tar.gz được đưa lên bản phát hành "sao-luu" của kho mã. Giữ 14 ngày gần nhất và gói đầu tiên của mỗi tháng.

  python sao_luu.py lay         đầu mỗi lượt: tệp nào thiếu hay hỏng trong cache/ thì lấy lại từ gói mới nhất
  python sao_luu.py goi <thư mục>   sau khi tải số liệu: hôm nay chưa có gói thì gói lại
  python sao_luu.py dang <thư mục>  đưa gói lên, tải về so mã, rồi dọn gói cũ (cần quyền ghi)

Chỉ các tệp trong GIU được sao lưu: toàn số liệu thị trường và địa chỉ ví công khai. Không thêm alerts.json vào đây,
vì tệp đó chứa danh sách coin và ví mà chủ web theo dõi.
"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GIU = ("oi_history.json", "etf.json", "exflow.json", "hlhist.json", "chainbal.json", "holders.json", "gom.json", "rank.json", "near.json", "chup.json", "chup_bsc.json",
       "supply.json", "majors.json", "lab_state.json", "view_state.json", "so_gia.json", "soi_chainlink.json")
KHO, NHAN = "hoang2769/radar-dong-tien", "sao-luu"
TEN = re.compile(r"sl-(\d{4}-\d\d-\d\d)\.tar\.gz")
NGAY = 14
LOI_TUA = "Lịch sử số liệu của KBA Crypto, sao lưu tự động mỗi ngày. Cách lấy lại nằm ở đầu tệp sao_luu.py."


class Hong(Exception):
    pass


def tai(url, raw=False):
    """None khi nguồn nói rõ là không có; lỗi khác thì thử lại rồi ném ra."""
    h = {"User-Agent": "Mozilla/5.0", "Accept": "application/octet-stream" if raw else "application/vnd.github+json"}
    if url.startswith("https://api.github.com/") and not raw and os.environ.get("GITHUB_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=120) as r:
                b = r.read()
                return b if raw else json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if k == 3:
                raise
        except (OSError, ValueError):
            if k == 3:
                raise
        time.sleep(3 * (k + 1))


def ban(tai=tai):
    """{ngày: {"u": địa chỉ tải, "h": mã SHA-256, "f": {tệp: số byte}}}, từ cũ tới mới. Gói chưa có mã trong mục lục thì chưa đăng xong, bỏ qua."""
    r = tai(f"https://api.github.com/repos/{KHO}/releases/tags/{NHAN}")
    if r is None:
        return {}
    m = re.search(r"```json\n(.*?)\n```", r.get("body") or "", re.S)
    ML = json.loads(m[1]) if m else {}
    co = {x[1]: a["browser_download_url"] for a in r["assets"] if (x := TEN.fullmatch(a["name"]))}
    return {d: {"u": co[d], **ML[d]} for d in sorted(co) if d in ML}


def doc(b, ma=None):
    """Mở gói, trả {tệp: nội dung}. Chỉ nhận tệp trong GIU và phải là JSON đọc được."""
    if ma and hashlib.sha256(b).hexdigest() != ma:
        raise Hong("gói tải về không khớp mã")
    out = {}
    with tarfile.open(fileobj=io.BytesIO(b), mode="r:gz") as t:
        for m in t:
            if m.isfile() and m.name in GIU:
                x = t.extractfile(m).read()
                json.loads(x)
                out[m.name] = x
    return out


def lanh(p):
    try:
        json.loads(p.read_bytes())
        return True
    except (OSError, ValueError):
        return False


def lay(cache, tai=tai):
    """Lấy lại tệp thiếu hay hỏng. Có gói mà không tải được thì ném lỗi, để lượt chạy dừng thay vì bắt đầu một lịch sử mới từ số không."""
    thieu = [n for n in GIU if not lanh(cache / n)]
    if not thieu:
        return []
    B = ban(tai)
    if not B:
        return []
    x = list(B.values())[-1]
    F = doc(tai(x["u"], True) or b"", x["h"])
    cache.mkdir(parents=True, exist_ok=True)
    lai = [n for n in thieu if n in F]
    for n in lai:
        if (cache / n).exists():
            (cache / n).replace(cache / (n + ".hong"))
        (cache / n).write_bytes(F[n])
    return lai


def goi(cache, dich, ngay):
    """Đóng gói các tệp đọc được. Trả {tệp: số byte}."""
    F = {n: (cache / n).read_bytes() for n in GIU if lanh(cache / n)}
    if not F:
        return {}
    dich.mkdir(parents=True, exist_ok=True)
    with tarfile.open(dich / f"sl-{ngay}.tar.gz", "w:gz", compresslevel=6) as t:
        for n, b in F.items():
            i = tarfile.TarInfo(n)
            i.size, i.mtime = len(b), int((cache / n).stat().st_mtime)
            t.addfile(i, io.BytesIO(b))
    return {n: len(b) for n, b in F.items()}


def nhac(B, hom_nay):
    """Điều người xem cần biết: đã lâu không sao lưu được, hoặc một lịch sử bỗng ngắn đi hay biến mất."""
    out, D = [], list(B)
    if not D:
        return out
    cach = (time.mktime(time.strptime(hom_nay, "%Y-%m-%d")) - time.mktime(time.strptime(D[-1], "%Y-%m-%d"))) / 86400
    if cach >= 3:
        out.append(f"Sao lưu lịch sử: gói gần nhất đã {cach:.0f} ngày")
    if len(D) > 1:
        a, b = B[D[-2]]["f"], B[D[-1]]["f"]
        ngan = [n for n in a if b.get(n, 0) < a[n] * .5]
        if ngan:
            out.append("Sao lưu lịch sử: ngắn đi bất thường ở " + ", ".join(ngan))
    return out


def giu(D):
    """Các ngày được giữ: 14 gói mới nhất và gói đầu tiên của mỗi tháng."""
    D = sorted(D)
    dau = {}
    for d in D:
        dau.setdefault(d[:7], d)
    return set(D[-NGAY:]) | set(dau.values())


def gh(*a, vao=None):
    return subprocess.run(["gh", *a, "-R", KHO], check=True, input=vao, text=True, capture_output=True).stdout


def dang(nguon, tai=tai, gh=gh):
    p = next(Path(nguon).glob("sl-*.tar.gz"))
    ngay, b = TEN.fullmatch(p.name)[1], p.read_bytes()
    F = doc(b)
    r = tai(f"https://api.github.com/repos/{KHO}/releases/tags/{NHAN}")
    if r is None:
        gh("release", "create", NHAN, "--title", "Sao lưu lịch sử số liệu", "--notes", LOI_TUA, "--latest=false")
    B = ban(tai) if r else {}
    gh("release", "upload", NHAN, str(p), "--clobber")
    ma = hashlib.sha256(b).hexdigest()
    u = f"https://github.com/{KHO}/releases/download/{NHAN}/{p.name}"
    doc(tai(u, True) or b"", ma)                           # tải về đọc lại được mới tính là đã sao lưu
    ML = {d: {"h": x["h"], "f": x["f"]} for d, x in B.items()} | {ngay: {"h": ma, "f": {n: len(x) for n, x in F.items()}}}
    con = giu(ML)
    gh("release", "edit", NHAN, "--notes-file", "-", vao=LOI_TUA + "\n\n```json\n" + json.dumps({d: ML[d] for d in sorted(con)}, separators=(",", ":")) + "\n```\n")
    for d in sorted(set(ML) - con):
        gh("release", "delete-asset", NHAN, f"sl-{d}.tar.gz", "--yes")
    return ngay, len(b), len(F)


def main(viec, *a):
    cache, nay = ROOT / "cache", time.strftime("%Y-%m-%d", time.gmtime())
    if viec == "lay":
        print("Lấy lại từ bản sao lưu:", ", ".join(lay(cache)) or "không cần")
    elif viec == "goi":
        B = ban()
        if nay not in B:
            F = goi(cache, Path(a[0]), nay)
            print("Đã gói", ", ".join(f"{n} {b / 1e6:.1f} MB" for n, b in F.items()))
            if F and (o := os.environ.get("GITHUB_OUTPUT")):
                with open(o, "a") as f:
                    f.write("co=1\n")
        r = ROOT / "web" / "data" / "radar.json"
        if (N := nhac(B, nay)) and r.exists():
            d = json.loads(r.read_text("utf-8"))
            d["warn"] += N
            r.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), "utf-8")
    elif viec == "dang":
        print("Đã sao lưu ngày %s: %d byte, %d tệp" % dang(a[0]))


if __name__ == "__main__":
    main(*sys.argv[1:])
