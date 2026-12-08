# Kế hoạch thực nghiệm bổ sung cho bài thuyết trình HQL và Meta-HQL

Ngày chốt thiết kế: 01/12/2026 (Asia/Seoul), trước khi xem kết quả seed mới.

## Mục tiêu và ranh giới

Giữ kết quả replication trong phần 5 làm cổng xác nhận chương trình; dùng phần 6
để trả lời các câu hỏi thực nghiệm riêng. Không gán bảo đảm lý thuyết cho quy ước
thực nghiệm hoặc cho biến thể. Không gộp số liệu quick cũ với kết quả mới.

Đầu vào đã nhận: `Gong_SimchiLevi_Experimental_Replication_EN.ipynb`, SHA-256
`b0a77465846c452dcf493291e4971c752cdb9d08ed2bd47eb037484d8eb87310`.
Lõi độc lập khôi phục từ notebook có SHA-256
`fd22c261f961463bd53666d766c1abaeaab700dfb10d30252a65fedf53b7b479`.
Gói tác giả và dữ liệu gốc ở ngoài Git; giữ nguyên nội dung và checksum.

## Trình tự và tiêu chí hoàn tất

1. **Cổng replication:** kiểm tra toàn bộ asset; chạy lại đối chiếu trạng thái đầy
   đủ cho synthetic seed 0 và hai trường hợp Rossmann. Dừng công bố kết quả mở
   rộng nếu cổng thất bại. Chứng nhận 100 seed đã lưu phải được ghi đúng là bằng
   chứng đi kèm, không gọi là 100 seed vừa chạy lại.
2. **Lõi mở rộng:** kế thừa lõi đã khớp; sửa ghi nhận tồn kho ngày chờ trong một
   profile riêng, kiểm tra phản hồi chỉ từ doanh số, giữ ngân sách đúng 5.000 ngày
   và khai báo xử lý ngày cuối/arm không còn hoạt động. Cấu hình mặc định phải
   giữ được kết quả trước đó tại những nơi không có can thiệp.
3. **Kiểm tra trước chạy lô:** cân bằng tồn kho, kiểm duyệt thông tin, không dùng
   nhu cầu tương lai; kiểm tra DP bằng vét cạn bài toán nhỏ. Pilot seed 10000–10002
   chỉ kiểm tra tính đúng, không chọn tham số theo hiệu suất.
4. **Chạy xác nhận cuối:** seed 300–399, khác 0–99 của replication và 100–299 của
   các lượt chẩn đoán; 5.000 ngày thực mỗi seed.
   Cùng đường nhu cầu cho các phương pháp trong một cặp. Cùng sốc ngẫu nhiên giữa
   các mức biên độ. Lưu mọi thất bại, fallback và kiểm tra vật lý; không loại seed
   có kết quả xấu.
5. **Phân tích:** mỗi seed là một đơn vị thống kê. Báo chi phí/ngày, chênh lệch
   ghép cặp và khoảng tin cậy t 95%; bổ sung bootstrap ghép cặp để kiểm tra độ bền.
   Lưu khoảng từng phép so sánh và khoảng Bonferroni đồng thời cho tám so sánh
   chính: một quy tắc chờ, bốn chu kỳ khai báo và ba mức biên độ (H=5 so H=1).
   Các đối chứng từng arm, ngưỡng và learner–oracle là phân tích bổ sung; không
   suy ra bảo đảm đồng thời cho cả ma trận từ khoảng từng phép so sánh.
   Kiểm tra hướng kết quả ở hai nửa seed; không dùng ngày liên tiếp làm mẫu độc lập.
6. **Bài nói:** xuất bảng, hình, báo cáo diễn giải, mã/cấu hình chạy lại; cập nhật
   6.3–6.5 và phần đánh giá trong dàn ý, cập nhật tài liệu hướng dẫn sau khi kiểm
   tra các kết luận với bảng dữ liệu.

## Ma trận đã định trước

- **Ngày chờ/tầng Meta:** nhu cầu giả lập theo nguồn (chu kỳ thật 5); so sánh
  bổ sung đến trần khi chờ đúng pha với không đặt khi chờ; cả hai giữ tồn kho vật
  lý. Thêm năm đối chứng HQL cố định tại từng pha cắt, không chọn pha đẹp sau khi
  xem seed. So sánh Meta với arm cố định là hiệu ứng toàn bộ chính sách, không
  phải phép tách riêng chi phí nhân quả của một lần chuyển. Đo riêng chi phí mô
  hình, số ngày chờ và thời gian tính toán.
