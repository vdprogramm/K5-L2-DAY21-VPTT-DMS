# Bonus Extensions — Day 21 DMS Lab (Nhóm VPTT · `day21-g01`)

Nhóm thực hiện **2 hướng bonus** (chỉ đọc, tuân thủ giao diện `dms_lab.student_extensions.protocol.Extension`, tiền tố `X_`, không sửa dữ liệu nhãn gốc):

1. **Bonus A — Geometry Checker** (`geom_checker.py`, phụ trách: Nguyễn Khánh Tùng)
2. **Bonus C — Eye Signal EAR & PERCLOS Proxy** (`eye_signal_checker.py`, phụ trách: Đinh Thành Vinh)

---

## 1. Tài liệu kỹ thuật đã tham khảo

- **CVAT Skeletons & Formats**: https://docs.cvat.ai/docs/annotation/manual-annotation/shapes/skeletons/
- **Soukupová & Čech (2016)**: *Real-Time Eye Blink Detection using Facial Landmarks* (21st Computer Vision Winter Workshop) — công thức EAR 6 điểm chuẩn hóa theo khoảng cách hai khóe mắt.
- **PERCLOS Review (2023)**: https://pmc.ncbi.nlm.nih.gov/articles/PMC10108649/ — yêu cầu độ phủ mẫu hợp lệ (coverage gate) và giới hạn cửa sổ đo (16 giây chỉ là proxy cấp clip, không thay thế PERCLOS-60 giây chuẩn lâm sàng).
- **Schema nội bộ**: `config/skeleton50.yaml` (ánh xạ EAR 6 điểm: mắt trái `corners=[14,18], pairs=[[15,21],[17,19]]`; mắt phải `corners=[22,26], pairs=[[23,29],[25,27]]`).

---

## 2. Thiết kế & Quy tắc kiểm tra

### Bonus A — `vptt_geometry_checker` (`geom_checker.py`)
Tất cả ngưỡng hình học được **chuẩn hóa theo đường chéo face box** (hoặc khoảng cách hai khóe mắt ngoài `||p14 - p26||`), **không** dùng ngưỡng pixel cố định:
- `X_GEOM_SELF_INTERSECT`: Kiểm tra giao cắt thực sự (*proper intersection*, loại trừ chạm đầu mút và đoạn trùng cộng tuyến) giữa các cạnh không kề nhau trong 4 cụm khép kín (`mattrai`, `matphai`, `moingoai`, `moitrong`). Nhờ đó mắt nhắm (`p15=p21, p16=p20, p17=p19`) và môi khép **không** bị báo nhầm.
- `X_GEOM_INNER_OUTSIDE_OUTER`: Kiểm tra điểm môi trong (`moitrong`, 42–49) có nằm trong đa giác môi ngoài (`moingoai`, 30–41) qua thuật toán *ray-casting* kèm dung sai biên chuẩn hóa `0.02 * scale`.
- `X_GEOM_ORDER_SWAP`: Kiểm tra thứ tự giải phẫu theo trục chuẩn hóa (lông mày trái/phải tăng dần theo x, sống mũi tăng dần theo y, khóe ngoài/trong mắt và mi trên/mi dưới đúng chiều, có độ rỗng `0.025 * scale` cho góc nghiêng đầu).

### Bonus C — `vptt_eye_signal_checker` (`eye_signal_checker.py`)
- `X_EAR_INVALID_DENOM`: Chỉ báo lỗi khi cả 6 điểm EAR đều được gán `visible` nhưng khoảng cách ngang hai khóe mắt `<= 1e-6`. Nếu có bất kỳ điểm nào `occluded`/`outside` → hàm `compute_ear` trả `(None, "unobservable")`, **không** chia cho 0 và không báo nhầm.
- `X_EAR_STATE_CONFLICT`: Đối chiếu EAR của ảnh anchor thuộc clip video với nhãn `eye_left` / `eye_right` tại frame tương ứng trong `states.csv` (báo lỗi nếu `closed` mà `EAR > 0.20`, hoặc `open` mà `EAR < 0.08`). Bỏ qua ảnh tĩnh LaPa (`g01-cNr`) vì không có track state.
- `X_PERCLOS_LOW_COVERAGE`: Tính `PERCLOS proxy = n_closed / n_valid` và `coverage = n_valid / n_total` trên từng clip; nếu `coverage < 80%` → trả `status = "insufficient"` (`perclos_proxy = None`) và phát flag `review`.

