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
- Khoảng 35 coin BNB Chain chưa có nhóm hạng ví, đổi hạng và cụm ví: các node miễn phí đã thử không cho đọc số dư ngày cũ một cách ổn định.
- Chỉ đọc được ví của coin có phần lớn nguồn cung trên Ethereum hoặc BNB Chain.
