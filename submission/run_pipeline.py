#!/usr/bin/env python3
"""One-command end-to-end verification and reproducibility runner for Day 21 DMS (group g01).

Usage (from repository root):
    python submission/run_pipeline.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SUB = Path(__file__).resolve().parent
REPO = SUB.parent


def _run(cmd: list[str], *, env: dict[str, str] | None = None, allow_codes: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    proc = subprocess.run(cmd, cwd=REPO, env=merged_env, capture_output=True, text=True)
    if proc.returncode not in allow_codes:
        print(f"[FAIL] {' '.join(cmd)} (exit={proc.returncode})", file=sys.stderr)
        if proc.stdout:
            print(proc.stdout, file=sys.stderr)
        if proc.stderr:
            print(proc.stderr, file=sys.stderr)
        raise SystemExit(proc.returncode or 1)
    return proc


def audit_zips() -> int:
    zips = sorted((SUB / "exports").rglob("*.zip"))
    assert len(zips) == 14, f"Expected 14 ZIPs under submission/exports/, found {len(zips)}"
    for zp in zips:
        with zipfile.ZipFile(zp) as zf:
            names = zf.namelist()
            assert names == ["annotations.xml"], f"Unexpected ZIP members in {zp}: {names}"
            xml = zf.read("annotations.xml").decode("utf-8")
            assert "<synthetic_fixture>" not in xml, f"<synthetic_fixture> found in {zp}"
            assert "<owner>" not in xml and "<assignee>" not in xml, f"PII tag found in {zp}"
            assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", xml), f"Email found in {zp}"
    return len(zips)


def main() -> int:
    py = sys.executable
    results: list[tuple[str, str]] = []

    # 1. Audit all 14 annotations-only ZIPs
    n_zips = audit_zips()
    results.append(("ZIP audit (annotations-only, no PII)", f"PASS ({n_zips}/14 clean)"))

    with tempfile.TemporaryDirectory(prefix="day21_repro_") as tmp:
        tmp_dir = Path(tmp)

        # 2. Before pass -> temp work + submission/qc/before
        _run([py, "-m", "dms_lab", "normalize", "--input", "submission/exports/before", "--out", str(tmp_dir / "work_before"), "--manifest", "submission/manifest"])
        _run([py, "-m", "dms_lab", "check", "--input", str(tmp_dir / "work_before"), "--out", "submission/qc/before"], allow_codes=(0, 2))
        s_bef = json.loads((SUB / "qc/before/summary.json").read_text(encoding="utf-8"))
        results.append(("Check before", f"PASS (flags={s_bef['flags_total']}, error={s_bef['by_severity']['error']}, blocker={s_bef['by_severity']['blocker']})"))

        # 3. After pass -> submission/normalized + submission/qc/after
        _run([py, "-m", "dms_lab", "normalize", "--config", "config/lab.yaml", "--input", "submission/exports/after", "--out", "submission/normalized", "--manifest", "submission/manifest"])
        _run([py, "-m", "dms_lab", "check", "--config", "config/lab.yaml", "--input", "submission/normalized", "--out", "submission/qc/after"])
        norm_rep = json.loads((SUB / "normalized/normalization_report.json").read_text(encoding="utf-8"))
        assert norm_rep["not_exported"] == {"clips": [], "images": []}, f"Incomplete coverage: {norm_rep['not_exported']}"
        s_aft = json.loads((SUB / "qc/after/summary.json").read_text(encoding="utf-8"))
        assert s_aft["by_severity"]["blocker"] == 0 and s_aft["by_severity"]["error"] == 0, f"Unexpected errors in after: {s_aft['by_severity']}"
        results.append(("Normalize + check after", f"PASS (states={norm_rep['counts']['states']}, landmarks={norm_rep['counts']['landmarks']}, blocker=0, error=0)"))

        # 4. Overlap compare -> submission/qc/agreement.json
        _run([py, "-m", "dms_lab", "normalize", "--config", "config/lab.yaml", "--input", "submission/exports/overlap", "--out", str(tmp_dir / "work_overlap"), "--manifest", "submission/manifest"])
        _run([py, "-m", "dms_lab", "compare", "--ref", "submission/normalized", "--pred", str(tmp_dir / "work_overlap"), "--intersect", "--out", "submission/qc/agreement.json"])
        agr = json.loads((SUB / "qc/agreement.json").read_text(encoding="utf-8"))
        results.append(("Overlap compare", f"PASS (event F1={agr['events']['f1']:.2f}, lm NME={agr['landmarks']['nme']:.5f}, frame_err={agr['states']['frame_error_rate']:.2%})"))

        # 5. Bonus A & C extensions on both after & overlap + benchmark
        bonus_env = {"PYTHONPATH": f"{SUB / 'bonus'}{os.pathsep}{REPO}"}
        _run([py, "-m", "dms_lab.student_extensions.run", "--module", "geom_checker", "--input", "submission/normalized", "--out", "submission/bonus/reports/geom"], env=bonus_env)
        _run([py, "-m", "dms_lab.student_extensions.run", "--module", "eye_signal_checker", "--input", "submission/normalized", "--out", "submission/bonus/reports/eye_signal"], env=bonus_env)
        _run([py, "-m", "dms_lab.student_extensions.run", "--module", "geom_checker", "--input", str(tmp_dir / "work_overlap"), "--out", str(tmp_dir / "ov_geom")], env=bonus_env)
        _run([py, "-m", "dms_lab.student_extensions.run", "--module", "eye_signal_checker", "--input", str(tmp_dir / "work_overlap"), "--out", str(tmp_dir / "ov_eye")], env=bonus_env)
        _run([py, "submission/bonus/benchmark.py"])
        bres = json.loads((SUB / "bonus/results.json").read_text(encoding="utf-8"))
        assert bres["submission_normalized_flags"] == {"geometry_flags": 0, "eye_signal_flags": 0}
        assert bres["cross_dataset_verification"]["submission_overlap"]["geometry_flags"] == 0
        assert bres["cross_dataset_verification"]["submission_overlap"]["eye_signal_flags"] == 0
        results.append(("Bonus A & C (after + overlap)", f"PASS (geom F1={bres['bonus_a_geometry_benchmark']['core_suite']['f1']:.2f}, eye F1={bres['bonus_c_eye_signal_benchmark']['core_suite']['f1']:.2f}, flags=0)"))

    # 6. QC summary decision
    _run([py, "-m", "dms_lab", "qc", "--input", "submission/qc/qc_input_after.yaml", "--before", "submission/qc/qc_input_before.yaml", "--out", "submission/qc/qc_summary.json"])
    qc_sum = json.loads((SUB / "qc/qc_summary.json").read_text(encoding="utf-8"))
    assert qc_sum["before"]["decision"] == "Rework (batch)" and qc_sum["after"]["decision"] == "Release"
    results.append(("QC decision", f"PASS (before={qc_sum['before']['decision']} -> after={qc_sum['after']['decision']})"))

    # 7. Test suites (+ preflight if local media package is unpacked)
    _run([py, "-m", "pytest", "-q"])
    _run([py, "-m", "pytest", "-q", "submission/bonus/test_bonus.py"])
    results.append(("Pytest suites", "PASS (repo + bonus)"))

    if (REPO / "data/manifests/clips.csv").exists():
        _run([py, "-m", "dms_lab", "preflight", "--config", "config/lab.yaml", "--cvat", "off"])
        results.append(("Preflight (--cvat off)", "PASS"))
    else:
        results.append(("Preflight (--cvat off)", "SKIPPED (data/ package stays local)"))

    print("\n=== Day 21 DMS Automation Summary ===")
    for name, status in results:
        print(f"  - {name:38s}: {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