- **Chu kỳ khai báo:** chu kỳ thật 5, khai báo 1, 4, 5, 6, 10; cùng T. Khai báo
  10 là bội hợp lệ, còn 1/4/6 trộn các pha khác phân phối trong mô hình này. H thay
  đổi cả số bản sao, dữ liệu mỗi bản và các công thức phụ thuộc H; không gọi đây
  là hiệu ứng chỉ do sai nhãn pha.
- **Giá trị của tính chu kỳ:** trung bình pha `6 + a*(5,0,-3,-4,2)`, a=0,0.5,1;
  sốc đều rời rạc từ -1 đến 1, bước 0,1. Mọi pha có trung bình dương và trung bình
  toàn chu kỳ giữ nguyên bằng 6. So sánh learner khai báo 5 và 1, đồng thời tách
  khoảng cách của chính sách mức cố định biết phân phối với DP biết phân phối.
  Không gọi chênh lệch learner–oracle là riêng giá trị của thông tin pha.
- **Độ bền ngưỡng thực nghiệm:** hệ số ngưỡng 0,5; 1; 2 trên mô hình nguồn, khai
  báo 5. Đây là ngưỡng thực nghiệm của lõi nguồn, không phải chứng nhận cận lý thuyết.

## Cách đọc kết quả bắt buộc

Chi phí trong ngày chờ không bằng chi phí tăng thêm do chờ. Chi phí quan sát trên
một đường nhu cầu có thể thấp hơn oracle kỳ vọng vì nhiễu; không cắt chênh lệch âm.
DP hữu hạn chỉ tối ưu mô hình/lưới/phân phối/giá trị cuối kỳ đã khai báo. Số lần
chạy cấu hình không bằng số seed độc lập. Mọi kết quả ngoài giả định chu kỳ đúng
phải được ghi là stress test. Cấu hình và mã nguồn được băm trước chạy; mọi sửa
sau pilot được ghi lại trước khi chạy seed báo cáo.

## Điều chỉnh thiết kế sau các lượt chẩn đoán

Lượt 100–199 được giữ nguyên ở `results/presentation_study_20261201`. Nó phát
hiện hai vấn đề cần ghi rõ trước báo cáo: (1) H=1 có thể nhận các lời gọi cập nhật
rỗng sau khi nguồn đã ngừng tăng đồng hồ; (2) các bản sao cố định có thể bị loại,
khiến chính sách không đặt dự phòng chiếm gần cả kỳ. Không dùng lượt này làm
kết quả xác nhận cuối, không điều chỉnh tham số theo chiều chi phí tốt hơn.

Lượt 200–299 được giữ ở `results/presentation_study_final_20261201`. Kiểm tra
đường thông tin sau đó phát hiện thống kê tầng Meta của nguồn dùng chi phí có
nhu cầu đầy đủ; bảo vệ riêng hàm cập nhật HQL là chưa đủ cho tuyên bố chỉ nhận
doanh số. Profile xác nhận cuối dùng tổng phần thưởng quan sát được S-I trong
mỗi episode cho so sánh arm. Vì r_obs = -c + D, với H=5 hoặc bội 10, tổng kỳ vọng
nhu cầu qua một episode đủ H ngày như nhau giữa các pha cắt. Giữ riêng điều kiện
này với các stress test khai báo sai. Kiểm tra mới yêu cầu hai chuỗi nhu cầu ẩn
khác nhau nhưng cùng doanh số/tồn kho phải cho cùng Q/V, lịch sử arm và quyết định.

Các điều chỉnh cơ chế dừng và đường thông tin không được gọi là tương đương mã
tác giả; đây là profile sau cổng replication. Giữ nguyên ngưỡng, lưới, lịch học,
ma trận và tám so sánh chính; chạy xác nhận độc lập trên seed 300–399, lưu mã
nguồn trước chạy. Không chọn lại thiết kế theo mean chi phí tốt hơn.

Profile cuối dừng đúng T, chỉ cập nhật sau một episode H ngày hoàn chỉnh và không
cập nhật khi không có ngày mới. Giữ nguyên mọi công thức học, cửa sổ mẫu, ngưỡng,
ma trận 19 cấu hình và tám so sánh chính. So với nguồn, đây là can thiệp cuối kỳ
được khai báo cùng sửa ghi tồn vật lý và giao diện học chỉ nhận doanh số.

Giữ đủ năm đối chứng arm cố định để công bố tỷ lệ bị loại. Với arm có lần phải
dùng chính sách dự phòng, chi phí là của **HQL cố định + dự phòng**, không dùng
nó để kết luận lợi ích của Meta so với một HQL còn hoạt động. Không bỏ seed đó,
không chọn arm theo chi phí sau khi xem dữ liệu. Các so sánh phụ không có đối
chứng hoạt động suốt kỳ được đánh dấu không đủ điều kiện diễn giải.
