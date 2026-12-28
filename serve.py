#!/usr/bin/env python3
"""Mở Radar dòng tiền trên máy bạn:  python3 serve.py  ->  http://localhost:8787
Mỗi lần mở trang: giá lấy ngay, chỉ số cũ hơn 10 phút được tính lại ở nền (1-2 phút).
Khi không ai mở trang vẫn tự cập nhật mỗi 4 giờ. Chỉ máy này truy cập được."""
import argparse, functools, http.server, json, threading, time, webbrowser
import collect

ST = {"busy": False, "error": None}
LOCK = threading.Lock()


def refresh(tokens):
    with LOCK:
        if ST["busy"]:
            return
        ST.update(busy=True, error=None)

    def run():
        try:
            collect.build(tokens)
        except Exception as e:
            ST["error"] = str(e)
            print("LỖI:", e)
        finally:
            ST["busy"] = False
    threading.Thread(target=run, daemon=True).start()


class H(http.server.SimpleHTTPRequestHandler):
    tokens, port = 500, 8787

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def local(self):
        return self.headers.get("Host") in (f"localhost:{self.port}", f"127.0.0.1:{self.port}")

    def reply(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        if self.path == "/api/status":
            return self.reply(200, {"app": "radar", **ST})
        super().do_GET()

    def do_POST(self):
        # Header riêng: trang web lạ không thể tự gọi lệnh cập nhật
        if not self.local() or self.headers.get("X-Radar") != "1" or self.path != "/api/refresh":
            return self.send_error(403)
        refresh(self.tokens)
        self.reply(202, {"app": "radar", **ST})

    def log_message(self, *a):
        pass


def age():
    try:
        return time.time() - json.loads((collect.OUT / "radar.json").read_text("utf-8"))["built"] / 1000
    except (OSError, ValueError, KeyError):
        return float("inf")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--tokens", type=int, default=500)
    ap.add_argument("--hours", type=float, default=4, help="chu kỳ tự cập nhật; 0 = tắt")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    H.tokens, H.port = a.tokens, a.port
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port),
                                          functools.partial(H, directory=str(collect.ROOT / "web")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://localhost:{a.port}"
    print(f"Radar dòng tiền: {url}   (Ctrl+C để dừng)")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        while True:
            # Khi lỗi, đợi hết chu kỳ kiểm tra (10 phút) rồi mới thử lại
            if a.hours and age() > a.hours * 3600:
                refresh(a.tokens)
            time.sleep(600)
    except KeyboardInterrupt:
        print("\nĐã dừng.")


if __name__ == "__main__":
    main()
