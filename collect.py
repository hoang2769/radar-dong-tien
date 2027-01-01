#!/usr/bin/env python3
"""Tải dữ liệu công khai, tính chỉ số, ghi ra web/data/*.json. Chỉ cần Python 3.9+.

  python3 collect.py              # mọi token đủ lớn (khoảng 350)
  python3 collect.py --tokens 100
Tùy chọn: đặt biến môi trường COINGECKO_KEY (key Demo miễn phí) để tải nhanh hơn.
"""
import traceback
import argparse, base64, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
import metrics as M
import onchain

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
OUT, CACHE = ROOT / "web" / "data", ROOT / "cache"
CG, BN = "https://api.coingecko.com/api/v3", "https://data-api.binance.vision/api/v3"
SECTORS = [("layer-1", "Layer 1"), ("layer-2", "Layer 2"),
           ("decentralized-finance-defi", "DeFi"), ("decentralized-exchange", "Sàn phi tập trung"),
           ("decentralized-perpetuals", "Perpetuals"), ("exchange-based-tokens", "Token sàn"),
           ("meme-token", "Meme"), ("artificial-intelligence", "AI"),
           ("real-world-assets-rwa", "Tài sản thực (RWA)"), ("infrastructure", "Hạ tầng"),
           ("depin", "DePIN"), ("oracle", "Oracle"), ("gaming", "Game"),
           ("privacy", "Riêng tư"), ("storage", "Lưu trữ")]
EXCLUDE = ["stablecoins", "tokenized-products", "wrapped-tokens", "bridged-tokens"]
EXCHANGES = [("binance", "Binance"), ("bybit_spot", "Bybit"), ("gate", "Gate"),
             ("okex", "OKX"), ("gdax", "Coinbase")]
FUTURES = [("binance_futures", "Binance"), ("bybit", "Bybit"), ("gate_futures", "Gate"),
           ("okex_swap", "OKX"), ("bitget_futures", "Bitget")]
PERPS = [("hyperliquid", "Hyperliquid"), ("lighter", "Lighter"), ("aster", "Aster"),
         ("apex-omni", "ApeX"), ("grvt_futures", "GRVT")]
DEX_NAMES = {"aero-protocol": "Aerodrome", "pancakeswap": "PancakeSwap"}
ETFS = ["BTC", "ETH", "SOL", "XRP", "DOGE", "LINK", "LTC", "HBAR", "AVAX", "DOT"]
SOSO = "https://openapi.sosovalue.com/openapi/v1"
SERIES_DAYS = 180
PAGES = 5              # số trang bảng vốn hóa, mỗi trang 250 coin
MIN_MC, MIN_VOL = 1e7, 5e5   # coin nhỏ hoặc ít người mua bán hơn mức này thì bỏ, vì khó mua bán thật
CORE = 200             # logo của nhóm này nằm sẵn trong trang, còn lại tải khi cần
OKX, GATE = "https://www.okx.com/api/v5/market", "https://api.gateio.ws/api/v4/spot"
BITGET, KUCOIN = "https://api.bitget.com/api/v2/spot/market", "https://api.kucoin.com/api/v1"


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


HUNG = {}  # máy chủ nào đang treo trong lượt chạy này


def get(url, tries=7):
    host = url.split("/")[2]
    if HUNG.get(host, 0) >= 2:
        raise TimeoutError(f"{host} đang treo, bỏ qua ở lượt này")
    head = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    if url.startswith(CG) and os.environ.get("COINGECKO_KEY"):
        head["x-cg-demo-api-key"] = os.environ["COINGECKO_KEY"]
    if url.startswith(SOSO):
        head["x-soso-api-key"] = soso_key()
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (418, 429) and e.code < 500 or n == tries - 1:
                raise
            try:
                wait = float(e.headers.get("Retry-After") or 0)
            except ValueError:
                wait = 0
            wait = min(max(wait, 15 if e.code == 429 else 3 * (n + 1)), 90)
            if e.code == 429:
                say(f"  nguồn giới hạn tốc độ, chờ {wait:.0f}s")
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
                HUNG[host] = HUNG.get(host, 0) + 1
            if n == tries - 1 or HUNG.get(host, 0) >= 2:
                raise
            time.sleep(3 * (n + 1))


def soso_key():
    """Key ETF: biến môi trường SOSOVALUE_KEY, hoặc file sosovalue_key.txt cạnh collect.py."""
    f = ROOT / "sosovalue_key.txt"
    return os.environ.get("SOSOVALUE_KEY") or (f.read_text("utf-8").strip() if f.exists() else "")


def markets(**kw):
    q = dict(vs_currency="usd", per_page=250, page=1, price_change_percentage="24h,7d,30d,1y")
    return get(f"{CG}/coins/markets?" + urllib.parse.urlencode({**q, **kw}))


