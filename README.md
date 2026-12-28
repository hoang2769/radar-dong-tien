# Radar dòng tiền

Bảng theo dõi dòng tiền crypto cho cá nhân, chạy trên máy bạn, dùng dữ liệu công khai miễn phí.

## Chạy
Cần Python 3.9 trở lên (https://www.python.org/downloads/), không cần cài thêm gì.

- **Windows:** bấm đúp `chay-windows.bat`
- **Mac:** bấm chuột phải `chay-mac.command`, chọn Open
- **Dòng lệnh:** `python3 serve.py`

Trang mở tại http://localhost:8787 và tự cập nhật mỗi lần bạn mở trang. Chỉ máy bạn mở được.

## Tùy chọn
- `python3 serve.py --tokens 100 --hours 12`: ít token hơn, cập nhật thưa hơn
- `python3 collect.py`: chỉ tải dữ liệu, không mở trang
- Biến môi trường `COINGECKO_KEY`: key Demo miễn phí, giúp bớt phải chờ giới hạn tốc độ

## Các file
- `collect.py`: tải dữ liệu và ghi `web/data/`
- `metrics.py`: toàn bộ công thức, sửa trọng số điểm ở đây
- `serve.py`: máy chủ nội bộ
- `web/index.html`, `web/app.css`, `web/app.js`: giao diện
- `web/home.js`: năm trang chính, hồ sơ từng coin, kho công cụ, kiểm chứng
- `view.py`: gộp mọi số liệu thành kết luận cho từng coin, chấm lại các danh sách đã đưa ra, tin và bỏ phiếu của dự án
- `web/onchain.js`: onchain, thanh lý, cá voi Hyperliquid, quyền chọn
- `onchain.py`: tải dữ liệu onchain, quyền chọn, Hyperliquid
- `majors.py`: chỉ số sâu của BTC (Bitview, CC BY 4.0), ETH, SOL và phần thử lại quá khứ
- `exchange_wallets.json`: ví Ethereum của 17 sàn, phần lớn lấy từ danh sách các sàn tự công bố
- `wallets.py`: lần ngược ví gốc, phân loại ví
- `wallet_labels.json`: tên ví công khai, tổng hợp từ brianleect/etherscan-labels và dawsbot/eth-labels (giấy phép MIT)
- `supply.py`: đo mở khóa token từ lượng lưu hành mỗi ngày, dự kiến kỳ sau; `supply_seed.json.gz` là lịch sử ban đầu
- `lab.py`: phòng thử futures bằng tiền giả lập, 15 cách đánh chạy song song; `lab_seed.json.gz` là phần chạy lại quá khứ. Không đặt lệnh thật.
- `web/heat.js`: bản đồ thanh lý (giá cháy thật từ Hyperliquid, cộng phần ước tính), đám đông OKX, chênh giá Coinbase, giá vốn người nắm giữ
- `alerts.py`: cảnh báo Telegram
- `cache/`: danh sách ngành, khối lượng sàn và logo đã tải, xóa được
- `tests/`: chạy bằng `python3 -m unittest tests.test_metrics tests.test_onchain tests.test_view tests.test_universe tests.test_majors`

## Giới hạn
- Khối lượng theo sàn gồm 5 sàn spot lớn: Binance, Bybit, Gate, OKX, Coinbase.
- Dòng tiền chỉ tính cặp USDT trên Binance. Token không có ở đó (ví dụ XMR) không xuất hiện.
- Điểm số để lọc và tham khảo, gần như không dự báo được giá. Xem trang "Độ tin cậy".
- Phái sinh gồm 5 sàn: Binance, Bybit, Gate, OKX, Bitget. Hợp đồng mở chỉ có số hiện tại, ứng dụng tự lưu mỗi ngày một điểm.
- ETF cần key SoSoValue: dán vào file `sosovalue_key.txt` cạnh `collect.py`. Không có key thì mọi phần khác vẫn chạy.
- Nạp rút sàn chỉ đọc được trên Ethereum và chỉ với ví sàn đã biết. Node công khai giữ khoảng 33 giờ nhật ký, nên nếu ngừng cập nhật lâu hơn thì có khoảng trống.
- Nạp rút Bitcoin và Ethereum lấy từ Coin Metrics; ngày lệch quá 8 lần mức thường ngày bị bỏ vì thường là sàn đổi ví.
- Lệnh lớn hay nhỏ được so với tổng khối lượng 24 giờ của token (CoinGecko, mọi sàn); khối lượng này có thể bị một số sàn thổi phồng.
- Tên và loại ví: tên lấy từ kho nhãn công khai nên thiếu nhiều; nhãn có dấu hỏi (Giống MM?, Ví của sàn?) là suy đoán từ hành vi.
- Các tín hiệu ở trang Hôm nay chưa được kiểm chứng là đoán được giá.
- Chưa có lịch mở khóa token (nguồn trả phí).

## Các trang

- Hôm nay: nhận định onchain, spot, futures và danh sách token nên xem.
- Onchain: nạp rút sàn, cá voi, dòng tiền chain, doanh thu dự án, chu kỳ Bitcoin, token nóng trên DEX.
- Spot: thị trường, trực tiếp, bong bóng, token, nhóm ngành.
- Futures: funding và hợp đồng mở, thanh lý trực tiếp, cá voi Hyperliquid, quyền chọn.
- Trong trang từng token: tổng quan, dòng lệnh, mua bán theo vùng giá, khối lượng và giá, giá vốn ước tính kèm mô phỏng gom hàng.

## Cảnh báo Telegram

Tạo bot với @BotFather, bấm Start trong bot, rồi thêm secret `TELEGRAM_TOKEN` và biến `WATCH` (ví dụ `BTC,ETH,SOL`, thêm được cả địa chỉ ví `0x…`) trong Settings, Secrets and variables, Actions. Secret `TELEGRAM_CHAT` không bắt buộc.

## Cập nhật dữ liệu

- Giá, mức tăng giảm 24 giờ, khối lượng và mua ròng hôm nay: trực tiếp từ Binance, cập nhật mỗi giây. Nếu luồng trực tiếp không nối được, trang lấy giá mỗi phút.
- Chỉ số, khối lượng, phái sinh: nếu cũ hơn 10 phút thì tự tính lại ở nền khi mở trang, mất 1-2 phút. Trong lúc đó trang vẫn dùng số cũ.
- Mua ròng và năm điểm số dùng nến ngày đã đóng, nên chỉ đổi một lần mỗi ngày, sau 7 giờ sáng Việt Nam.

## Chạy trên GitHub Pages

1. Đưa thư mục này lên một repository, nhánh `main`.
2. Vào Settings, mục Pages, phần Source chọn **GitHub Actions**.
3. Vào Actions, chọn "Cập nhật trang", bấm Run workflow.

Chỉ số được tính lại khoảng mỗi 30 phút, GitHub có thể chạy trễ. Giá vẫn trực tiếp vì trình duyệt nối thẳng tới Binance. GitHub tự tắt lịch nếu repository công khai không có hoạt động trong 60 ngày; khi đó vào Actions bấm bật lại.