---

## 3. Lệnh chạy lại & Kiểm thử

Chạy từ thư mục gốc repository:

```bash
# Chạy unit tests (gồm cả ca hợp lệ và ca lỗi)
python -m pytest -q submission/bonus/test_bonus.py

# Chạy benchmark & xuất metrics ra submission/bonus/results.json
python submission/bonus/benchmark.py

# Chạy từng extension theo giao diện chính thức của toolkit trên dữ liệu đã chuẩn hóa
PYTHONPATH=submission/bonus python -m dms_lab.student_extensions.run \
  --module geom_checker --input submission/normalized --out submission/bonus/reports/geom

PYTHONPATH=submission/bonus python -m dms_lab.student_extensions.run \
  --module eye_signal_checker --input submission/normalized --out submission/bonus/reports/eye_signal
```

---

## 4. Kết quả thực nghiệm & Phân tích FP/FN

### Kết quả Benchmark trên tập kiểm chứng (Valid + Seeded Invalid)

| Module | Ca hợp lệ (TN / FP) | Ca lỗi (TP / FN) | Precision | Recall | F1 | Thời gian |
|---|---:|---:|---:|---:|---:|---:|
| Bonus A (`geom_checker`) | 4 / 0 | 4 / 0 | 1.00 | 1.00 | 1.00 | 1.136 ms |
| Bonus C (`eye_signal_checker`) | 3 / 0 | 3 / 0 | 1.00 | 1.00 | 1.00 | 0.226 ms |

### Kết quả chạy trên dữ liệu thật của nhóm (`submission/normalized/`)
- `vptt_geometry_checker`: **0 flags** trên cả 12 khuôn mặt (9 ảnh tổng hợp gồm mắt nhắm/che tay/khẩu trang/kính râm + 3 ảnh thật LaPa).
- `vptt_eye_signal_checker`: **0 flags** (EAR mọi điểm `visible` khớp hoàn toàn với `eye_left`/`eye_right`; độ phủ hợp lệ của 3 clip đều > 80%).
- **PERCLOS proxy (cửa sổ 16 giây — không thay thế PERCLOS-60s)**:
  - `g01-c1`: `47 / 472 = 9.96%` (`coverage = 98.33%`, `status = ok`)
  - `g01-c2`: `4 / 472 = 0.85%` (`coverage = 98.33%`, `status = ok`)
  - `g01-c3`: `15 / 427 = 3.51%` (`coverage = 88.96%`, `status = ok`)

### Phân tích False Positive / False Negative (FP/FN)
- **Nguy cơ FP ở Bonus A**: Khi khuôn mặt quay nghiêng quá sâu (> 45°) hoặc biểu cảm nghiêng đầu mạnh (`roll`), thứ tự đơn điệu theo trục `x` hoặc `y` tuyệt đối của lông mày/sống mũi có thể bị vi phạm nhẹ dù gán đúng. Cách giảm thiểu: đã cộng thêm khoảng rỗng chuẩn hóa `0.025 * face_diag`, và hướng phát triển tiếp theo là xoay hệ tọa độ về trục liên khóe mắt `(p14 -> p26)` trước khi kiểm đơn điệu.
- **Nguy cơ FN ở Bonus A**: Nếu 2 điểm liền kề trên một cạnh bị đổi chỗ (ví dụ `p15 ↔ p16`) nhưng biên vẫn lồi nhẹ hoặc chưa tạo giao cắt, `X_GEOM_SELF_INTERSECT` không bắt được — cần kết hợp `X_GEOM_ORDER_SWAP` mới phát hiện được hoán đổi thứ tự điểm trên cùng cung.
- **Nguy cơ FP/FN ở Bonus C**: Giá trị ngưỡng EAR phụ thuộc tỷ lệ giải phẫu từng người (ví dụ mắt hẹp tự nhiên khi nhìn xuống có EAR ~ `0.04–0.15` như ảnh LaPa `g01-c1r` có `ear_left = 0.0434`). Vì vậy ngưỡng xung đột được đặt bảo thủ (`closed > 0.20`, `open < 0.08`) và chỉ coi là **flag kiểm tra**, không tự động sửa nhãn.
