# Tiến độ KBA Crypto

Cập nhật 30/12/2026. Bảng này so web với các công cụ tham khảo, để biết cái gì đã có, có tới đâu, và cái gì chưa làm được bằng nguồn miễn phí.

Mở nhanh nhất: menu **Công cụ** (trang `#tools`). Chọn coin, bấm công cụ, web đưa tới đúng khung.

## Đã có

| Công cụ tham khảo | Ở đâu trên web | Làm được tới đâu |
|---|---|---|
| Lịch sử tín hiệu | Của tôi → Độ chính xác → Lịch sử tín hiệu | Ghi giá lúc báo từ 30/12/2026, chấm sau 24 giờ, 3, 7, 14, 30 ngày. Sổ chỉ ghi thêm, bản sao ở nhánh `so-tin-hieu` |
| Bộ lọc coin | Chọn coin → Bộ lọc | 17 điều kiện tự chọn, phễu số coin còn lại, bốn mẫu, lưu trong trình duyệt. Bốn mẫu được sổ tín hiệu tự chấm, chưa thử lại trên quá khứ |
| Sao lưu lịch sử | Bản phát hành `sao-luu` của kho mã | Mỗi ngày một gói, giữ 14 ngày và gói đầu mỗi tháng. Mất bộ nhớ đệm thì lượt chạy sau tự lấy lại |
| Coin của bạn | Trang chủ, trên cùng | Coin đang giữ và theo dõi, dấu ▲▼ so với lần xem trước. Lưu trong trình duyệt |
| Mang sang máy khác | Của tôi → Danh mục | Chép một đường dẫn chứa dữ liệu, mở trên máy kia. Không tự đồng bộ, đổi thì chép lại |
| App trên điện thoại | Của tôi → Cài app | Cài từ trình duyệt (`caidat.js`, `sw.js`). Mất mạng vẫn mở số liệu lần trước. Không có thông báo đẩy, vẫn dùng Telegram |
| Fear & Greed, nhiệt thị trường | Thị trường → Nhiệt thị trường | Đủ: 3 phần góp điểm, hôm qua, tuần trước, tháng trước, lịch sử từ 2018 |
| Narrative Heat Radar | Thị trường → Ngành | Đủ: điểm nhiệt 15 ngành, đổi 1, 7, 30 ngày, trạng thái token |
| Smart Positioning Radar | Trang coin → Giá | Đủ cho Bitcoin. Ethereum có giá vốn chung. Coin khác là ước tính từ giao dịch trên sàn |
| Technical Analysis | Trang coin → Giá → Kỹ thuật | Đủ: xu hướng, RSI, MFI, Bollinger, MACD, mốc giá, vùng rủi ro. Đường giá và EMA nằm chung một biểu đồ |
| Token Health Scan | Trang coin → Tổng quan | Bảng chỉ số 5 góc, so sánh tối đa 3 coin |
| GEM Radar | Chọn coin → Coin nhỏ | 8 điều kiện lọc coin nhỏ |
| MEFI, DSSI | Chọn coin → Bảng bằng chứng | Cách riêng của web: 7 số liệu đặt cạnh nhau, kết luận nằm cuối |
| Accumulation Strength | Chọn coin → Bảng bằng chứng → Điểm gom | Đủ: điểm, bản đồ theo vốn hóa, bảng |
| Elite Whale Radar | Dòng tiền → Người nắm giữ | Đủ: tổng tiền và trung bình mỗi ví, đặt cạnh vốn hóa |
| Holder Flow Index | Trang coin → Ví | Top 1–100 tới 501–1000, từng ngày; số ngày nắm thêm; báo khi giá giảm mà nhóm vẫn nắm thêm |
| Holder Momentum | Trang coin → Ví | 1, 7, 30 ngày; đổi hạng, mới vào, rời top. Hiện 10 ví thêm và 10 ví bớt nhiều nhất. Mới có coin Ethereum |
| Clustering Wallets | Trang coin → Ví, và Dòng tiền → Người nắm giữ | Chỉ xét 1.000 ví đầu, không phải mọi ví, nên cụm ví hiếm |
| Net Buy/Sell Volume | Trang coin → Mua bán trên sàn | Đủ, 7 tới 90 ngày |
| Daily Net Order Flow | Trang coin → Mua bán trên sàn | Đủ: ròng, mua bán, tổng, chuỗi ngày liền nhau |
| Market Maker Accumulation | Trang coin → Giá | Mô phỏng: chọn 1, 3, 6 tháng, ra giá hòa vốn và % nguồn cung |
| Cá voi trên cột khối lượng | Trang coin → Mua bán trên sàn | Cá tô màu là ví thật; cá viền là suy ra từ cỡ lệnh |