def universe(warn):
    """Bảng vốn hóa nhiều trang. Trang sau hỏng thì dùng bản lưu dưới 6 giờ, giá lúc đó lệch ít."""
    out = []
    for p in range(1, PAGES + 1):
        f = CACHE / f"markets{p}.json"
        try:
            rows = markets(page=p)
            CACHE.mkdir(exist_ok=True)
            f.write_text(json.dumps(rows), "utf-8")
        except Exception as e:
            if p <= 3:
                raise
            if not f.exists() or time.time() - f.stat().st_mtime > 6 * 3600:
                warn.append(f"Coin vốn hóa nhỏ (trang {p}): không tải được ({e})")
                continue
            rows = json.loads(f.read_text("utf-8"))
            old = round((time.time() - f.stat().st_mtime) / 60)
            if old > 30:
                warn.append(f"Coin vốn hóa nhỏ (trang {p}): dùng số của {old} phút trước")
        out += rows
    seen = {}
    for c in out:              # coin nhảy hạng giữa hai lần gọi có thể hiện ở cả hai trang
        seen.setdefault(c["id"], c)
    return list(seen.values())


def big_enough(c):
    return (c.get("market_cap") or 0) >= MIN_MC and (c.get("total_volume") or 0) >= MIN_VOL


def sector_members(warn):
    """Danh sách token theo ngành; ít đổi nên nhớ tạm 7 ngày, từng ngành một."""
    CACHE.mkdir(exist_ok=True)
    f = CACHE / "sectors.json"
    old = json.loads(f.read_text("utf-8")) if f.exists() else {}
    fresh = 0
    for cid in [c for c, _ in SECTORS] + EXCLUDE:
        if cid in old and old[cid].get("p") and time.time() - old[cid]["t"] < 7 * 86400:
            continue
        if old.get(cid, {}).get("p") and fresh >= 3:
            continue                   # đã có bản cũ thì mỗi lượt chỉ làm mới 3 nhóm, khỏi chờ giới hạn tốc độ
        try:
            fresh += 1
            rows = markets(category=cid)
            for p in (2, 3):           # nhóm đông thì đọc tiếp tới khi hết coin đủ lớn
                if len(rows) < 250 * (p - 1) or (rows[-1].get("market_cap") or 0) < MIN_MC:
                    break
                rows += markets(category=cid, page=p)
            old[cid] = {"t": time.time(), "p": 1, "ids": [c["id"] for c in rows]}
            say("  ngành", cid, len(old[cid]["ids"]))
            f.write_text(json.dumps(old), "utf-8")
        except Exception as e:
            if cid in EXCLUDE and cid not in old:
                raise RuntimeError(f"Không tải được nhóm loại trừ {cid}: {e}")
            warn.append(f"Ngành {cid}: không tải được, " + ("dùng bản cũ" if cid in old else "bỏ qua"))
    return {k: set(v["ids"]) for k, v in old.items()}


