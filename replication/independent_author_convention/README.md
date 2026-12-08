# Đối chiếu độc lập với thí nghiệm bổ trợ của tác giả

Thư mục này cung cấp một engine HQL viết độc lập, một oracle quan sát nguyên
vẹn notebook bổ trợ của tác giả, chứng cứ đã lưu và lệnh để chạy lại đối chiếu.
Phạm vi là **thí nghiệm online bổ trợ được cung cấp**, không phải tái lập toàn
bộ bài báo hay xác minh các định lý.

## Bằng chứng đã có

`evidence/verification_certificate.json` ghi nhận **102/102 trường hợp khớp**:
100 seed tổng hợp (0–99), mỗi seed 5.000 ngày, và hai lần chạy Rossmann Store 2
(có/không lời khuyên). So sánh dùng vector chi phí từng ngày, trạng thái Q/V, tập
ứng viên, lịch sử arm, trạng thái arm còn hoạt động, biên cập nhật và ranh giới
điều phối. Tổng ghi nhận là 500.000 ngày tổng hợp, 113.219 cập nhật và 5.134
ranh giới điều phối. Chứng chỉ còn ghim SHA-256 của mã và đầu vào.

`evidence/fresh_gates.json` là ba cổng đầy đủ được chạy mới: seed tổng hợp 0,
Rossmann không lời khuyên và Rossmann có lời khuyên. Chúng đều khớp trên toàn
trạng thái. Tệp này tách biệt với chứng nhận 100 seed đã lưu; không gọi 100 seed
trong chứng chỉ là lượt vừa chạy mới.

## Chạy lại

Không phân phối notebook, dữ liệu Rossmann hay các tệp bổ trợ bên thứ ba trong
repo này. Tải gói chính thức theo điều khoản của nhà phát hành, giải nén ba tệp
sau vào một thư mục riêng và để nguyên bản:

- `final_synthetic.ipynb`
- `final_rossman.ipynb`
- `rossman.csv`

Cài Python 3.10 trở lên cùng NumPy, pandas và Matplotlib, rồi chạy từ gốc repo:

```bash
python replication/independent_author_convention/verify_102.py \
  --package-dir /path/to/official_supplement \
  --output /path/to/fresh_102_results.json
```

Oracle kiểm tra SHA-256 của notebook và CSV với các giá trị ghim trong
`reference_oracle.py`; nó không ghi lại hay sửa các tệp nguồn. Engine độc lập
không nhập hoặc thực thi thuật toán tác giả. Chạy đủ 102 trường hợp có thể mất
vài phút. Lượt chạy mới tạo JSON kết quả riêng.

## Ranh giới diễn giải

- Khớp mã bổ trợ xác nhận tính tương đương của cách thực thi trên các trường hợp
  này; nó không chứng minh tính đúng của thuật toán so với định lý.
- Không xác nhận toàn bộ hình/bảng của bài báo, benchmark offline, sweep cận tin
  cậy cỡ `10^5`, hay độ nhạy nhiều seed của một nghiên cứu mới.
- Các can thiệp về tồn kho ngày chờ, phản hồi chỉ qua doanh số và lịch kết thúc
  thuộc profile nghiên cứu sau cổng ở `experiments/presentation_study/`.
- Tệp hash notebook người dùng cung cấp nằm trong
  `evidence/uploaded_notebook_sha256.txt`; bản notebook và dữ liệu gốc được giữ
  ngoài repo.
