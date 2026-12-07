# Báo cáo Kỹ thuật Day 21 · DMS Annotation & Quality Lab (Nhóm VPTT · `day21-g01`)

## 1. Tổng quan dữ liệu, bản quyền và kiểm tra nguồn (Metadata & Modality)

Gói đề `day21-g01` gồm **3 video tổng hợp** (`640×480`, CFR `30/1 fps`, mỗi clip `480` frame = `16.00 s`, `driver_id = drv-g01`) và **12 ảnh landmark** (9 khung hình tổng hợp từ 3 clip + 3 ảnh mặt người thật nguyên bản từ tập công khai **LaPa**):

| Clip / Ảnh | Loại & Modality | Giấy phép / Permission ref | Nội dung kịch bản chính |
|---|---|---|---|
| `g01-c1` (480f) + 3 PNG | `synthetic_rgb` | `CC0-synthetic` / `perm-synth-0001` | `fatigue`: nhắm mắt dài, chớp mắt ngắn, mắt lệch `asymmetric`, ngáp cận ngưỡng 29f, nhắm mắt chạm biên cuối clip. |
| `g01-c2` (480f) + 3 PNG | `simulated_gray` (không ghi là NIR) | `CC0-synthetic` / `perm-synth-0001` | `distraction`: điện thoại trong cabin nhưng nhìn đường, cúi đầu nhìn đùi (`other`), quay đi (`outside`), quay đầu phải (`mirror`/`side`), nhìn điện thoại 29f, nhìn bảng đồng hồ (`cluster`). |
| `g01-c3` (480f) + 3 PNG | `synthetic_rgb` | `CC0-synthetic` / `perm-synth-0001` | `occlusion`: đeo kính cận gọng mảnh, chớp mắt đúng ngưỡng dưới 15f, khẩu trang y tế, mờ chuyển động (`blur`), tay che mắt trái (`hand`), kính râm đen (`sunglasses`), ngáp 30f. |
| `g01-c1r`, `c2r`, `c3r` (3 JPG) | `rgb` (ảnh thật LaPa) | `LaPa-non-commercial-teaching` / `lapa-licence-teaching` | `c1r`: quay nghiêng 3/4 nhìn xuống; `c2r`: mặt bên trái đeo kính râm phi công (bỏ qua người thứ 2 bên phải); `c3r`: đeo kính tím cười há miệng lớn, tóc mái che lông mày. |

Tất cả bản xuất CVAT đều ở dạng **annotations-only**, không đính kèm ảnh/video hay thông tin cá nhân trong repo công khai.

---

## 2. Phân tích ca khó & Quy ước xử lý trên từng clip và ảnh LaPa

### 2.1 Video state & event (`1440` frame tổng cộng, `1432` frame quan sát được)

1. **Ranh giới ngưỡng thời lượng sự kiện ở 30 fps (`TIME-01`)**:
   - `g01-c1` có hai đoạn `eye=closed` dài đúng **16 frame** (`18..33` và `278..293`, bằng `0,533 s > 0,5 s`) → gán `eyes_closed_event=true`, đạt `confirmed`. Đoạn chớp mắt `193..195` (3f) và đoạn `half` `230..248` (19f) đều giữ `eyes_closed_event=false`.
   - `g01-c3` có đoạn `eye=closed` `15..29` dài đúng **15 frame** (`0,500 s`, không thỏa `> 0,5 s`) → giữ `eye=closed` nhưng `eyes_closed_event=false`.
   - `g01-c1` có đoạn `mouth=yawn` `331..359` dài **29 frame** (`0,967 s < 1,0 s`) → giữ `mouth=yawn` nhưng `yawn_event=false`. Ngược lại `g01-c3` `282..311` đạt đúng **30 frame** (`1,000 s`) → `yawn_event=true` (`confirmed`).
   - `g01-c2` có đoạn `20..30` (11f) điện thoại xuất hiện ở góc trái nhưng mắt tài xế vẫn nhìn thẳng (`gaze=road`, `phone_event=false`); đoạn `267..295` cúi đầu nhìn điện thoại kéo dài **29 frame** (`< 30f`) → `head=down, gaze=phone`, nhưng `phone_event=false`.
2. **Ca chạm biên clip (`partial_event`)**:
   - `g01-c1` `468..479` (12f nhắm mắt kéo dài đến hết frame cuối 479): vẫn đặt `eyes_closed_event=true` kèm `review_reason=partial_event`, `can_review=true`. Sau chuẩn hóa nhận `status=pending` (không tính là positive hay error).
