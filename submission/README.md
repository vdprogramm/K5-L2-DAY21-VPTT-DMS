# Bài nộp Day 21 · DMS Annotation & Quality Lab — Nhóm VPTT (`day21-g01`)

- **Repository nhóm**: https://github.com/vdprogramm/K5-L3-Track2-DAY21-VPTT-DMS
- **Tag nộp bài**: `day21-submission`
- **Mã gói đề**: `day21-g01` (`driver_id = drv-g01`)
- **Phiên bản công cụ & quy chuẩn**: `CVAT XML 1.1 (CVAT 2.83.0 local / tương thích 2.75.1), dms_lab 1.1.0, guideline dms-lab-v1.1, schema bai3-v1+lab-v1.1`

---

## 1. Bảng phân công & Đóng góp thành viên (Nhóm 4 người)

| Thành viên | MSSV | GitHub | Vai trò | Đóng góp |
|---|---|---|---|---|
| **A — Nguyễn Khánh Tùng** | `2A202603144` | `@sfpcshch` | Annotator A · Data Engineer · Bonus A | Gán nhãn clip `g01-c1` (`face_state` + 4 ảnh landmark `g01-c1`, `g01-c1r`); gom ZIP của nhóm, chạy `normalize`/`check`/`compare`/`qc`; thiết kế và kiểm thử Bonus A (`submission/bonus/geom_checker.py`). |
| **B — Võ Tiến Phát** | `2A202603130` | `@phattiendo` | Annotator B · Reviewer / Adjudicator | Gán nhãn clip `g01-c2` (`face_state` + 4 ảnh landmark `g01-c2`, `g01-c2r`); kiểm tra toàn bộ flag lượt 1 trên CVAT/ảnh, ghi quyết định & bằng chứng vào `qc/review_log.csv`, phân xử overlap và hoàn thiện phiếu `qc/qc_form.csv`. |
| **C — Phạm Đức Thọ** | `2A202603182` | `@thophamxt-bit` | Annotator C · Report Lead | Gán nhãn clip `g01-c3` (`face_state` + 4 ảnh landmark `g01-c3`, `g01-c3r` — các ca che khuất khẩu trang/tay/kính râm/blur); tổng hợp phân tích ca khó, số liệu trước/sau, hạn chế hệ thống và viết `submission/report.md`, `submission/README.md`. |
| **D — Đinh Thành Vinh** | `2A202603044` | `@vdprogramm` | Annotator độc lập · Repo Maintainer · Bonus C | Gán nhãn **độc lập** bản overlap `g01-c1-r2` (video `g01-c1` + 3 ảnh tổng hợp); thiết kế Bonus C (`submission/bonus/eye_signal_checker.py`) đo EAR & PERCLOS proxy; quản lý nhánh và tag `day21-submission`. |

---

## 2. Lệnh chạy lại toàn bộ quy trình (Reproducibility)

Từ thư mục gốc repo (sau khi giải nén `day21-g01-package.zip` vào gốc repo và kích hoạt môi trường Python 3.11):

```bash
# 1. Kiểm tra môi trường & manifest (offline, không cần chạm CVAT server)
python -m dms_lab prepare --manifest data/manifests/clips.csv --out data/prepared --seed 21
python -m dms_lab preflight --config config/lab.yaml --cvat off

# 2. Chuẩn hóa & kiểm tra lượt 1 (before)
python -m dms_lab normalize --input submission/exports/before --out work/before --manifest submission/manifest
python -m dms_lab check --input work/before --out reports/before

# 3. Chuẩn hóa & kiểm tra lượt 2 (after) — khớp hoàn toàn với submission/normalized & submission/qc/after
python -m dms_lab normalize --input submission/exports/after --out work/after --manifest submission/manifest
python -m dms_lab check --input work/after --out reports/after

# 4. Đo đồng thuận độc lập (g01-c1 vs g01-c1-r2)
python -m dms_lab normalize --input submission/exports/overlap --out work/overlap --manifest submission/manifest
python -m dms_lab compare --ref work/after --pred work/overlap --intersect --out qc/agreement.json

# 5. Chạy quyết định QC trước/sau theo từng tầng riêng biệt
python -m dms_lab qc --input qc/qc_input_after.yaml --before qc/qc_input_before.yaml --out qc/qc_summary.json

# 6. Chạy 2 extension Bonus (A: Geometry, C: Eye Signal EAR/PERCLOS) & unit tests
python -m pytest -q
python -m pytest -q submission/bonus/test_bonus.py
python submission/bonus/benchmark.py
PYTHONPATH=submission/bonus python -m dms_lab.student_extensions.run --module geom_checker --input submission/normalized --out submission/bonus/reports/geom
PYTHONPATH=submission/bonus python -m dms_lab.student_extensions.run --module eye_signal_checker --input submission/normalized --out submission/bonus/reports/eye_signal
```

---

## 3. Cấu trúc tệp nộp trong `submission/`

- `manifest/`: `clips.csv`, `frame_map.csv` nguyên bản từ gói `day21-g01`.
- `exports/before/` & `exports/after/`: mỗi thư mục 6 file ZIP annotations-only (3 state + 3 landmark), đã kiểm sạch không chứa ảnh, không chứa email/tên thật trong XML.
- `exports/overlap/`: 2 file ZIP annotations-only bản gán độc lập (`-r2`) của `g01-c1`.
- `normalized/`: toàn bộ đầu ra từ `exports/after/` (`states.csv`, `events.csv`, `unknown.csv`, `landmarks.csv`, `faces.csv`, `normalization_report.json`).
- `qc/before/` & `qc/after/`: `issues.csv`, `summary.json`, `report.html` của 2 lượt.
- `qc/review_log.csv`, `qc/agreement.json`, `qc/qc_form.csv`, `qc/qc_summary.json`.
- `report.md`: báo cáo kỹ thuật ca khó, số liệu trước/sau, phân xử bất đồng và hạn chế.
- `bonus/`: mã nguồn, unit test, benchmark, báo cáo extension cho Bonus A và Bonus C.
