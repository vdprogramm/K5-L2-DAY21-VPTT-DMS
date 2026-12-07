"""Benchmark & validation harness for Bonus A (Geometry) and Bonus C (Eye Signal / PERCLOS).

Evaluates:
  1. Core Controlled Suite (valid controls + seeded faults across all X_* rules)
  2. Stress / Borderline Suite (honest quantitative FP/FN boundary characterization)
  3. Cross-dataset runs on submission/normalized, submission/exports/overlap,
     fixtures/public/{clean,corrupt}, and demo/offline/exports/after.
"""
from __future__ import annotations

import csv
import json
import math
import sys
import tempfile
import time
from pathlib import Path

BONUS_DIR = Path(__file__).resolve().parent
REPO_ROOT = BONUS_DIR.parents[1]
if str(BONUS_DIR) not in sys.path:
    sys.path.insert(0, str(BONUS_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dms_lab.config import load_config
from dms_lab.normalize import run_normalize
from dms_lab.student_extensions.protocol import ExtensionContext
from eye_signal_checker import EyeSignalChecker, compute_ear, compute_perclos_proxy
from geom_checker import GeometryChecker
from test_bonus import _make_clean_face


def _read(p: Path) -> list[dict]:
    return list(csv.DictReader(p.open(newline="", encoding="utf-8"))) if p.exists() else []


def _rotate_face(lm: list[dict], fc: list[dict], deg: float, cx: float = 320.0, cy: float = 280.0) -> None:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    for r in lm:
        x, y = float(r["x"]) - cx, float(r["y"]) - cy
        r["x"] = f"{cx + x * c - y * s:.2f}"
        r["y"] = f"{cy + x * s + y * c:.2f}"


def _score_cases(run_fn, cases: list[tuple[str, bool, tuple]]) -> dict:
    tp = fp = tn = fn = 0
    t0 = time.perf_counter()
    details = []
    for tag, want_flag, args in cases:
        got = run_fn(*args)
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
    return {
        "n_cases": len(cases),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "runtime_ms": round(elapsed_ms, 3),
        "cases": details,
    }


def eval_geom(cfg, norm_contexts: dict[str, ExtensionContext]) -> dict:
    chk = GeometryChecker()
    core = []

    # 8 valid controls
    for tag, kw in [
        ("valid_open", {"closed_eye": False, "closed_mouth": False}),
        ("valid_closed_eyes_lips", {"closed_eye": True, "closed_mouth": True}),
        ("valid_scaled_0.35x", {"closed_eye": False, "closed_mouth": True}),
        ("valid_scaled_3.0x", {"closed_eye": False, "closed_mouth": False}),
        ("valid_masked_outside", {"closed_eye": False, "closed_mouth": True}),
        ("valid_hand_occluded_eye", {"closed_eye": False, "closed_mouth": True}),
    ]:
        lm, fc = _make_clean_face(clip_id=tag, **kw)
        if "scaled_" in tag:
            sc = 0.35 if "0.35" in tag else 3.0
            for r in lm:
                r["x"], r["y"] = str(float(r["x"]) * sc), str(float(r["y"]) * sc)
            for f in fc:
                for k in ("x1", "y1", "x2", "y2"):
                    f[k] = str(float(f[k]) * sc)
        if tag == "valid_masked_outside":
            for r in lm:
                if int(r["point_id"]) >= 30:
                    r["visibility"], r["x"], r["y"] = "outside", "", ""
        if tag == "valid_hand_occluded_eye":
            for r in lm:
                if r["skeleton"] == "mattrai":
                    r["visibility"] = "occluded"
        core.append((tag, False, (ExtensionContext(Path("."), cfg, [], lm, fc, []),)))

    core.append(("valid_fixtures_clean", False, (norm_contexts["fixtures_clean"],)))
    core.append(("valid_demo_offline_after", False, (norm_contexts["demo_offline_after"],)))

    # 8 seeded faults
    lm1, fc1 = _make_clean_face(clip_id="bad_eye_swap_16_20")
    r16, r20 = next(r for r in lm1 if r["point_id"] == "16"), next(r for r in lm1 if r["point_id"] == "20")
    r16["y"], r20["y"] = r20["y"], r16["y"]
    core.append(("bad_eye_swap_16_20", True, (ExtensionContext(Path("."), cfg, [], lm1, fc1, []),)))

    lm2, fc2 = _make_clean_face(clip_id="bad_right_eye_swap_23_29")
    r23, r29 = next(r for r in lm2 if r["point_id"] == "23"), next(r for r in lm2 if r["point_id"] == "29")
    r23["y"], r29["y"] = r29["y"], r23["y"]
    core.append(("bad_right_eye_swap_23_29", True, (ExtensionContext(Path("."), cfg, [], lm2, fc2, []),)))

    lm3, fc3 = _make_clean_face(clip_id="bad_inner_lip_above")
    next(r for r in lm3 if r["point_id"] == "44")["y"] = "290"
    core.append(("bad_inner_lip_above", True, (ExtensionContext(Path("."), cfg, [], lm3, fc3, []),)))

    lm4, fc4 = _make_clean_face(clip_id="bad_inner_lip_side")
    next(r for r in lm4 if r["point_id"] == "46")["x"] = "380"
    core.append(("bad_inner_lip_side", True, (ExtensionContext(Path("."), cfg, [], lm4, fc4, []),)))

    lm5, fc5 = _make_clean_face(clip_id="bad_brow_order")
    r0, r4 = next(r for r in lm5 if r["point_id"] == "0"), next(r for r in lm5 if r["point_id"] == "4")
    r0["x"], r4["x"] = r4["x"], r0["x"]
    core.append(("bad_brow_order", True, (ExtensionContext(Path("."), cfg, [], lm5, fc5, []),)))

    lm6, fc6 = _make_clean_face(clip_id="bad_nose_order")
    r10, r13 = next(r for r in lm6 if r["point_id"] == "10"), next(r for r in lm6 if r["point_id"] == "13")
    r10["y"], r13["y"] = r13["y"], r10["y"]
    core.append(("bad_nose_order", True, (ExtensionContext(Path("."), cfg, [], lm6, fc6, []),)))

    lm7, fc7 = _make_clean_face(clip_id="bad_eye_corner_swap")
    r14, r18 = next(r for r in lm7 if r["point_id"] == "14"), next(r for r in lm7 if r["point_id"] == "18")
    r14["x"], r18["x"] = r18["x"], r14["x"]
    core.append(("bad_eye_corner_swap", True, (ExtensionContext(Path("."), cfg, [], lm7, fc7, []),)))

    lm8, fc8 = _make_clean_face(clip_id="bad_mouth_cross_32_40")
    r32, r40 = next(r for r in lm8 if r["point_id"] == "32"), next(r for r in lm8 if r["point_id"] == "40")
    r32["y"], r40["y"] = r40["y"], r32["y"]
    core.append(("bad_mouth_cross_32_40", True, (ExtensionContext(Path("."), cfg, [], lm8, fc8, []),)))

    # 4 Stress / borderline cases (testing honest FP/FN boundaries)
    stress = []
    lm_r25, fc_r25 = _make_clean_face(clip_id="stress_roll_25deg_valid")
    _rotate_face(lm_r25, fc_r25, 25.0)
    stress.append(("stress_roll_25deg_valid", False, (ExtensionContext(Path("."), cfg, [], lm_r25, fc_r25, []),)))

    lm_r60, fc_r60 = _make_clean_face(clip_id="stress_roll_60deg_fp_risk")
    _rotate_face(lm_r60, fc_r60, 60.0)
    stress.append(("stress_roll_60deg_fp_risk", False, (ExtensionContext(Path("."), cfg, [], lm_r60, fc_r60, []),)))

    lm_slide, fc_slide = _make_clean_face(clip_id="stress_adj_slide_fn_risk")
    # Slide p15 close to p16 without crossing edges (FN boundary of pure crossing detection)
    next(r for r in lm_slide if r["point_id"] == "15")["x"] = "277.0"
    stress.append(("stress_adj_slide_fn_risk", True, (ExtensionContext(Path("."), cfg, [], lm_slide, fc_slide, []),)))

    lm_touch, fc_touch = _make_clean_face(clip_id="stress_inner_touch_valid", closed_mouth=True)
    stress.append(("stress_inner_touch_valid", False, (ExtensionContext(Path("."), cfg, [], lm_touch, fc_touch, []),)))

    return {
        "core_suite": _score_cases(chk.run, core),
        "stress_suite": _score_cases(chk.run, stress),
    }


def eval_eye(cfg, norm_contexts: dict[str, ExtensionContext]) -> dict:
    chk = EyeSignalChecker()
    core = []

    # 6 valid controls
    lm_ok, fc_ok = _make_clean_face(clip_id="ok_open", sf=0, closed_eye=False)
    st_ok = [{"clip_id": "ok_open", "source_frame": str(f), "visible_track": "1", "eye_left": "open", "eye_right": "open", "eye": "open"} for f in range(30)]
    core.append(("ok_open", False, (ExtensionContext(Path("."), cfg, st_ok, lm_ok, fc_ok, []),)))

    lm_cl, fc_cl = _make_clean_face(clip_id="ok_closed", sf=0, closed_eye=True)
    st_cl = [{"clip_id": "ok_closed", "source_frame": str(f), "visible_track": "1", "eye_left": "closed", "eye_right": "closed", "eye": "closed"} for f in range(30)]
    core.append(("ok_closed", False, (ExtensionContext(Path("."), cfg, st_cl, lm_cl, fc_cl, []),)))

    lm_occ, fc_occ = _make_clean_face(clip_id="ok_occluded_anchor", sf=0, closed_eye=False)
    for r in lm_occ:
        if r["skeleton"] == "mattrai":
            r["visibility"] = "occluded"
    st_occ = [{"clip_id": "ok_occluded_anchor", "source_frame": str(f), "visible_track": "1", "eye_left": "occluded" if f < 5 else "open", "eye_right": "open", "eye": "occluded" if f < 5 else "open"} for f in range(30)]
    core.append(("ok_occluded_anchor", False, (ExtensionContext(Path("."), cfg, st_occ, lm_occ, fc_occ, []),)))

    # Borderline 80.0% coverage (384/480) -> valid
    st_80 = [{"clip_id": "ok_cov_80pct", "source_frame": str(f), "visible_track": "1", "eye_left": "open" if f < 384 else "unknown", "eye_right": "open" if f < 384 else "unknown", "eye": "open" if f < 384 else "unknown"} for f in range(480)]
    core.append(("ok_cov_80pct", False, (ExtensionContext(Path("."), cfg, st_80, [], [], []),)))

    core.append(("ok_fixtures_clean", False, (norm_contexts["fixtures_clean"],)))
    core.append(("ok_demo_offline_after", False, (norm_contexts["demo_offline_after"],)))

    # 6 seeded faults
    lm_b1, fc_b1 = _make_clean_face(clip_id="bad_left_closed_high_ear", sf=0, closed_eye=False)
    st_b1 = [{"clip_id": "bad_left_closed_high_ear", "source_frame": str(f), "visible_track": "1", "eye_left": "closed", "eye_right": "open", "eye": "unknown"} for f in range(30)]
    core.append(("bad_left_closed_high_ear", True, (ExtensionContext(Path("."), cfg, st_b1, lm_b1, fc_b1, []),)))

    lm_b2, fc_b2 = _make_clean_face(clip_id="bad_right_open_zero_ear", sf=0, closed_eye=True)
    st_b2 = [{"clip_id": "bad_right_open_zero_ear", "source_frame": str(f), "visible_track": "1", "eye_left": "closed", "eye_right": "open", "eye": "unknown"} for f in range(30)]
    core.append(("bad_right_open_zero_ear", True, (ExtensionContext(Path("."), cfg, st_b2, lm_b2, fc_b2, []),)))

    lm_b3, fc_b3 = _make_clean_face(clip_id="bad_zero_denom", sf=0, closed_eye=False)
    for r in lm_b3:
        if r["point_id"] == "18":
            r["x"], r["y"] = "258", "240"
    st_b3 = [{"clip_id": "bad_zero_denom", "source_frame": str(f), "visible_track": "1", "eye_left": "open", "eye_right": "open", "eye": "open"} for f in range(30)]
    core.append(("bad_zero_denom", True, (ExtensionContext(Path("."), cfg, st_b3, lm_b3, fc_b3, []),)))

    st_b4 = [{"clip_id": "bad_0pct_cov", "source_frame": str(f), "visible_track": "1", "eye_left": "unknown", "eye_right": "unknown", "eye": "unknown"} for f in range(30)]
    core.append(("bad_0pct_cov", True, (ExtensionContext(Path("."), cfg, st_b4, [], [], []),)))

    # Borderline 79.8% coverage (383/480) -> insufficient
    st_b5 = [{"clip_id": "bad_79_8pct_cov", "source_frame": str(f), "visible_track": "1", "eye_left": "open" if f < 383 else "unknown", "eye_right": "open" if f < 383 else "unknown", "eye": "open" if f < 383 else "unknown"} for f in range(480)]
    core.append(("bad_79_8pct_cov", True, (ExtensionContext(Path("."), cfg, st_b5, [], [], []),)))

    lm_b6, fc_b6 = _make_clean_face(clip_id="bad_right_closed_high_ear", sf=0, closed_eye=False)
    st_b6 = [{"clip_id": "bad_right_closed_high_ear", "source_frame": str(f), "visible_track": "1", "eye_left": "open", "eye_right": "closed", "eye": "unknown"} for f in range(30)]
    core.append(("bad_right_closed_high_ear", True, (ExtensionContext(Path("."), cfg, st_b6, lm_b6, fc_b6, []),)))

    # 4 Stress / borderline cases
    stress = []
    # Narrow open eye EAR=0.070 (< 0.08 open_ear_min -> documents FP risk on extreme squinting/downcast open eye)
    lm_sq, fc_sq = _make_clean_face(clip_id="stress_squint_open_fp_risk", sf=0, closed_eye=True)
    for pid, dy in [(15, -1.4), (16, -1.4), (17, -1.4), (19, 1.4), (20, 1.4), (21, 1.4),
                    (23, -1.4), (24, -1.4), (25, -1.4), (27, 1.4), (28, 1.4), (29, 1.4)]:
        r = next(x for x in lm_sq if x["point_id"] == str(pid))
        r["y"] = f"{float(r['y']) + dy:.2f}"
    st_sq = [{"clip_id": "stress_squint_open_fp_risk", "source_frame": str(f), "visible_track": "1", "eye_left": "open", "eye_right": "open", "eye": "open"} for f in range(30)]
    stress.append(("stress_squint_open_fp_risk", False, (ExtensionContext(Path("."), cfg, st_sq, lm_sq, fc_sq, []),)))

    # Half eye EAR=0.16 -> valid TN
    lm_hf, fc_hf = _make_clean_face(clip_id="stress_half_eye_valid", sf=0, closed_eye=True)
    for pid, dy in [(15, -3.2), (16, -3.2), (17, -3.2), (19, 3.2), (20, 3.2), (21, 3.2)]:
        r = next(x for x in lm_hf if x["point_id"] == str(pid))
        r["y"] = f"{float(r['y']) + dy:.2f}"
    st_hf = [{"clip_id": "stress_half_eye_valid", "source_frame": str(f), "visible_track": "1", "eye_left": "half", "eye_right": "closed", "eye": "half"} for f in range(30)]
    stress.append(("stress_half_eye_valid", False, (ExtensionContext(Path("."), cfg, st_hf, lm_hf, fc_hf, []),)))

    # Closed eye with loose EAR=0.19 (below 0.20 conservative cutoff -> documents FN boundary)
    lm_ls, fc_ls = _make_clean_face(clip_id="stress_closed_loose_ear_fn_risk", sf=0, closed_eye=True)
    for pid, dy in [(15, -3.8), (16, -3.8), (17, -3.8), (19, 3.8), (20, 3.8), (21, 3.8)]:
        r = next(x for x in lm_ls if x["point_id"] == str(pid))
        r["y"] = f"{float(r['y']) + dy:.2f}"
    st_ls = [{"clip_id": "stress_closed_loose_ear_fn_risk", "source_frame": str(f), "visible_track": "1", "eye_left": "closed", "eye_right": "closed", "eye": "closed"} for f in range(30)]
    stress.append(("stress_closed_loose_ear_fn_risk", True, (ExtensionContext(Path("."), cfg, st_ls, lm_ls, fc_ls, []),)))

    # Outside track gap (20% outside -> 80% valid coverage)
    st_out = [{"clip_id": "stress_outside_gap_80pct", "source_frame": str(f), "visible_track": "1" if f < 384 else "0", "eye_left": "open", "eye_right": "open", "eye": "open"} for f in range(480)]
    stress.append(("stress_outside_gap_80pct", False, (ExtensionContext(Path("."), cfg, st_out, [], [], []),)))

    return {
        "core_suite": _score_cases(chk.run, core),
        "stress_suite": _score_cases(chk.run, stress),
    }


def main() -> None:
    cfg = load_config(REPO_ROOT / "config/lab.yaml")
    cfg_demo = load_config(REPO_ROOT / "demo/config/demo.yaml")

    norm_contexts: dict[str, ExtensionContext] = {}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for key, inp, man, c in [
            ("fixtures_clean", REPO_ROOT / "fixtures/public/clean", REPO_ROOT / "fixtures/public/manifest", cfg),
            ("fixtures_corrupt", REPO_ROOT / "fixtures/public/corrupt", REPO_ROOT / "fixtures/public/manifest", cfg),
            ("demo_offline_after", REPO_ROOT / "demo/offline/exports/after", REPO_ROOT / "demo/manifests", cfg_demo),
            ("submission_overlap", REPO_ROOT / "submission/exports/overlap", REPO_ROOT / "submission/manifest", cfg),
        ]:
            out = t / key
            run_normalize(inp, out, c, manifest_dir=man)
            norm_contexts[key] = ExtensionContext(out, c, _read(out / "states.csv"), _read(out / "landmarks.csv"), _read(out / "faces.csv"), _read(out / "events.csv"))

        norm_dir = REPO_ROOT / "submission/normalized"
        ctx_sub = ExtensionContext(norm_dir, cfg, _read(norm_dir / "states.csv"), _read(norm_dir / "landmarks.csv"), _read(norm_dir / "faces.csv"), _read(norm_dir / "events.csv"))
        norm_contexts["submission_normalized"] = ctx_sub

        geom_res = eval_geom(cfg, norm_contexts)
        eye_res = eval_eye(cfg, norm_contexts)

        cross_dataset = {}
        for k, ctx in norm_contexts.items():
            cross_dataset[k] = {
                "faces": len(ctx.faces),
                "state_frames": len(ctx.states),
                "geometry_flags": len(GeometryChecker().run(ctx)),
                "eye_signal_flags": len(EyeSignalChecker().run(ctx)),
            }

    # Per-clip PERCLOS proxy and per-anchor EAR on submission/normalized
    by_clip: dict[str, list[dict]] = {}
    for r in ctx_sub.states:
        by_clip.setdefault(r["clip_id"], []).append(r)
    perclos = {cid: compute_perclos_proxy(rows) for cid, rows in sorted(by_clip.items())}

    lm_by_img: dict[str, dict[int, dict]] = {}
    for r in ctx_sub.landmarks:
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
        "bonus_a_geometry_benchmark": geom_res,
        "bonus_c_eye_signal_benchmark": eye_res,
        "cross_dataset_verification": cross_dataset,
        "submission_normalized_flags": {
            "geometry_flags": cross_dataset["submission_normalized"]["geometry_flags"],
            "eye_signal_flags": cross_dataset["submission_normalized"]["eye_signal_flags"],
        },
        "submission_perclos_proxy": perclos,
        "submission_anchor_ear": ear_anchors,
    }
    out_p = BONUS_DIR / "results.json"
    out_p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_p}")
    print(json.dumps({
        "geom_core": {k: v for k, v in geom_res["core_suite"].items() if k != "cases"},
        "geom_stress": {k: v for k, v in geom_res["stress_suite"].items() if k != "cases"},
        "eye_core": {k: v for k, v in eye_res["core_suite"].items() if k != "cases"},
        "eye_stress": {k: v for k, v in eye_res["stress_suite"].items() if k != "cases"},
        "cross_dataset": cross_dataset,
    }, indent=2))


if __name__ == "__main__":
    main()