def exchange_volumes(which, btc, last, warn):
    """Khối lượng mỗi ngày của từng sàn (USD), 90 ngày. Nguồn ghi bằng BTC, mốc 00:00 UTC
    là 24 giờ trước đó, nên điểm ngày D+1 thuộc về ngày D và nhân giá BTC đóng cửa ngày D."""
    CACHE.mkdir(exist_ok=True)
    f = CACHE / "exchanges.json"
    old = json.loads(f.read_text("utf-8")) if f.exists() else {}
    out, busy = [], False
    for eid, name in which:
        # Đang bị giới hạn tốc độ mà đã có bản cũ thì để lượt sau tải, không bắt cả trang chờ
        if old.get(eid, {}).get("day") != last and not (busy and eid in old):
            try:
                pts = get(f"{CG}/exchanges/{eid}/volume_chart?days=90", 2 if eid in old else 7)
                old[eid] = {"day": last, "pts": [[int(t), float(v)] for t, v in pts]}
                f.write_text(json.dumps(old), "utf-8")
            except Exception as e:
                busy = True
                warn.append(f"Khối lượng sàn {name}: không tải được" + (", dùng bản cũ" if eid in old else ""))
        if eid in old:
            m = {t // M.DAY * M.DAY - M.DAY: v for t, v in old[eid]["pts"]}
            days = [last - M.DAY * i for i in range(89, -1, -1)]
            out.append({"id": eid, "name": name,
                        "v": [round(m[d] * btc[d]) if d in m and d in btc else None for d in days]})
    return out


def dex_volumes(rows, protocols, last, top=5):
    """Khối lượng DEX mỗi ngày, 90 ngày: các DEX lớn nhất, phần còn lại gộp vào "Khác".
    Các phiên bản của cùng một DEX (Uniswap V2, V3, V4) được cộng làm một."""
    fam = {}
    for p in protocols:
        if p.get("category") == "Dexs":
            par = p.get("parentProtocol") or ""
            slug = par.split("#")[-1]
            fam[p["name"]] = DEX_NAMES.get(slug) or slug.replace("-", " ").title() if par else p["name"]
    days = [last - M.DAY * i for i in range(89, -1, -1)]
    m = {t * 1000: v for t, v in rows}
    tot = {}
    for i, d in enumerate(days):
        for name, v in m.get(d, {}).items():
            if name in fam:
                tot.setdefault(fam[name], [0] * 90)[i] += v or 0
    big = sorted(tot, key=lambda k: -sum(tot[k][-30:]))
    out = [{"name": k, "v": [round(x) for x in tot[k]]} for k in big[:top]]
    if big[top:]:
        out.append({"name": "Khác", "v": [round(sum(tot[k][i] for k in big[top:])) for i in range(90)]})
    return out


def perp_owner(x, by_sym, ids):
    """Token thật của một hợp đồng. CoinGecko hay gắn nhầm mã: 1000SHIB thành coin riêng "1000shib",
    PUMP của Binance thành "pumpbtc-2". Chỉ đổi khi cùng ký hiệu và giá khớp trong 8%."""
    if x["coin_id"] in ids:
        return x["coin_id"], ids[x["coin_id"]]
    base, p = x["base"].upper(), float((x.get("converted_last") or {}).get("usd") or 0)
    m = re.fullmatch(r"(1000000|10000|1000|1M)?(.+?)(1000)?", base)
    k = {None: 1, "1M": 1e6}.get(m[1]) or float(m[1])
    for s, q in ((base, 1), (m[2], k * (1000 if m[3] else 1))):
        t = by_sym.get(s)
        if t and p and abs(p / q / t["current_price"] - 1) <= .08:
            return t["id"], s
    return x["coin_id"], x["base"]


def perp_summary(by_ex, min_oi=1e6, coins=()):
    """Gộp hợp đồng vĩnh cửu theo token. by_ex: {tên sàn: danh sách hợp đồng}.
    Funding là phần trăm mỗi kỳ (4 hoặc 8 giờ tùy hợp đồng), bình quân theo hợp đồng mở."""
    out, by_sym = {}, {c["symbol"].upper(): c for c in coins if c.get("current_price")}
    ids = {c["id"]: c["symbol"].upper() for c in coins}
    for rows in by_ex.values():
        for x in rows:
            if x.get("contract_type") != "perpetual" or not x.get("coin_id") or x.get("rwa_id"):
                continue
            oi = float(x.get("open_interest_usd") or 0)
            i, s = perp_owner(x, by_sym, ids)
            c = out.setdefault(i, {"id": i, "s": s, "oi": 0, "v": 0, "w": 0, "f": 0})
            c["oi"] += oi
            c["v"] += float((x.get("converted_volume") or {}).get("usd") or 0)
            if x.get("funding_rate") is not None:
                c["w"] += oi
                c["f"] += oi * float(x["funding_rate"])
    res = [{"id": c["id"], "s": c["s"], "oi": round(c["oi"]), "v": round(c["v"]),
            "f": round(c["f"] / c["w"], 5) if c["w"] else None} for c in out.values() if c["oi"] >= min_oi]
    return sorted(res, key=lambda c: -c["oi"])


def derivatives(btc, last, warn, coins=()):
    out = {"ex": exchange_volumes(FUTURES, btc, last, warn)}
    saved = CACHE / "derivatives.json"
    try:
        by_ex = {n: get(f"{CG}/derivatives/exchanges/{i}?include_tickers=all", 3 if saved.exists() else 7)["tickers"] for i, n in FUTURES}
        out["oi"] = [{"name": n, "oi": round(sum(float(x.get("open_interest_usd") or 0) for x in rows))}
                     for n, rows in by_ex.items()]
        out["perps"] = perp_summary(by_ex, coins=coins)
        # Nguồn chỉ cho số hiện tại, nên tự lưu mỗi ngày một điểm để có lịch sử
        f = CACHE / "oi_history.json"
        h = json.loads(f.read_text("utf-8")) if f.exists() else {}
        h[time.strftime("%Y-%m-%d", time.gmtime())] = sum(x["oi"] for x in out["oi"])
        f.write_text(json.dumps(h), "utf-8")
        out["oih"], out["at"] = sorted(h.items())[-180:], int(time.time() * 1000)
        saved.write_text(json.dumps({k: out[k] for k in ("oi", "perps", "oih", "at")}), "utf-8")
    except Exception as e:
        # Chỉ dùng bản cũ trong 6 giờ, cũ hơn thì thà để trống
        ok = saved.exists() and time.time() - saved.stat().st_mtime < 6 * 3600
        if ok:
            out |= json.loads(saved.read_text("utf-8"))
        warn.append(f"Hợp đồng mở và funding: không tải được ({e})" + (", dùng bản cũ" if ok else ""))
    return out


def merge_etf(old, rows):
    """Gộp phiên mới vào lịch sử đã lưu; phiên trùng ngày lấy số mới nhất."""
    m = {r[0]: r for r in old}
    for x in rows or []:
        if x.get("total_net_inflow") is None:
            continue
        m[x["date"][:10]] = [x["date"][:10], round(float(x["total_net_inflow"])),
                             round(float(x.get("total_net_assets") or 0)),
                             round(float(x.get("cum_net_inflow") or 0)),
                             round(float(x.get("total_value_traded") or 0))]
    return [m[k] for k in sorted(m)]


def etf_flows(warn):
    """Dòng tiền ETF spot tại Mỹ. API chỉ trả 1 tháng gần nhất nên lịch sử được lưu dồn."""
    f = CACHE / "etf.json"
    old = json.loads(f.read_text("utf-8")) if f.exists() else {}
    if soso_key():
        for s in ETFS:
            try:
                r = get(f"{SOSO}/etfs/summary-history?symbol={s}&country_code=US&limit=300")
                if r.get("code") != 0:
                    raise RuntimeError(r.get("message"))
                old[s] = merge_etf(old.get(s, []), r["data"])
            except Exception as e:
                warn.append(f"ETF {s}: không tải được ({e})" + (", dùng bản cũ" if s in old else ""))
                if getattr(e, "code", None) in (401, 403):
                    break
        f.write_text(json.dumps(old), "utf-8")
    return {s: old[s][-300:] for s in ETFS if old.get(s)}


def logos(tokens, images):
    """Tải logo còn thiếu vào cache/logos. CORE token lớn nhất gom thành một file cho trang,
    còn lại để từng file riêng (đánh dấu lg) cho trang tải khi cần.
    Thiếu logo thì trang tự hiện chữ cái đầu."""
    d = CACHE / "logos"
    d.mkdir(parents=True, exist_ok=True)
    (OUT / "logo").mkdir(parents=True, exist_ok=True)
    core, out = {t["id"] for t in sorted(tokens, key=lambda t: -t["mc"])[:CORE]}, {}

    def one(t):
        f = d / (t["id"] + ".png")
        if not f.exists():
            try:
                url = images[t["id"]].replace("/large/", "/small/")
                if not url.startswith("https://coin-images.coingecko.com/"):
                    return
                q = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(q, timeout=20) as r:
                    b = r.read(200_000)
                if b[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"RIFF"):
                    f.write_bytes(b)
            except Exception:
                return
        if f.exists():
            b = f.read_bytes()
            if t["id"] not in core:
                (OUT / "logo" / f"s-{t['id']}.png").write_bytes(b)
                t["lg"] = 1
                return
            kind = "png" if b[:4] == b"\x89PNG" else "webp" if b[:4] == b"RIFF" else "jpeg"
            out[t["id"]] = f"data:image/{kind};base64," + base64.b64encode(b).decode()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, tokens))
    return out