3. **Bất đối xứng mắt (`asymmetric`), khuất hoàn toàn (`outside`), mờ (`blur`) và che khuất (`occlusion`)**:
   - `g01-c1` `140..147` (`eye_left=closed`, `eye_right=open`): tổng hợp theo §4.1 thành `eye=unknown`, `review_reason=asymmetric`, `can_review=true`, `eyes_closed_event=unknown`.
   - `g01-c2` `118..125` (8f tài xế quay hẳn ra sau, không thấy mặt): đặt `outside=1` trên track tại frame `118`, bỏ qua các frame `119..125` và mở lại keyframe `outside=0` tại `126`. Normalizer ghi `visible_track=0` và không nội suy nối qua khoảng khuất.
   - `g01-c3` `127..135` (9f mờ chuyển động): gán `eye_left/eye_right/eye/mouth/gaze=unknown`, `review_reason=blur`, `can_review=true`, toàn bộ event=`unknown`.
   - `g01-c3` khẩu trang (`70..99`, `349..381`) → `mouth=occluded, yawn_event=unknown`; tay che mắt trái (`164..177`) → `eye_left=occluded, eye=occluded, eyes_closed_event=unknown`; kính râm (`217..246`) → `eye_left=eye_right=eye=occluded, gaze=unknown, eyes_closed_event=phone_event=unknown`.
4. **Phân biệt hướng đầu và hướng nhìn (`g01-c2`)**:
   - `55..79`: `head=down, gaze=other` (nhìn xuống lòng/đùi, không có điện thoại).
   - `162..180`: `head=right, gaze=mirror` (quay đầu sang phải theo ảnh, đồng tử cân đối hướng gương).
   - `211..228`: `head=right, gaze=side` (quay đầu phải kết hợp liếc hẳn sang góc phải ngoài cửa).
   - `376..399`: `head=front, gaze=cluster` (đầu giữ thẳng, mắt liếc xuống cụm đồng hồ).

### 2.2 Landmark 50 điểm trên 9 ảnh tổng hợp và 3 ảnh thật LaPa

- **9 ảnh tổng hợp**: toàn bộ 7 cụm + 1 box `face` (`face_uid=<clip>-drv`) cùng nằm trong `group_id=1`. Trên `g01-c3_f00095.png` (khẩu trang), `p10–p11` visible, `p12–p13` occluded (`mask`), cụm `moingoai` & `moitrong` đặt `outside` kèm `visibility_reason=mask` (không dùng `(0,0)` trong CSV chuẩn hóa). Trên `g01-c3_f00170.png`, `mattrai` ước lượng đối xứng ở trạng thái `occluded` (`hand`). Trên `g01-c3_f00217.png`, cả hai mắt đặt `outside` (`sunglasses`).
- **3 ảnh thật LaPa**: theo quy định §4.4, **không đặt điểm nào `outside`** vì điểm `outside` tính là sai vị trí khi chấm theo nhãn gốc LaPa. Do đó, mắt dưới kính râm ở `g01-c2r` được ước lượng vị trí giải phẫu và gán `occluded` (`sunglasses`), mắt xa góc nghiêng ở `g01-c1r` gán `occluded` (`pose`), và lông mày dưới tóc mái ở `g01-c3r` gán `occluded` (`hair`). Với `g01-c2r` có 2 người, chỉ gán duy nhất người bên trái gần tâm `(262, 302)`.

---

## 3. So sánh QC Trước / Sau (Before vs After) và Quyết định Release

Lượt kiểm tra 1 (`exports/before/`) phát hiện **18 flag** (`5 error`, `13 review`, `0 blocker`). Sau khi Reviewer (Thành viên B) kiểm tra từng flag trên frame/ảnh và Annotator A/B/C sửa các lỗi thật trong `exports/after/`, số liệu theo **từng tầng độc lập** (không cộng mẫu số giữa frame, điểm mốc và sự kiện) như sau:

| Tầng kiểm tra | Mẫu số (`n`) | Lỗi xác nhận Before | Tỷ lệ Before | Lỗi xác nhận After | Tỷ lệ After | Ngưỡng Release |
|---|---:|---:|---:|---:|---:|---:|
| `A_state_frames` (frame quan sát được) | 1432 | 18 (`EYE_AGGREGATE_MISMATCH` 8f c1 + `UNKNOWN_NO_REASON` 10f c2) | 1.26% | **0** | **0.00%** | ≤ 5% |
| `A_landmark_points` (điểm mốc) | 600 | 20 (`OUTSIDE_REASON` thiếu lý do mask trên `c3_f00095`) | 3.33% | **0** | **0.00%** | ≤ 5% |
| `B_events` (sự kiện được kiểm) | 4 | 3 (`eyes_closed` cắt sớm 1f ở c1; gán nhầm `phone` 29f ở c2; sót `yawn` 30f ở c3) | 75.00% | **0** | **0.00%** | ≤ 5% |
| **Quyết định (`qc_summary.json`)** | — | **`Rework (batch)`** (B_events > 10%) | — | **`Release`** | — | Mọi tầng ≤ 5% |

Trong `reports/after/`, còn **7 flag mức `review`** (`0 blocker`, `0 error`): gồm 1 cờ `EVENT_DURATION` cho sự kiện `pending` chạm biên cuối `g01-c1` (`468..479`) và 6 cờ `VISIBILITY_MIN` hợp lệ trên các cụm bị che khuất (`hand`, `sunglasses`, `pose`, `hair`). Tất cả 18 mục trong `qc/review_log.csv` và 54 dòng của `qc/qc_form.csv` đã được kiểm chứng kèm bằng chứng.

---

