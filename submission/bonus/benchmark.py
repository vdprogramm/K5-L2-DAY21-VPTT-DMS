"""Benchmark & validation harness for Bonus A (Geometry) and Bonus C (Eye Signal / PERCLOS).

Evaluates precision, recall, F1, runtime, and false-positive/false-negative behavior across
curated valid + seeded-error test cases, as well as the group g01 submission/normalized dataset.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

BONUS_DIR = Path(__file__).resolve().parent
REPO_ROOT = BONUS_DIR.parents[1]
if str(BONUS_DIR) not in sys.path:
    sys.path.insert(0, str(BONUS_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dms_lab.config import load_config
from dms_lab.student_extensions.protocol import ExtensionContext
from eye_signal_checker import EyeSignalChecker, compute_ear, compute_perclos_proxy
from geom_checker import GeometryChecker
from test_bonus import _make_clean_face


def _read(p: Path) -> list[dict]:
    return list(csv.DictReader(p.open(newline="", encoding="utf-8"))) if p.exists() else []


def eval_geom(cfg) -> dict:
    chk = GeometryChecker()
    cases = []

    # 4 valid controls
    for tag, kw in [
        ("valid_open", {"closed_eye": False, "closed_mouth": False}),
        ("valid_closed_eyes_lips", {"closed_eye": True, "closed_mouth": True}),
        ("valid_scaled_small", {"closed_eye": False, "closed_mouth": True}),
        ("valid_masked_outside", {"closed_eye": False, "closed_mouth": True}),
    ]:
        lm, fc = _make_clean_face(clip_id=tag, **kw)
        if tag == "valid_scaled_small":
            for r in lm:
                r["x"], r["y"] = str(float(r["x"]) * 0.4), str(float(r["y"]) * 0.4)
            for f in fc:
                for k in ("x1", "y1", "x2", "y2"):
                    f[k] = str(float(f[k]) * 0.4)
        if tag == "valid_masked_outside":
            for r in lm:
                if int(r["point_id"]) >= 30:
                    r["visibility"], r["x"], r["y"] = "outside", "", ""
        cases.append((tag, False, lm, fc))

    # 4 invalid cases
    lm1, fc1 = _make_clean_face(clip_id="bad_eye_swap")
    r16 = next(r for r in lm1 if r["point_id"] == "16")
    r20 = next(r for r in lm1 if r["point_id"] == "20")
    r16["y"], r20["y"] = r20["y"], r16["y"]
    cases.append(("bad_eye_swap", True, lm1, fc1))

    lm2, fc2 = _make_clean_face(clip_id="bad_inner_lip")
    next(r for r in lm2 if r["point_id"] == "44")["y"] = "290"
    cases.append(("bad_inner_lip", True, lm2, fc2))

    lm3, fc3 = _make_clean_face(clip_id="bad_brow_order")
    r0 = next(r for r in lm3 if r["point_id"] == "0")
    r4 = next(r for r in lm3 if r["point_id"] == "4")
    r0["x"], r4["x"] = r4["x"], r0["x"]
    cases.append(("bad_brow_order", True, lm3, fc3))

    lm4, fc4 = _make_clean_face(clip_id="bad_mouth_cross")
    r32 = next(r for r in lm4 if r["point_id"] == "32")
    r40 = next(r for r in lm4 if r["point_id"] == "40")
    r32["y"], r40["y"] = r40["y"], r32["y"]
    cases.append(("bad_mouth_cross", True, lm4, fc4))

    tp = fp = tn = fn = 0
    t0 = time.perf_counter()
    details = []
    for tag, want_flag, lm, fc in cases:
        got = chk.run(ExtensionContext(Path("."), cfg, [], lm, fc, []))
        flagged = len(got) > 0
        if want_flag and flagged:
            tp += 1
        elif want_flag and not flagged:
            fn += 1
        elif not want_flag and flagged:
            fp += 1
        else:
            tn += 1
        details.append({"case": tag, "expected_flag": want_flag, "flags": [i.rule_id for i in got]})
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": prec, "recall": rec, "f1": f1, "runtime_ms": round(elapsed_ms, 3), "cases": details}


def eval_eye(cfg) -> dict:
    chk = EyeSignalChecker()
    cases = []

    # 3 valid controls
    lm_ok, fc_ok = _make_clean_face(clip_id="ok_open", sf=0, closed_eye=False)
    st_ok = [{"clip_id": "ok_open", "source_frame": str(f), "visible_track": "1", "eye_left": "open", "eye_right": "open", "eye": "open"} for f in range(30)]
    cases.append(("ok_open", False, st_ok, lm_ok, fc_ok))

    lm_cl, fc_cl = _make_clean_face(clip_id="ok_closed", sf=0, closed_eye=True)
    st_cl = [{"clip_id": "ok_closed", "source_frame": str(f), "visible_track": "1", "eye_left": "closed", "eye_right": "closed", "eye": "closed"} for f in range(30)]
    cases.append(("ok_closed", False, st_cl, lm_cl, fc_cl))

    lm_occ, fc_occ = _make_clean_face(clip_id="ok_occluded", sf=0, closed_eye=False)
    for r in lm_occ:
        if r["skeleton"] == "mattrai":
            r["visibility"] = "occluded"
    st_occ = [{"clip_id": "ok_occluded", "source_frame": str(f), "visible_track": "1", "eye_left": "occluded", "eye_right": "open", "eye": "occluded"} for f in range(30)]
    # Coverage = 0/30 -> triggers X_PERCLOS_LOW_COVERAGE if full clip is occluded; keep 25/30 open for valid coverage control
    for f in range(5, 30):
        st_occ[f] = {"clip_id": "ok_occluded", "source_frame": str(f), "visible_track": "1", "eye_left": "open", "eye_right": "open", "eye": "open"}
    cases.append(("ok_occluded_anchor", False, st_occ, lm_occ, fc_occ))

    # 3 invalid cases
    lm_b1, fc_b1 = _make_clean_face(clip_id="bad_conflict_closed", sf=0, closed_eye=False)
    st_b1 = [{"clip_id": "bad_conflict_closed", "source_frame": str(f), "visible_track": "1", "eye_left": "closed", "eye_right": "open", "eye": "open"} for f in range(30)]
    cases.append(("bad_conflict_closed", True, st_b1, lm_b1, fc_b1))

    lm_b2, fc_b2 = _make_clean_face(clip_id="bad_zero_denom", sf=0, closed_eye=False)
    for r in lm_b2:
        if r["point_id"] == "18":
            r["x"], r["y"] = "258", "240"
    st_b2 = [{"clip_id": "bad_zero_denom", "source_frame": str(f), "visible_track": "1", "eye_left": "open", "eye_right": "open", "eye": "open"} for f in range(30)]
    cases.append(("bad_zero_denom", True, st_b2, lm_b2, fc_b2))

    st_b3 = [{"clip_id": "bad_low_cov", "source_frame": str(f), "visible_track": "1", "eye_left": "unknown", "eye_right": "unknown", "eye": "unknown"} for f in range(30)]
    cases.append(("bad_low_cov", True, st_b3, [], []))

    tp = fp = tn = fn = 0
    t0 = time.perf_counter()
    details = []
    for tag, want_flag, st, lm, fc in cases:
        got = chk.run(ExtensionContext(Path("."), cfg, st, lm, fc, []))
        flagged = len(got) > 0
        if want_flag and flagged:
            tp += 1
        elif want_flag and not flagged:
            fn += 1
        elif not want_flag and flagged:
            fp += 1
        else:
            tn += 1
        details.append({"case": tag, "expected_flag": want_flag, "flags": [i.rule_id for i in got]})
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": prec, "recall": rec, "f1": f1, "runtime_ms": round(elapsed_ms, 3), "cases": details}


def main() -> None:
    cfg = load_config(REPO_ROOT / "config/lab.yaml")
    norm_dir = REPO_ROOT / "submission/normalized"
    states = _read(norm_dir / "states.csv")
    landmarks = _read(norm_dir / "landmarks.csv")
    faces = _read(norm_dir / "faces.csv")
    events = _read(norm_dir / "events.csv")
    ctx = ExtensionContext(norm_dir, cfg, states, landmarks, faces, events)

    g_issues = GeometryChecker().run(ctx)
    e_issues = EyeSignalChecker().run(ctx)

    # Compute per-clip PERCLOS proxy and per-anchor EAR on submission/normalized
    by_clip: dict[str, list[dict]] = {}
    for r in states:
        by_clip.setdefault(r["clip_id"], []).append(r)
    perclos = {cid: compute_perclos_proxy(rows) for cid, rows in sorted(by_clip.items())}

    lm_by_img: dict[str, dict[int, dict]] = {}
    for r in landmarks:
        if str(r.get("point_id", "")).isdigit():
            lm_by_img.setdefault(r["image_name"], {})[int(r["point_id"])] = r
    ear_anchors = {}
    for img, pmap in sorted(lm_by_img.items()):
        el, sl = compute_ear(pmap, cfg.skeleton_raw["ear"]["left"])
        er, sr = compute_ear(pmap, cfg.skeleton_raw["ear"]["right"])
        ear_anchors[img] = {
            "ear_left": round(el, 4) if el is not None else None, "status_left": sl,
            "ear_right": round(er, 4) if er is not None else None, "status_right": sr,
        }

    out = {
        "bonus_a_geometry_benchmark": eval_geom(cfg),
        "bonus_c_eye_signal_benchmark": eval_eye(cfg),
        "submission_normalized_flags": {
            "geometry_flags": len(g_issues),
            "eye_signal_flags": len(e_issues),
        },
        "submission_perclos_proxy": perclos,
        "submission_anchor_ear": ear_anchors,
    }
    out_p = BONUS_DIR / "results.json"
    out_p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_p}")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