def big_logos(tokens, images):
    """Logo 250px cho trang bong bóng, mỗi token một file ở web/data/logo. Thiếu thì trang dùng logo nhỏ."""
    keep, dst = CACHE / "logos_big", OUT / "logo"
    keep.mkdir(parents=True, exist_ok=True)
    dst.mkdir(parents=True, exist_ok=True)

    def one(t):
        f = keep / (t["id"] + ".png")
        try:
            if not f.exists():
                url = images[t["id"]]
                if not url.startswith("https://coin-images.coingecko.com/"):
                    return None
                q = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(q, timeout=20) as r:
                    b = r.read(400_001)
                if len(b) > 400_000 or b[:4] not in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"RIFF"):
                    return None
                f.write_bytes(b)
            (dst / f.name).write_bytes(f.read_bytes())
            return t["id"]
        except Exception:
            return None
    with ThreadPoolExecutor(8) as ex:
        return {x for x in ex.map(one, tokens) if x}


def klines(sym, interval, limit):
    raw = get(f"{BN}/klines?symbol={urllib.parse.quote(sym)}&interval={interval}&limit={limit}")
    now = time.time() * 1000
    return [(k[0], float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[7]), float(k[10]))
            for k in raw if k[6] < now]        # bỏ nến chưa đóng


def ticks(rows, name, last, cut):
    """Giá các cặp USDT, viết theo kiểu tên cặp của Binance để ghép chung một cách."""
    return {x[name].replace(cut, ""): float(x[last]) for x in rows
            if x[name].endswith(cut + "USDT") and float(x[last] or 0) > 0}


def candle(t, o, h, l, c, usd):
    """Các sàn này không tách mua và bán chủ động nên cột mua để đúng một nửa khối lượng."""
    return (int(t), float(o), float(h), float(l), float(c), float(usd), float(usd) / 2)


def okx_days(sym):
    out, after = [], ""
    while len(out) < 500:
        r = get(f"{OKX}/candles?instId={sym}-USDT&bar=1Dutc&limit=300{after}")["data"]
        out += r
        if len(r) < 300:
            break
        after = f"&after={r[-1][0]}"
    return [candle(*k[:5], k[7]) for k in reversed(out)]


def gate_days(sym):
    return [candle(int(k[0]) * 1000, k[5], k[3], k[4], k[2], k[1])
            for k in get(f"{GATE}/candlesticks?currency_pair={sym}_USDT&interval=1d&limit=501")]


def bitget_days(sym):
    return [candle(*k[:5], k[7]) for k in get(f"{BITGET}/candles?symbol={sym}USDT&granularity=1Dutc&limit=501")["data"]]


def kucoin_days(sym):
    t = int(time.time()) - 501 * 86400
    return [candle(int(k[0]) * 1000, k[1], k[3], k[4], k[2], k[6])
            for k in reversed(get(f"{KUCOIN}/market/candles?type=1day&symbol={sym}-USDT&startAt={t}")["data"])]


