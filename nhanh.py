"""Đăng nhanh: lần đẩy chỉ sửa giao diện thì dùng lại số liệu của bản đang chạy, khỏi tải lại từ đầu.

Chỉ nhận khi chắc chắn: mọi tệp đổi đều thuộc giao diện hay tài liệu, và bản trước do chính nhánh main tạo ra chưa quá LAU giờ.
Không chắc điều gì thì trả lời "0" và lượt chạy đi đường đầy đủ như cũ. Số liệu cũ vẫn mang giờ cũ nên trang không nhận nhầm là mới.
"""
import io
import json
import os
import re
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

LAU, MAX = 2, 200 << 20
OK = re.compile(r"^(web/(?!data/).+|maychu/.+|[^/]+\.md)$")
CAN = ("radar.json", "onchain.json", "gom.json", "holders.json", "verify.json")      # thiếu một tệp là bản trước hỏng


def chi_giao_dien(files):
    """Danh sách tệp đổi -> có được đi đường nhanh không. GitHub chỉ trả tối đa 300 tệp, nhiều hơn thì không chắc."""
    return 0 < len(files) < 300 and any(f.startswith("web/") for f in files) and all(OK.match(f) for f in files)


def chon(arts, now):
    """Bản đăng mới nhất của nhánh main còn đủ mới."""
    L = [a for a in arts if not a["expired"] and (a.get("workflow_run") or {}).get("head_branch") == "main"]
    a = max(L, key=lambda a: a["created_at"], default=None)
    t = a and datetime.fromisoformat(a["created_at"].replace("Z", "+00:00"))
    return a if a and (now - t).total_seconds() < LAU * 3600 else None


def bung(raw, out):
    """Lấy riêng thư mục data trong gói đã đăng, ghi vào out. Chỉ nhận tệp thường nằm trong data."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z, tarfile.open(fileobj=io.BytesIO(z.read("artifact.tar"))) as t:
        tmp = out.with_name("data-moi")
        shutil.rmtree(tmp, ignore_errors=True)
        size = 0
        for m in t:
            p = Path(m.name)
            k = [x for x in p.parts if x != "."]
            if not m.isfile() or len(k) < 2 or k[0] != "data" or ".." in k:
                continue
            size += m.size
            if size > MAX:
                raise ValueError("gói lớn bất thường")
            f = tmp.joinpath(*k[1:])
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(t.extractfile(m).read())
    for f in CAN:
        json.loads((tmp / f).read_text("utf-8"))
    shutil.rmtree(out, ignore_errors=True)
    tmp.rename(out)


class Khong(urllib.request.HTTPRedirectHandler):
    """Gói nằm ở kho khác: theo đường dẫn đã ký mà không gửi kèm khóa GitHub."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return urllib.request.Request(newurl)


def api(path):
    u = f"{os.environ.get('GITHUB_API_URL', 'https://api.github.com')}/repos/{os.environ['GITHUB_REPOSITORY']}/{path}"
    r = urllib.request.Request(u, headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json"})
    with urllib.request.build_opener(Khong).open(r, timeout=60) as x:
        return x.read()


def chay(out):
    ev = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text("utf-8"))
    a, b = ev.get("before") or "", ev.get("after") or ""
    if os.environ.get("GITHUB_EVENT_NAME") != "push" or not a.strip("0") or ev.get("forced"):
        return "không phải lần đẩy thường"
    # So với bản đang chạy chứ không so với lần đẩy trước: lần đẩy trước có thể đã bị hàng đợi bỏ qua
    art = chon(json.loads(api("actions/artifacts?name=github-pages&per_page=30"))["artifacts"], datetime.now(timezone.utc))
    if not art:
        return "chưa có bản trước đủ mới"
    c = json.loads(api(f"compare/{art['workflow_run']['head_sha']}...{b}"))
    f = [x["filename"] for x in c.get("files", [])] + [x["previous_filename"] for x in c.get("files", []) if x.get("previous_filename")]
    if c.get("status") != "ahead" or not chi_giao_dien(f):
        return "có đổi ngoài giao diện"
    bung(api(f"actions/artifacts/{art['id']}/zip"), out)
    return ""


if __name__ == "__main__":
    try:
        ly = chay(Path(__file__).parent / "web" / "data")
    except Exception as e:       # đường nhanh hỏng thì đi đường đầy đủ, không được chặn việc đăng
        ly = f"{type(e).__name__} {str(e)[:80]}"
    print("Đăng nhanh: dùng lại số liệu của bản trước" if not ly else f"Chạy đầy đủ: {ly}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as o:
            o.write(f"co={0 if ly else 1}\n")
    sys.exit(0)
