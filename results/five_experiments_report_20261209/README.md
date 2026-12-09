# Kết quả report mode TN1–TN5

Đã chạy hoàn tất: 30 trajectories học độc lập × 1.600 cycles (11.200 ngày mỗi trajectory); 20.000 evaluation paths, mỗi path 28 ngày, cho các phép đánh giá policy trong TN3–TN5.

- Mode: report; confidence_mode: practical.
- Seed cơ sở: 20261116.
- Hoàn tất (UTC): 2026-12-09T02:32:09Z.
- Thời gian tính theo manifest: 121.8 giây.
- 10 hình, mỗi hình có PNG và SVG; 13 bảng CSV.
- Kiểm tra nội bộ notebook và kiểm tra độc lập về cấu hình, seed, số dòng, độ dài quỹ đạo: PASS.

Mở report.html để xem kết quả, hoặc gong_simchi_5_experiments_report.ipynb để xem mã và output từng cell. configuration.json ghi cấu hình; manifest.json ghi danh mục output; verification.json ghi kiểm chứng; SHA256SUMS.txt ghi mã băm.

Nguồn: notebooks/gong_simchi_5_experiments.ipynb tại commit 010678e8e078172f3d01b2c1d37c0e47b11abc99. Chỉ thay MODE thành report và đổi thư mục output; giữ thuật toán, seed, confidence_mode và các tham số khoa học khác. Bản quick được giữ nguyên.

Notebook dùng biến thể Meta-HQL thực hành trên lưới hữu hạn; TN4–TN5 dùng DP biết phân phối. Đây là lần chạy mới, không xác nhận thời điểm hay trạng thái lần chạy trước. Phần diễn giải tĩnh trong notebook được giữ từ nguồn; các bảng và hình trong report.html được lấy từ lần chạy mới này.