# Sàn phụ theo thứ tự ưu tiên: (tên, vốn hóa tối thiểu, lấy giá mọi cặp, lấy nến ngày).
# Coin nhỏ ở các sàn sau OKX hay có khối lượng ảo nên đòi vốn hóa cao hơn.
MORE = [("OKX", MIN_MC, lambda: ticks(get(f"{OKX}/tickers?instType=SPOT")["data"], "instId", "last", "-"), okx_days),
        ("Gate", 3e7, lambda: ticks(get(f"{GATE}/tickers"), "currency_pair", "last", "_"), gate_days),
        ("Bitget", 3e7, lambda: ticks(get(f"{BITGET}/tickers")["data"], "symbol", "lastPr", ""), bitget_days),
        ("KuCoin", 3e7, lambda: ticks(get(f"{KUCOIN}/market/allTickers")["data"]["ticker"], "symbol", "last", "-"), kucoin_days)]


def other_days(name, sym):
    """500 nến ngày đã đóng gần nhất từ một sàn phụ, cũ trước mới sau."""
    d = next(m[3] for m in MORE if m[0] == name)(sym)
    return [k for k in d if k[0] + M.DAY <= time.time() * 1000 and k[4] > 0][-500:]


def match(coins, prices, scales=("", "1000", "1M")):
    """Ghép token CoinGecko với cặp USDT trên Binance. Trùng ticker nhưng giá lệch >6%
    nghĩa là hai token khác nhau, nên loại."""
    out, bad, used = [], [], set()
    for c in coins:
        s, p = c["symbol"].upper(), c.get("current_price") or 0
        for pre in scales:
            mul = {"": 1, "1000": 1000, "1M": 1_000_000}[pre]
            pair = f"{pre}{s}USDT"
            if pair in prices and pair not in used and p:
                if abs(prices[pair] / mul / p - 1) <= .06:
                    out.append((c, pair, mul)); used.add(pair)
                    break
                bad.append(f"{c['id']}~{pair}")
    return out, bad


def same_coin(c, d, now):
    """Nến của sàn có đúng là của token này không. Sàn hay dùng lại ký hiệu của coin cũ đã chết: giá hôm nay khớp
    nhưng lịch sử là của coin khác. So với mức tăng giảm 7, 30 ngày và 1 năm của CoinGecko. d: nến ngày (USD)."""
    p = c.get("current_price") or 0
    for k, n, tol in (("7d", 7, 2), ("30d", 30, 2), ("1y", 365, 4)):
        g, at = c.get(f"price_change_percentage_{k}_in_currency"), now - n * M.DAY
        w = [x for x in d if abs(x[0] + M.DAY / 2 - at) <= 1.6 * M.DAY]
        if g is None or g <= -100 or not w or not p:
            continue
        was = p / (1 + g / 100)
        if was * tol < min(x[3] for x in w) or was > tol * max(x[2] for x in w):
            return False
    return True


def pct(a, b):
    return round((a / b - 1) * 100, 2) if a and b else None


def risk_row(ind, i):
    """Ba phần của điểm rủi ro để trang coin nói rõ vì sao: [số gốc, điểm 0–100]."""
    raw = M.risk_raw(ind, i)
    p = M.risk_of(*raw)[1]
    return {"p": [[round(raw[0] * 100, 1), round(p[0])], [round(raw[1] * 100, 1), round(p[1])], [round(raw[2]), round(p[2])]]}


def sig(x, n=6):
    return float(f"{x:.{n}g}")


