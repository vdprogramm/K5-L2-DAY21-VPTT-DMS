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

### A. Bộ kiểm chứng chuẩn (Core Controlled Suite — 28 ca)

| Module | Số ca | Ca hợp lệ (TN / FP) | Ca lỗi (TP / FN) | Precision | Recall | F1 | Thời gian |
|---|---:|---:|---:|---:|---:|---:|---:|
| Bonus A (`geom_checker`) | 16 | 8 / 0 | 8 / 0 | 1.00 | 1.00 | 1.00 | 3.562 ms |
| Bonus C (`eye_signal_checker`) | 12 | 6 / 0 | 6 / 0 | 1.00 | 1.00 | 1.00 | 1.309 ms |

### B. Bộ kiểm biên định lượng (Stress / Borderline Suite — 8 ca)

| Module | Số ca | Kết quả đo được | Phân tích FP / FN thực tế |
|---|---:|---|---|
| Bonus A (`geom_checker`) | 4 | `TN=3, FP=0, TP=0, FN=1` (`0.553 ms`) | Xoay đầu tới 25°–60° (`stress_roll_*`) và môi chạm nhau (`stress_inner_touch_valid`) không bị báo nhầm (`FP=0`). Tuy nhiên ca trượt 1 điểm liền kề không tạo giao cắt (`p15` trượt sát `p16`) không kích hoạt `X_GEOM_SELF_INTERSECT` (`FN=1`). |
| Bonus C (`eye_signal_checker`) | 4 | `TN=2, FP=1, TP=0, FN=1` (`0.214 ms`) | `eye=half` (`EAR=0.16`) và khoảng `outside` giữ phủ `80%` không báo nhầm (`TN=2`). Ca nheo mắt hẹp `EAR=0.070 < 0.08` bị báo nhầm (`FP=1`), và ca `eye=closed` nhưng `EAR=0.19 < 0.20` bị bỏ sót (`FN=1`) — minh họa rõ đánh đổi giữa hai ngưỡng `0.08` / `0.20`. |

### C. Đối chứng trên toàn bộ dữ liệu thực tế trong repo

| Tập dữ liệu | Số mặt | Số state frame | Bonus A flags | Bonus C flags |
|---|---:|---:|---:|---:|
| `submission/normalized/` (`g01` after) | 12 | 1440 | **0** | **0** |
| `submission/exports/overlap/` (`g01-c1-r2`) | 3 | 480 | **0** | **0** |
| `fixtures/public/clean` | 2 | 120 | **0** | **0** |
| `fixtures/public/corrupt` | 2 | 120 | **0** | **0** |
| `demo/offline/exports/after` | 12 | 480 | **0** | **0** |

### D. PERCLOS proxy trên dữ liệu nhóm (`submission/normalized/`)
- `g01-c1`: `47 / 472 = 9.96%` (`coverage = 98.33%`, `status = ok`, cửa sổ 16 s)
- `g01-c2`: `4 / 472 = 0.85%` (`coverage = 98.33%`, `status = ok`, cửa sổ 16 s)
- `g01-c3`: `15 / 427 = 3.51%` (`coverage = 88.96%`, `status = ok`, cửa sổ 16 s)

> Lưu ý: PERCLOS proxy trên clip 16 giây chỉ dùng sàng lọc cấp đoạn ngắn, không thay thế chuẩn PERCLOS-60s trong đánh giá buồn ngủ lâm sàng. Mọi cờ do Bonus A & C sinh ra đều chỉ đóng vai trò **review request**, không tự động sửa nhãn gốc.
