# Thực nghiệm bổ sung sau cổng replication

Thư mục này xử lý ba câu hỏi của phần 6.3–6.5 trong dàn ý HQL/Meta-HQL:
ngày chờ và điều phối, giá trị tính chu kỳ, độ nhạy với chu kỳ khai báo.
Đọc [kế hoạch và lịch sử sửa thiết kế](PLAN.md) trước khi dùng các con số.

## Bản nào là bằng chứng cuối?

- **Replication:** notebook người học cung cấp chứa chứng nhận seed 0–99 và hai
  trường hợp Rossmann. Ba đối chiếu toàn trạng thái được chạy mới, không gọi
  chứng nhận 100 seed đã lưu là 100 seed vừa chạy lại.
- **Kết quả xác nhận mới:**
  [`results/presentation_study_confirmed_20261201`](../../results/presentation_study_confirmed_20261201),
  19 cấu hình × 100 seed **300–399**, 5.000 ngày thực/lượt.
- **Lượt chẩn đoán:** `presentation_study_20261201` (100–199) và
  `presentation_study_final_20261201` (200–299) là lịch sử, đã được đánh dấu
  `STATUS.txt`; không dùng làm kết quả xác nhận cuối.
- **Quick cũ:** vẫn là thăm dò trên mô hình, tỷ lệ chi phí và thuật toán khác;
  không trộn số thô với ma trận mới.

## Quyền quan sát và các can thiệp được khai báo

`author_engine.py` là nguyên văn lõi độc lập trong notebook, có SHA-256 khớp
chứng nhận. Tệp này không bị sửa để làm đẹp kết quả. Mã tác giả và CSV Rossmann
không được sao chép vào thư mục Git này.

`study.py` kế thừa lõi, dưới nhãn **POST_PARITY_PHYSICAL**:

1. Ghi đúng tồn kho vật lý trong ngày chờ; so hai quy tắc bổ sung/không đặt.
2. HQL chỉ nhận doanh số đã quan sát qua một giao diện chặn ngày tương lai.
3. Meta dùng tổng thưởng **doanh số − tồn cuối ngày** để so arm. Nguồn dùng
   chi phí có nhu cầu đầy đủ; giữ cách đó trong replication, thay riêng ở nghiên
   cứu chỉ có doanh số. Với một chu kỳ đúng/bội đủ chu kỳ, phần nhu cầu cộng thêm
   có cùng kỳ vọng giữa các pha cắt. Không áp dụng lập luận này cho stress test
   trộn sai pha.
4. Chỉ cập nhật sau episode đủ H ngày; dừng ở đúng T, không có cập nhật rỗng.
5. Arm cố định bị loại sẽ chuyển sang không đặt dự phòng và được ghi rõ. Không
   trình bày nó như đối chứng HQL hoạt động liên tục, không loại seed xấu.

Đây là nghiên cứu sau replication, **không** chứng nhận toàn bộ thuật toán và
ngưỡng lý thuyết của bài báo. Các quy ước cửa sổ mẫu, giá trị tiếp diễn, lịch học
và ngưỡng thực nghiệm còn được giữ theo đặc tả nguồn, trừ can thiệp đã nêu.

## Chạy lại

Cần Python, NumPy, pandas, SciPy, Matplotlib. `checks.py` dùng assert trực tiếp,
không cần pytest. Từ gốc repo:

```bash
GATE_ROOT="/path/private_replication_gate"
mkdir -p "$GATE_ROOT/evidence"
cp replication/independent_author_convention/evidence/fresh_gates.json "$GATE_ROOT/fresh_gates.json"
cp replication/independent_author_convention/evidence/verification_certificate.json "$GATE_ROOT/evidence/"
cp replication/independent_author_convention/evidence/uploaded_notebook_sha256.txt "$GATE_ROOT/"
python experiments/presentation_study/checks.py
python experiments/presentation_study/run.py --source-root "$GATE_ROOT" --out results/presentation_study_confirmed_20261201 --workers 4
python reports/presentation_study/analyze.py results/presentation_study_confirmed_20261201
python reports/presentation_study/build_artifacts.py results/presentation_study_confirmed_20261201 "/path/report_output"
```

Các tệp gate được sao chép từ chứng cứ đã công bố; lệnh trên không chạy lại
100 seed replication. Muốn xác minh mới toàn bộ 102 trường hợp, tải các đầu vào
được cấp phép riêng và chạy `replication/independent_author_convention/verify_102.py`.
Nếu đổi mã/cấu hình, dùng thư mục kết quả mới; bộ chạy không trộn cache từ các
giao thức khác. Source snapshot được giữ trong mỗi lượt.
Tạo PDF cần XeLaTeX; tạo Word cần Pandoc. Phân tích CSV không cần hai công cụ này.

## Chứng cứ kiểm tra và thống kê

`checks.py` kiểm tra DP bằng vét cạn mọi trạng thái bài toán nhỏ, nguồn nhu cầu,
bảo toàn mean khi thay biên độ, không nhìn tương lai, và đồng nhất Q/V/ứng viên
giữa cập nhật bằng nhu cầu đầy đủ với cập nhật chỉ nhận doanh số trên mọi cấu
hình pilot. Kiểm tra khác giữ cùng doanh số nhưng đổi phần nhu cầu ẩn để xác nhận
cả Meta không sử dụng thông tin đó. Không dùng pilot chọn ngưỡng theo hiệu suất.

`analyze.py` phát lại độc lập 2.700 đường quyết định đã lưu để kiểm tra điều kiện
khả thi và chi phí. Mỗi seed là một mẫu độc lập. Tám so sánh chính có CI đồng thời
Bonferroni; các so sánh phụ có CI từng phép so sánh và được gắn nhãn. Có bootstrap
ghép cặp 10.000 lần, kết quả hai nửa seed và mọi cờ dự phòng trong CSV.

Tổng chi phí ngày chờ không phải switching regret; chênh với arm cố định không
tách riêng chi phí nhân quả của bandit. DP là tối ưu chính xác cho mô hình hữu
hạn được khai báo, không tự xác minh mọi benchmark trong mã bổ trợ của tác giả.