def build(limit):
    t0, warn = time.time(), []
    try:
        import near
        nj = near.Job(CACHE).start()                       # nguồn này chậm nên đọc song song với mọi bước dưới
    except Exception as e:
        nj = warn.append(f"Ví NEAR: không đọc được ({type(e).__name__}: {e})")
    cj = None
    try:
        import chup
        cj = chup.Job(CACHE).start()
        chup.LIVE = chup.Bsc(CACHE, onchain.encode_calls, onchain.decode_calls, onchain.MULTICALL).start()
    except Exception as e:
        warn.append(f"Chụp số dư ví: không chạy được ({type(e).__name__}: {e})")
    say("CoinGecko: bảng vốn hóa")
    coins = universe(warn)
    glob = get(f"{CG}/global")["data"]
    say("CoinGecko: nhóm ngành (lần đầu có thể mất vài phút)")
    sec = sector_members(warn)
    skip = set().union(*(sec[e] for e in EXCLUDE))
    say("Binance: danh sách cặp giao dịch")
    info = get(f"{BN}/exchangeInfo?permissions=SPOT&showPermissionSets=false&symbolStatus=TRADING")
    live = {s["symbol"] for s in info["symbols"] if s["quoteAsset"] == "USDT"}
    prices = {x["symbol"]: float(x["price"]) for x in get(f"{BN}/ticker/price") if x["symbol"] in live}
    coins = [c for c in coins if c["id"] not in skip and big_enough(c)]
    pairs, bad = match(coins, prices)
    pairs = [(*p, None) for p in pairs]
    for name, floor, fetch, _ in MORE:           # coin không có trên Binance thì tìm ở các sàn khác
        try:
            have = {p[0]["id"] for p in pairs}
            ox, _ = match([c for c in coins if c["id"] not in have and c["market_cap"] >= floor], fetch(), ("",))
            pairs += [(c, None, 1, name) for c, _, _ in ox]
        except Exception as e:
            warn.append(f"{name}: không tải được danh sách ({e})")
    pairs = sorted(pairs, key=lambda p: -p[0]["market_cap"])[:limit]
    say(f"Ghép được {len(pairs)} token, {sum(p[1] is None for p in pairs)} không có trên Binance; loại {len(bad)} ticker trùng tên khác giá")

    def load(p):
        try:
            if p[1] is None:
                return p, other_days(p[3], p[0]["symbol"].upper()), []
            return p, klines(p[1], "1d", 500), klines(p[1], "4h", 540)
        except Exception as e:
            return p, None, str(e)

    # Sàn phụ giới hạn số lần gọi chặt hơn nhiều nên mỗi sàn một hàng riêng, từng coin một
    line = {None: ThreadPoolExecutor(8)} | {m[0]: ThreadPoolExecutor(1) for m in MORE}
    got = [j.result() for j in [line[p[3]].submit(load, p) for p in pairs]]
    for ex in line.values():
        ex.shutdown()
    fails = [p[0]["symbol"].upper() for p, d, _ in got if d is None]
    if len(fails) > len(pairs) * .1:
        raise RuntimeError(f"Binance lỗi ở {len(fails)}/{len(pairs)} token, giữ nguyên dữ liệu cũ")
    if fails:
        warn.append("Không tải được nến: " + ", ".join(fails))
    last = max(d[-1][0] for _, d, _ in got if d)
    tokens, series, panel, young, other = [], {}, {}, 0, []
    for (c, pair, mul, src), d, k4 in got:
        if not d or d[-1][0] != last:
            continue
        if mul != 1:
            d = [(k[0], *(x / mul for x in k[1:5]), *k[5:]) for k in d]
            k4 = [(k[0], *(x / mul for x in k[1:5]), *k[5:]) for k in k4]
        if not same_coin(c, d, t0 * 1000):
            other.append(c["symbol"].upper())
            continue
        ind = M.indicators(d)
        L = len(d) - 1
        s = M.scores(ind, L)
        if not s:
            young += 1
            continue
        nsum = lambda w: None if src else sum(ind["n"][-w:])
        vsum = lambda w: sum(ind["v"][-w:])
        fdv, mc = c.get("fully_diluted_valuation"), c.get("market_cap") or 0
        hist = {w: M.scores(ind, L - w) for w in (1, 7, 30)}
        if src:                                   # không có số mua bán chủ động thì không có điểm tích lũy
            for x in (s, *hist.values()):
                if x:
                    x["accum"] = None
        tokens.append({
            "id": c["id"], "s": c["symbol"].upper(), "name": c["name"], "pair": pair, "mul": mul,
            "p": c["current_price"], "mc": mc, "vol": round(c.get("total_volume") or 0),
            "d1": c.get("price_change_percentage_24h_in_currency"),
            "d7": c.get("price_change_percentage_7d_in_currency"),
            "d30": c.get("price_change_percentage_30d_in_currency"),
            "y1": c.get("price_change_percentage_1y_in_currency"),
            "sec": [k for k, _ in SECTORS if c["id"] in sec.get(k, ())],
            "n": {w: None if src else round(nsum(w)) for w in (1, 7, 30)},
            "v": {w: round(vsum(w)) for w in (1, 7, 30)},
            "sp": {w: sum(ind["sp"][-w:]) for w in (1, 7, 30, 90)},
            "sp0": {w: sum(ind["sp"][-w - 1:-1]) for w in (1, 7, 30, 90)},
            "fdv": fdv, "vw": sig(M.vwap(ind, L - 89, L)),
            "sc": s, "h": hist, "st": M.state(s | {"accum": s["accum"] or 0}, nsum(30) or 0), **({"x": src} if src else {}),
            "circ": round(min(100, mc / fdv * 100), 1) if fdv and mc else None,
            "rk": risk_row(ind, L), "days": len(d)})
        cut = max(0, len(d) - SERIES_DAYS)
        series[c["id"]] = {"t0": d[cut][0], "c": [sig(x) for x in ind["c"][cut:]],
                           "v": [round(x) for x in ind["v"][cut:]],
                           "n": [round(x) for x in ind["n"][cut:]],
                           "sp": [i - cut for i in range(cut, len(d)) if ind["sp"][i]],
                           "z": [[sig(a), sig(b), round(x), round(y), f]
                                 for a, b, x, y, f in M.zones(k4, c["current_price"])]}
        for w in (7, 30):
            series[c["id"]][f"z{w}"] = [[sig(a), sig(b), round(x), round(y)] for a, b, x, y, _ in
                                        M.zones(k4[-6 * w:], c["current_price"], 20)]
        panel[c["id"]] = (ind, {k[0]: i for i, k in enumerate(d)})
    if young:
        warn.append(f"{young} token niêm yết dưới {M.MIN_DAYS} ngày nên chưa chấm điểm")
    if other:
        warn.append("Bỏ vì lịch sử giá trên sàn là của coin khác trùng ký hiệu: " + ", ".join(other))
    say(f"Chấm điểm {len(tokens)} token")

    days = [last - M.DAY * i for i in range(SERIES_DAYS - 1, -1, -1)]
    flow, vol, breadth = [], [], []
    for day in days:
        f = v = up = cnt = 0
        for ind, ix in panel.values():
            i = ix.get(day)
            if i is None:
                continue
            f += ind["n"][i]; v += ind["v"][i]
            if i >= 49:
                cnt += 1; up += ind["c"][i] > ind["e50"][i]
        flow.append(round(f)); vol.append(round(v))
        breadth.append(round(up / cnt * 100, 1) if cnt else None)

    say("Nhiệt thị trường 150 ngày")
    heat, parts, bulls = [], [], {}
    for k in range(SERIES_DAYS - 150, SERIES_DAYS):
        bulls[k] = {i: s["bull"] for i, (ind, ix) in panel.items() if days[k] in ix
                    and (s := M.scores(ind, ix[days[k]]))}
        b = list(bulls[k].values())
        p = M.heat_parts(breadth[k], sum(b) / len(b), sum(vol[k - 6:k + 1]) / 7, sum(vol[k - 29:k + 1]) / 30)
        parts.append([round(x, 1) for x in p])
        heat.append(M.market_heat(*p))
    btc_ind, btc_ix = panel["bitcoin"]
    say("Khối lượng theo sàn và logo")
    btc_px = {d: btc_ind["c"][i] for d, i in btc_ix.items()}
    exv = exchange_volumes(EXCHANGES, btc_px, last, warn)
    say("Phái sinh và ETF")
    perps = exchange_volumes(PERPS, btc_px, last, warn)
    fut, etf = derivatives(btc_px, last, warn, [p[0] for p in pairs]), etf_flows(warn)
    images = {c["id"]: c.get("image") or "" for c, *_ in pairs}
    pics = logos(tokens, images)
    big = big_logos(tokens, images)
    for t in tokens:
        t["hi"] = int(t["id"] in big)

    def group_heat(ids, k):
        """Nhiệt của một ngành ở ngày k, cùng công thức với nhiệt thị trường."""
        up = cnt = v7 = v30 = 0
        for i in ids:
            ind, ix = panel[i]
            j = ix.get(days[k])
            if j is None or i not in bulls[k]:
                continue
            cnt += 1; up += ind["c"][j] > ind["e50"][j]
            v7 += sum(ind["v"][j - 6:j + 1]) / 7; v30 += sum(ind["v"][j - 29:j + 1]) / 30
        b = [bulls[k][i] for i in ids if i in bulls[k]]
        return M.market_heat(*M.heat_parts(up / cnt * 100, sum(b) / len(b), v7, v30)) if cnt >= 3 and v30 else None

    sectors = []
    for cid, name in SECTORS:
        t = [x for x in tokens if cid in x["sec"]]
        if len(t) < 3:
            continue
        sectors.append({
            "id": cid, "name": name, "count": len(t), "mc": sum(x["mc"] for x in t),
            "n": {w: sum(x["n"][w] or 0 for x in t) for w in (1, 7, 30)},
            "v": {w: sum(x["v"][w] for x in t if x["n"][w] is not None) for w in (1, 7, 30)},
            "sp": {w: sum(x["sp"][w] > 0 for x in t) for w in (1, 7, 30, 90)},
            "sp0": {w: sum(x["sp0"][w] > 0 for x in t) for w in (1, 7, 30, 90)},
            "cg": {w: M.cap_change([(x["mc"], panel[x["id"]][0]["c"]) for x in t], w) for w in (7, 30, 90, 180)},
            "heat": [group_heat([x["id"] for x in t], k) for k in range(SERIES_DAYS - 31, SERIES_DAYS)],
            "pos": {w: sum((x["n"][w] or 0) > 0 for x in t) for w in (1, 7, 30)},
            "d7": round(median(x["d7"] for x in t if x["d7"] is not None), 2)})

    extra = {}
    say("DefiLlama: stablecoin và DEX")
    try:
        st = get("https://stablecoins.llama.fi/stablecoincharts/all")[-SERIES_DAYS:]
        val = [sum((x.get("totalCirculatingUSD") or {}).values()) for x in st]
        extra["stable"] = {"now": val[-1], "d7": pct(val[-1], val[-8]), "d30": pct(val[-1], val[-31]),
                           "s": [round(x) for x in val]}
    except Exception as e:
        warn.append(f"Stablecoin: không tải được ({e})")
    try:
        dx = get("https://api.llama.fi/overview/dexs?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=false")
        extra["dexv"] = dex_volumes(dx["totalDataChartBreakdown"][-100:], dx["protocols"], last)
        extra["dex"] = {"d1": dx["total24h"], "d7": dx["total7d"], "chg": dx.get("change_7dover7d")}
    except Exception as e:
        warn.append(f"DEX: không tải được ({e})")
    # Nguồn hỏng thì dùng số đã lưu, tối đa 2 ngày tuổi
    f = CACHE / "llama.json"
    kept = json.loads(f.read_text("utf-8")) if f.exists() else {}
    kept |= {k: {"t": time.time(), "d": v} for k, v in extra.items()}
    f.write_text(json.dumps(kept), "utf-8")
    at = {k: int(v["t"] * 1000) for k, v in kept.items()}
    extra = {k: v["d"] for k, v in kept.items() if time.time() - v["t"] < 2 * 86400}

    say("Onchain, cá voi và quyền chọn")
    try:
        onchain.build(tokens, get, CACHE, OUT, warn, say, series)
    except Exception as e:
        warn.append(f"Onchain: không cập nhật được ({e})")
    try:
        nt = next((t for t in tokens if t["id"] == "near"), None)
        if nj and nt:
            nj.finish(nt["mc"] / nt["p"], OUT, say)
    except Exception as e:
        warn.append(f"Ví NEAR: không cập nhật được ({type(e).__name__}: {e})")
    try:
        if cj:
            cj.finish(tokens, OUT, say)
    except Exception as e:
        warn.append(f"Chụp số dư ví: không cập nhật được ({type(e).__name__}: {e})")
    try:
        import supply
        supply.update(tokens, get, CACHE, OUT, warn, say)
    except Exception as e:
        warn.append(f"Mở khóa token: không cập nhật được ({e})")
    try:
        import majors
        majors.update(get, CACHE, OUT, warn, say)
    except Exception as e:
        warn.append(f"BTC, ETH, SOL: không cập nhật được ({type(e).__name__}: {e})")
    try:
        import lab
        lab.update(tokens, CACHE, OUT, warn, say)
    except Exception as e:
        warn.append(f"Phòng thử futures: không cập nhật được ({e})")
    say("Kiểm chứng điểm số trên dữ liệu quá khứ")
    all_days = [last - M.DAY * i for i in range(499, -1, -1)]
    onbn = {t["id"] for t in tokens if not t.get("x")}
    cuts = M.risk_cuts([t["sc"]["risk"] for t in tokens if t["id"] in onbn])
    for t in tokens:
        t["rk"]["g"] = 1 + sum(t["sc"]["risk"] >= x for x in cuts) if cuts else None
    rbt = M.risk_check({k: v for k, v in panel.items() if k in onbn}, all_days)
    bt = [M.backtest({k: v for k, v in panel.items() if k in onbn}, all_days, h) for h in (7, 30)]
    data = {"built": int(time.time() * 1000), "day": last,
            "global": {"mc": glob["total_market_cap"]["usd"], "v": glob["total_volume"]["usd"],
                       "d1": glob.get("market_cap_change_percentage_24h_usd"),
                       "btc": glob["market_cap_percentage"]["btc"],
                       "eth": glob["market_cap_percentage"].get("eth")},
            "t0": days[0], "flow": flow, "vol": vol, "breadth": breadth, "heat": heat, "heatp": parts, "ex": exv, "fut": fut, "perpv": perps, "etf": etf,
            "btc": [btc_ind["c"][btc_ix[d]] for d in days[-90:]],
            "sectors": sectors, "tokens": tokens, "backtest": bt, "riskbt": rbt, "warn": warn, "at": at, **extra}
    OUT.mkdir(parents=True, exist_ok=True)
    # Ghi ra file tạm rồi đổi tên, để trang không bao giờ đọc phải file dở dang
    for name, obj in (("series.json", series), ("logos.json", pics), ("radar.json", data)):
        tmp = OUT / (name + ".tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf-8")
        tmp.replace(OUT / name)
    try:
        import news
        news.may(CACHE, say)
        news.update(tokens, CACHE, OUT, warn, say)
    except Exception as e:
        warn.append(f"Tin tức: không cập nhật được ({type(e).__name__}: {e}), dùng bản gần nhất")
        old = CACHE / "news_last.json"
        if old.exists() and time.time() - old.stat().st_mtime < 2 * 86400:
            (OUT / "news.json").write_bytes(old.read_bytes())
    try:
        import verify                                      # chạy trước phần kết luận để coin số chưa khớp không lọt vào danh sách gợi ý
        verify.update(data, get, CACHE, OUT, warn, say)
    except Exception as e:
        warn.append(f"Tự kiểm số liệu: không chạy được ({type(e).__name__}: {e})")
        (OUT / "verify.json").write_text(json.dumps({"at": int(time.time() * 1000), "c": [], "hold": [], "why": {}, "age": []}), "utf-8")
    try:
        import view
        view.update(data, json.loads(json.dumps(series)), get, CACHE, OUT, warn, say)
    except Exception as e:
        warn.append(f"Kết luận từng token: không cập nhật được ({type(e).__name__}: {e}), dùng bản gần nhất")
        traceback.print_exc()
        old = CACHE / "view_last.json"                     # thà cũ vài giờ còn hơn trang trống
        if old.exists() and time.time() - old.stat().st_mtime < 2 * 86400:
            (OUT / "view.json").write_bytes(old.read_bytes())
    for w in warn:
        say("Lưu ý:", w)
    say(f"Xong sau {time.time() - t0:.0f}s")
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokens", type=int, default=500)
    try:
        build(ap.parse_args().tokens)
    except Exception as e:
        sys.exit(f"LỖI: {e}")
