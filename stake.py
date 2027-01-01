"""Solana: cộng SOL trong các tài khoản stake theo người có quyền rút, chụp một lần mỗi ngày ngay sau nửa đêm UTC.

Chạy ở job riêng của web.yml (khoảng 7 phút) nên không giữ chân việc đăng trang. Kết quả nằm trong bộ nhớ đệm, chup.py đọc ở lượt chạy sau.
Chỉ có SOL đang stake (khoảng 65% nguồn cung); SOL để không trong ví thì không có danh sách miễn phí nào đủ.
Thiếu dù chỉ một validator thì bỏ cả lần chụp, vì phần thiếu sẽ hiện thành xả giả.

python stake.py can   -> in "stake=1" khi hôm nay chưa chụp và còn trong giờ cho phép
python stake.py       -> chụp
"""
import base64
import gzip
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DAY, SLACK = 86400, 3 * 3600
NODE, PROG = "https://api.mainnet-beta.solana.com", "Stake11111111111111111111111111111111111111"
F = Path("cache_stake/sol.json")
TOP, SPREAD, NHO = 3000, 200, 10            # số chủ giữ lại; chủ rải tiền qua chừng này validator là quỹ stake chung; số ngày nhớ validator đã tắt


def rpc(m, p, tries=7):
    q = urllib.request.Request(NODE, json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(),
                               {"content-type": "application/json", "accept-encoding": "gzip", "user-agent": "Mozilla/5.0"})
    why = ""
    for k in range(tries):
        try:
            with urllib.request.urlopen(q, timeout=90) as r:
                b = r.read()
                x = json.loads(gzip.decompress(b) if r.headers.get("content-encoding") == "gzip" else b)
            if "result" in x:
                return x["result"]
            why = str(x.get("error"))[:80]
        except (OSError, ValueError, EOFError) as e:
            why = f"{type(e).__name__} {str(e)[:60]}"
        if k < tries - 1:
            time.sleep(6 * (k + 1))
    raise RuntimeError(f"{m}: {why}")


def gom(accs, W, S, v):
    """Cộng một validator vào W {chủ: lamport} và S {chủ: số validator}."""
    here = set()
    for a in accs:
        o = base64.b64decode(a["account"]["data"][0])
        W[o] = W.get(o, 0) + a["account"]["lamports"]
        here.add(o)
    for o in here:
        S[o] = S.get(o, 0) + 1


def scan(old, now, nap=.28):
    V = rpc("getVoteAccounts", [])
    V = V["current"] + V["delinquent"]
    d = int(now // DAY)
    seen = {k: x for k, x in old.get("v", {}).items() if x >= d - NHO}            # validator vừa tắt vẫn còn tiền chưa rút
    seen.update({x["votePubkey"]: d for x in V if x["activatedStake"]})
    W, S = {}, {}
    for v in seen:
        gom(rpc("getProgramAccounts", [PROG, {"encoding": "base64", "dataSlice": {"offset": 44, "length": 32},
                                              "filters": [{"dataSize": 200}, {"memcmp": {"offset": 124, "bytes": v}}]}]), W, S, v)
        time.sleep(nap)
    tot, net = sum(W.values()) / 1e9, sum(x["activatedStake"] for x in V) / 1e9
    if not .97 * net <= tot <= 1.15 * net:
        raise RuntimeError(f"tổng {tot:.0f} SOL không khớp số của mạng {net:.0f}")
    import chup
    san = json.loads(Path(__file__).with_name("vi_san.json").read_text("utf-8"))
    L, K = {}, {}
    for o in sorted(W, key=lambda o: -W[o])[:TOP]:
        a = chup.to58(o)
        L[a] = round(W[o] / 1e9, 4)
        if k := "san" if a in san else "hd" if S[o] >= SPREAD or not chup.curve(a) else "":
            K[a] = k
    return {"d": int(now // DAY) - 1, "t": now, "w": L, "k": K, "v": seen, "tot": round(tot), "n": len(W)}


def main(arg=""):
    now = time.time()
    old = json.loads(F.read_text("utf-8")) if F.exists() else {}
    need = now % DAY <= SLACK and old.get("d") != int(now // DAY) - 1
    if arg == "can":
        return print(f"stake={int(need)}")
    if not need:
        return print("  stake Solana: hôm nay không cần chụp")
    x = scan(old, now)
    F.parent.mkdir(exist_ok=True)
    F.write_text(json.dumps(x, separators=(",", ":")), "utf-8")
    print(f"  stake Solana: {x['n']} chủ, {x['tot'] / 1e6:.1f} triệu SOL, {len(x['v'])} validator, {time.time() - now:.0f}s")


if __name__ == "__main__":
    main(*sys.argv[1:2])