## Mới có một phần

| Công cụ | Đã có | Còn thiếu, vì sao |
|---|---|---|
| Perp Trades Analysis | Cá voi Hyperliquid; trang coin → Mua bán trên sàn | Đủ, nhưng chỉ có lịch sử từ 30/12/2026 (tự ghi mỗi giờ, nguồn không cho xem lại ngày cũ) |
| Mốc "Diamond", "Undervalue" | Delta, Balanced, CVDD, Terminal, Realized | Tên riêng của trang khác, họ không công bố cách tính |

## Chưa chứng minh

- Bảng bằng chứng, Điểm gom và cụm ví chưa được chứng minh là báo trước giá. Web tự ghi và tự chấm mỗi ngày ở trang Độ chính xác.
- Coin BNB Chain: không còn node miễn phí nào cho đọc số dư ngày cũ, nên web tự ghi số dư mỗi ngày từ 1/1/2027 (`chup.py`). Đủ 3 ngày thì có nhóm Top ví.
- XTZ có số ví từ tháng 7/2026, XRP từ đầu tháng 10/2026, HBAR từ giữa tháng 11/2026. HYPE, KAS, ALGO, APT, TON, NOT, DOGS, CATI, TRX, JST, SUN, WIN, BTT, HTX, DASH, DGB tự ghi từ 1/1/2027.
- HBAR, ALGO, APT, DASH, DGB: nguồn không cho biết ví nào là ví sàn, nên số có thể lẫn khách nạp rút. Các coin này không được tính điểm "ví lớn" trong Bảng bằng chứng.
- Chưa có nguồn miễn phí dùng được: Base (AERO, VVV…), Arbitrum (ARB, GMX…), DOGE, LTC, BCH, ZEC, XLM, ATOM.
- Mạng riêng làm từ 1/1/2027 (`chup.py`): KSM, DOT có 90 ngày cũ. ICP, STX, EGLD, QTUM, FLUX, QUBIC (600 ví đầu), RIF, FLR, FIL, AVAX ghi từ ngày 1/1/2027.
- Không dựng số ngày cũ từ danh sách ví của hôm nay cho coin mới: ví đã bán hết bị sót nên số nghiêng về nắm thêm. Đo trên KSM, nhóm 1–100 trong 7 ngày ra +13 nghìn thay vì −60 nghìn. KSM, DOT gộp thêm danh sách ví của 90 ngày trước; AVAX, FIL không có danh sách cũ nên chỉ ghi tới. XRP, XTZ đã thay bằng bản đủ ví ngày 1/1/2027 (`v: 2` trong `chup_seed.json.gz`): XRP gộp danh sách của 90 ngày trước, 30 ngày qua nhóm 301–500 từ +188 triệu thành −137 triệu; XTZ gộp mọi ví đã gửi đi từ 30.000 XTZ trong 180 ngày (lệnh từ 2.000 XTZ), 180 ngày qua nhóm 101–200 từ +5,2 triệu thành −4,4 triệu. Muốn quay lại: revert commit và tăng `v`; HBAR không sót ví nào trong 30 ngày, sót 37 ví ở mốc 45 ngày.
- AVAX, FLR, EGLD, FIL: gửi đi stake thì coin rời ví, nên hiện như nắm bớt (trang có ghi). TAO chưa làm: khoảng 63% đang stake và không nằm trong số dư ví.
- ADA chỉ dò được qua bể stake (Koios). Trang chặn truy cập tự động thì không dùng: ETC, CELO, MINA, trang nearblocks.io.
- 37 coin Solana (JUP, BONK, WIF, PUMP…): danh sách ví đủ 37 coin từ 31/12/2026 (secret `HELIUS_KEY`, khóa miễn phí), làm mới mỗi tuần. Ghi số dư mỗi ngày từ 1/1/2027, đủ 3 ngày thì có biểu đồ. Ví không tên đứng đầu ở từ 10 coin trở lên được bỏ ra (suy đoán là ví sàn, bên tạo lập). Ví sàn lấy theo danh sách các sàn tự công bố (`vi_san.json`), ví của chương trình thì nhận ra bằng phép tính trên địa chỉ.
- Trợ lý KBA (`web/chat.js`, `maychu/`): máy chủ Cloudflare miễn phí giữ khóa AI, trí nhớ và nhật ký.
- Đồng bộ danh mục (`web/dongbo.js`, đường `/dongbo` trong `maychu/worker.js`): mã hóa trên máy bằng chìa ngẫu nhiên, máy chủ chỉ giữ gói đã mã hóa. Chìa chuyển qua mã quét hoặc Chép mã, không gửi lên máy chủ. Hai máy cùng sửa danh mục thì hỏi giữ bản nào.
- NEAR (`near.py`): theo dõi 1.000 tài khoản stake nhiều nhất từ 1/1/2027, 200 ví đầu luôn đọc trước. Nhóm 201–500 và 501–1.000 chỉ hiện khi đã đọc 95% số ví. Đo được khoảng 110 ví mỗi lượt chạy.
- Đăng nhanh (`nhanh.py`): lần đẩy chỉ đổi `web/`, `maychu/`, `*.md` thì dùng lại số liệu của bản trên main chưa quá 2 giờ. Không chắc điều gì thì chạy đầy đủ.
- Danh sách ví NEAR (FastNEAR) phải hỏi lần lượt: hỏi 4 câu cùng lúc thì bị từ chối. Cả danh sách cần khoảng 1.100 câu, 5 phút, nên đọc dần qua vài lượt chạy.
- Tin liên tục (từ 1/1/2027): đường mở `/tin` trong `maychu/worker.js` đọc báo 3 đến 15 phút một lần khi có người hỏi, dịch mỗi tiêu đề một lần (trần 60 lượt AI mỗi ngày, tách khỏi trợ lý), chỉ nhận yêu cầu từ web KBA. Trang hỏi lại mỗi 2,5 phút, máy chủ nghỉ thì dùng `news.json` như cũ. Luật lọc chỉ có một bản ở `news.py`, xuất ra `data/tin_luat.json` cho trang dùng. Nguồn chính: CoinDesk, The Block, Decrypt, DL News, SEC, Fed. Cointelegraph chỉ để đối chiếu (`WEAK`), tiêu đề giật tít bị bỏ (`JUNK`). Thử: `maychu/thu-tin.mjs`.
- Sửa 1/1/2027: dòng "lệnh mua bán 30 ngày" ở Bảng bằng chứng (`view.evidence`) ghi 0,0% cho mọi coin từ 30/12/2026, vì lúc dựng web khóa của `n`, `v` là số chứ không phải chữ. Tín hiệu `bc`, `bx` trong sổ trước lúc đó dùng bảng sai; sổ giữ nguyên, luật tăng lên bản 2 nên thống kê tính lại từ đầu. Mốc chấm 7/1 phải tách hai đoạn này.
- ETH từ 1/1/2027 (`chup.eth`): danh sách Routescan, số dư cuối ngày ở drpc, ví sàn theo `exchange_wallets.json`. Đọc lùi được 180 ngày nhưng KHÔNG dùng: đo bằng nhóm ví biết từ nguồn khác thì danh sách hôm nay sót 13% ví lớn của 30 ngày trước, 24% của 180 ngày trước, đa số là ví đã bán. 95 triệu ETH trong hợp đồng stake không biết của ai.
- SOL từ 2/1/2027 (`stake.py`, job `stake` của web.yml, ngay sau nửa đêm UTC, khoảng 7 phút): cộng SOL trong tài khoản stake theo người có quyền rút, thiếu một validator thì bỏ cả ngày. Chỉ là phần đang stake (khoảng 65% nguồn cung); đã trừ lãi (`chup.bolai`). Không dùng làm bằng chứng (`nb.sk`).
- BNB: chưa có danh sách ví lớn miễn phí, các ví đã biết chỉ gom được khoảng 89 triệu BNB. Để trống.
