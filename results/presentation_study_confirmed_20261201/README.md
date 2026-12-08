# Kết quả xác nhận cuối: thí nghiệm bổ sung HQL/Meta-HQL

Đây là lượt xác nhận cuối theo giao thức đóng băng trong `frozen_protocol.json`:
19 cấu hình, 100 seed độc lập (300–399), 5.000 ngày mỗi lượt. Có 1.900 lần
chạy learner, 800 lần đánh giá benchmark và không có lần chạy lỗi. Mã của lượt
này được lưu ở `source/`; SHA của các bảng được ghi trong `manifest.json`.

Bộ dữ liệu kết quả đã công bố gồm bảng từng seed (`runs.csv`, `benchmarks.csv`),
ma trận chi phí (`seed_cost_matrix.csv`), bảng tổng hợp và các tương phản ghép
cặp. `analysis_quality.json` ghi lại việc phát lại 2.700 đường quyết định cùng
các kiểm tra vật lý đã qua. Các file đường đi NPZ và trace ngày đầy đủ không nằm
trong bản Git gọn này; có thể tạo lại bằng lệnh chạy trong
[`experiments/presentation_study/README.md`](../../experiments/presentation_study/README.md).

## Phạm vi và hạn chế

- Các cấu hình bao gồm ngày chờ/đặt bổ sung, chu kỳ khai báo 1/4/5/6/10, mức độ
  chu kỳ nhu cầu, benchmark chính sách mức cố định/DP hữu hạn và hệ số ngưỡng
  0,5/1/2. Đây là profile nghiên cứu **sau cổng replication**, tách khỏi
  `AUTHOR_EXPERIMENT`.
- Profile sau cổng thay đổi cách ghi tồn kho trong ngày chờ, đầu vào thống kê
  Meta và xử lý ngày kết thúc. Không chuyển bảo đảm lý thuyết của bài báo sang
  các biến thể này.
- 377 lượt dùng fallback sau khi arm cố định bị loại; đó không phải lỗi chạy,
  nhưng các tương phản liên quan được đánh dấu không đủ điều kiện diễn giải như
  HQL cố định còn hoạt động.
- Các bảng là kết quả đã lưu từ seed 300–399, không phải lần chạy mới trong
  commit này. Không có sweep cận tin cậy cỡ `10^5` hoặc thí nghiệm Seoul/Mao/M5
  trong gói kết quả này.
