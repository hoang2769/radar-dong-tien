"""Hồ sơ từng ví: lần ngược ví gốc đứng sau lệnh nạp lên sàn, và phân loại theo số đo được.

Khi nạp lên sàn, tiền đi: ví của người dùng -> ví nạp do sàn cấp -> ví của sàn. Nhìn vào ví sàn chỉ thấy
ví nạp, nên phải tìm thêm một bước xem ai đã gửi tiền vào ví nạp đó.
"""
MIN_TRACE = 20_000          # USD, lệnh nhỏ hơn thì không lần ngược
WHALE_BAL, SUPER_BAL = 1e6, 5e7


def trace(rows, logs, owner, info):
    """Ghi vào mỗi lệnh nạp r["src"] (ví gốc) hoặc r["from"] (tên sàn, khi tiền đến thẳng từ một sàn khác).

    logs: các lần chuyển token vào những ví nạp. Lấy bên gửi nhiều nhất của đúng token đó trước lúc sàn gom."""
    came = {}
    for x in logs:
        if len(x["topics"]) != 3:
            continue
        cid, _, dec = info[x["address"].lower()]
        came.setdefault(("0x" + x["topics"][2][26:], cid), []).append(
            (int(x["blockNumber"], 16), x["topics"][1], int(x["data"], 16) / 10 ** dec))
    for r in rows:
        if not r["in"]:
            continue
        by = {}
        for b, a, v in came.get((r["w"], r["id"]), ()):
            if b <= r["b"]:
                by[a] = by.get(a, 0) + v
        if not by:
            continue
        a = max(by, key=by.get)
        if a in owner:
            r["from"] = owner[a]
        else:
            r["src"] = "0x" + a[26:]


def record(book, rows, price):
    """Cộng dồn theo ví: {ví: {"d": {ngày: [nạp, rút, số lần nạp, số lần rút]}, "x": [sàn], "t": {token: ròng USD}}}."""
    for r in rows:
        usd = r["x"] * price.get(r["id"], 0)
        if usd < MIN_TRACE or r.get("from"):
            continue
        w = book.setdefault(r.get("src") or r["w"], {"d": {}, "x": [], "t": {}})
        d = w["d"].setdefault(str(r["t"] // 86400), [0, 0, 0, 0])
        k = 0 if r["in"] else 1
        d[k] += round(usd)
        d[k + 2] += 1
        if r["ex"] not in w["x"]:
            w["x"].append(r["ex"])
        w["t"][r["id"]] = round(w["t"].get(r["id"], 0) + (-usd if r["in"] else usd))


def mot_lan(L):
    """Mỗi giao dịch chỉ ghi một lần. Cùng giao dịch, token, chiều và ví mà có hai mốc giờ là bị đọc hai lượt: giữ lượt đầu.

    Nhiều dòng cùng một mốc giờ là một giao dịch có nhiều chặng, giữ đủ. L: [[giây, token, chiều, usd, sàn, ví, tx, …]]"""
    t0 = {}
    for r in L:
        k = r[6], r[1], r[2], r[5]
        t0[k] = min(t0.get(k, r[0]), r[0])
    return [r for r in L if r[0] == t0[r[6], r[1], r[2], r[5]]]


def prune(book, today, days=30, keep=4000):
    """Chỉ giữ 30 ngày và các ví có tổng nạp rút lớn nhất."""
    for w in book.values():
        w["d"] = {d: v for d, v in w["d"].items() if int(d) > today - days}
    L = sorted((a for a in book if book[a]["d"]), key=lambda a: -sum(v[0] + v[1] for v in book[a]["d"].values()))[:keep]
    return {a: book[a] for a in L}


def stats(w):
    i, o, ni, no = (sum(v[k] for v in w["d"].values()) for k in range(4))
    return {"i": i, "o": o, "ni": ni, "no": no, "days": len(w["d"]), "x": w["x"], "t": w["t"]}


def looks_mm(s):
    """Suy đoán, không phải sự thật: nạp và rút đều nhiều lần, gần cân bằng, qua từ 2 sàn trở lên.
    Thử trên 33 giờ dữ liệu: bắt được cả Wintermute và Jump Trading, không nhầm ví nào đã biết tên khác."""
    return (s["ni"] >= 3 and s["no"] >= 3 and s["ni"] + s["no"] >= 10 and len(s["x"]) >= 2
            and min(s["i"], s["o"]) >= .3 * max(s["i"], s["o"]))


def looks_house(s):
    """Suy đoán: chuyển rất nhiều tiền mà chỉ qua đúng một sàn thì có thể là ví chưa công bố của chính sàn đó."""
    return len(s["x"]) == 1 and s["ni"] + s["no"] >= 5 and s["i"] + s["o"] >= 2e7


def size(bal):
    return 2 if bal >= SUPER_BAL else 1 if bal >= WHALE_BAL else 0