## 4. Đồng thuận gán độc lập (Overlap `g01-c1` vs `g01-c1-r2`) và Phân xử

Thành viên D gán độc lập lại `g01-c1` và 3 ảnh tổng hợp của `g01-c1` không xem trước bản của A. Kết quả `dms_lab compare --intersect` (`qc/agreement.json`):

- **State frames (`n = 480`)**: chỉ lệch `14 / 480` frame tại các điểm chuyển tiếp ±1–2 frame (`frame_error_rate = 2.92%`).
  - `eye`: agreement `97.88%` (`n=472`, κ = `0.925`, macro-F1 = `0.929`, `unknown_agreement = 7/8` trên đoạn `asymmetric`).
  - `mouth`: agreement `99.38%` (`n=480`, κ = `0.975`, macro-F1 = `0.984`).
  - `head`, `gaze`, `yawn_event`, `phone_event`: agreement `100.0%`.
  - `eyes_closed_event`: agreement `99.36%` (`n=472`, κ = `0.963`).
- **Events (`tiou >= 0.5`, `tol = 3f`)**: `TP = 2, FP = 0, FN = 0, F1 = 1.00`, `boundary_violations = 0` (`18..33` vs `19..34`: tIoU = `15/17`, sai biên `1f`; `278..293` vs `277..293`: tIoU = `16/17`, sai biên `1f`; ca `468..479` đều được cả hai người gán `pending`).
- **Landmarks (`n = 150` điểm trên 3 ảnh)**: `150/150` điểm khớp trạng thái và nằm trong dung sai ±5 px (`point_error_rate = 0.0`, **NME = `0.00333`**).
- **Phân xử bất đồng**: Reviewer B đối chiếu trực tiếp pixel chuyển tiếp của video `g01-c1.mp4`: xác nhận `eye=closed` bắt đầu đúng tại frame `18..33` và `278..293`, `mouth=talk` tại `71..109`, `mouth=yawn` tại `331..359` và `asymmetric` tại `140..147`; giữ bản `after` của A làm bản chuẩn sau phân xử.

---

## 5. Kết quả Bonus (+20 điểm: Hướng A & Hướng C)

- **Bonus A (`submission/bonus/geom_checker.py`)**: Kiểm tra giao cắt cạnh thực sự (*proper intersection*), môi trong nằm ngoài môi ngoài, và thứ tự ID giải phẫu chuẩn hóa theo tỷ lệ mặt. Đạt **Precision = 1.00, Recall = 1.00** trên 16 ca Core Suite (`3.562 ms`), **0 flag** trên `submission/normalized/`, `submission/exports/overlap/`, `fixtures/public/clean` và `demo/offline/exports/after`; đo được `FN=1` ở ca trượt điểm liền kề không giao cắt trên Stress Suite (chi tiết trong `submission/bonus/README.md`).
- **Bonus C (`submission/bonus/eye_signal_checker.py`)**: Tính EAR 6 điểm theo `config/skeleton50.yaml` đối chiếu với `eye_left`/`eye_right` trên anchor video, kết hợp proxy PERCLOS theo clip có kiểm soát độ phủ `< 80%`. Đạt **Precision = 1.00, Recall = 1.00** trên 12 ca Core Suite (`1.309 ms`), phân tích định lượng đánh đổi `FP=1` (nheo mắt `EAR=0.070`) và `FN=1` (`closed EAR=0.19`) trên Stress Suite. Ghi nhận PERCLOS proxy 16s: `g01-c1 = 9.96%` (`coverage 98.33%`), `g01-c2 = 0.85%` (`98.33%`), `g01-c3 = 3.51%` (`88.96%`), **0 xung đột EAR-state**.

---

## 6. Hạn chế và Lưu ý kỹ thuật

1. **Khoảng cách miền (Domain gap) tổng hợp vs camera cabin thật**: Clip tổng hợp có đường biên vector sắc nét, không phản ánh nhiễu ánh sáng hồng ngoại NIR, phản chiếu kính ban đêm hay chuyển động đầu liên tục 3D ngoài thực tế; `g01-c2` là `simulated_gray`, tuyệt đối không diễn giải như dữ liệu NIR.
2. **Giới hạn cửa sổ PERCLOS 16 giây**: Chỉ số PERCLOS proxy tính trên clip 16 giây không tương đương chuẩn PERCLOS-60s trong đánh giá buồn ngủ lâm sàng hoặc tiêu chuẩn Euro NCAP.
3. **Ảnh thật LaPa không phải bối cảnh trong xe**: Ba ảnh LaPa giúp rèn kỹ năng gán 50 điểm trên mặt người thật nhưng khác phân bố góc camera DMS trong buồng lái.
4. **Checker không thay thế gold (`accuracy: not_evaluated`)**: Bộ quy tắc tự động chỉ kiểm tính nhất quán cấu trúc/logic nội bộ; độ chính xác tuyệt đối so với gold ẩn chỉ được chấm khi đối chiếu với đáp án của Coach. Schema `v1.1` hiện vẫn ở trạng thái đề xuất chờ duyệt chính thức khi áp dụng dự án thật.
