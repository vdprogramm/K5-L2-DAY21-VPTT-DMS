"""Unit tests for Bonus A (GeometryChecker) and Bonus C (EyeSignalChecker).

Covers both valid controls (closed eyes, closed lips, occluded/outside clusters, valid faces,
adequate PERCLOS coverage) and invalid cases (self-intersecting swapped IDs, inner lip outside
outer lip, monotonic order swap, zero-width eye denominator, EAR-state conflict, low coverage).
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

BONUS_DIR = Path(__file__).resolve().parent
REPO_ROOT = BONUS_DIR.parents[1]
if str(BONUS_DIR) not in sys.path:
    sys.path.insert(0, str(BONUS_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dms_lab.config import load_config
from dms_lab.student_extensions.protocol import Extension, ExtensionContext
from eye_signal_checker import EyeSignalChecker, compute_ear, compute_perclos_proxy
from geom_checker import GeometryChecker

CFG = load_config(REPO_ROOT / "config/lab.yaml")


def _make_clean_face(clip_id: str = "c1", sf: int = 0, closed_eye: bool = False, closed_mouth: bool = False) -> tuple[list[dict], list[dict]]:
    # Open eye corners 260..300, y=240; right 340..380, y=240
    pts: dict[int, tuple[float, float]] = {
        # longmaytrai 0..4
        0: (245, 210), 1: (260, 207), 2: (275, 205), 3: (290, 207), 4: (305, 210),
        # longmayphai 5..9
        5: (335, 210), 6: (350, 207), 7: (365, 205), 8: (380, 207), 9: (395, 210),
        # songmui 10..13
        10: (320, 235), 11: (320, 252), 12: (320, 268), 13: (320, 285),
    }
    if closed_eye:
        # Coincident upper/lower lid points (valid closed eye!)
        pts.update({
            14: (258, 240), 15: (268, 240), 16: (278, 240), 17: (288, 240), 18: (298, 240), 19: (288, 240), 20: (278, 240), 21: (268, 240),
            22: (342, 240), 23: (352, 240), 24: (362, 240), 25: (372, 240), 26: (382, 240), 27: (372, 240), 28: (362, 240), 29: (352, 240),
        })
    else:
        pts.update({
            14: (258, 240), 15: (268, 232), 16: (278, 230), 17: (288, 232), 18: (298, 240), 19: (288, 247), 20: (278, 249), 21: (268, 247),
            22: (342, 240), 23: (352, 232), 24: (362, 230), 25: (372, 232), 26: (382, 240), 27: (372, 247), 28: (362, 249), 29: (352, 247),
        })
    # moingoai 30..41
    pts.update({
        30: (285, 325), 31: (297, 318), 32: (309, 316), 33: (320, 315), 34: (331, 316), 35: (343, 318),
        36: (355, 325), 37: (343, 333), 38: (331, 336), 39: (320, 337), 40: (309, 336), 41: (297, 333),
    })
    if closed_mouth:
        pts.update({
            42: (294, 325), 43: (307, 325), 44: (320, 325), 45: (333, 325), 46: (346, 325), 47: (333, 325), 48: (320, 325), 49: (307, 325),
        })
    else:
        pts.update({
            42: (294, 325), 43: (307, 322), 44: (320, 322), 45: (333, 322), 46: (346, 325), 47: (333, 329), 48: (320, 329), 49: (307, 329),
        })
    lm_rows = []
    for pid in range(50):
        x, y = pts[pid]
        lm_rows.append({
            "clip_id": clip_id, "source_frame": str(sf), "face_uid": f"{clip_id}-drv", "role": "driver",
            "group_id": "1", "skeleton": CFG.point_to_skeleton[pid], "point_id": str(pid),
            "x": str(x), "y": str(y), "visibility": "visible", "visibility_reason": "none",
            "image_name": f"{clip_id}_{sf}.png",
        })
    face_rows = [{
        "clip_id": clip_id, "source_frame": str(sf), "image_name": f"{clip_id}_{sf}.png",
        "face_uid": f"{clip_id}-drv", "role": "driver", "group_id": "1",
        "x1": "214", "y1": "180", "x2": "426", "y2": "392",
    }]
    return lm_rows, face_rows


def _ctx(states=None, landmarks=None, faces=None, events=None) -> ExtensionContext:
    return ExtensionContext(Path("."), CFG, states or [], landmarks or [], faces or [], events or [])


def test_extension_protocol():
    assert isinstance(GeometryChecker(), Extension)
    assert isinstance(EyeSignalChecker(), Extension)


def test_geom_valid_closed_eye_and_closed_mouth_zero_fp():
    lm, fc = _make_clean_face(closed_eye=True, closed_mouth=True)
    issues = GeometryChecker().run(_ctx(landmarks=lm, faces=fc))
    assert issues == []


def test_geom_detects_swapped_eye_crossing_and_order_swap():
    lm, fc = _make_clean_face(closed_eye=False)
    # Swap p16 (upper lid) and p20 (lower lid) -> bowtie crossing & order violation
    r16 = next(r for r in lm if r["point_id"] == "16")
    r20 = next(r for r in lm if r["point_id"] == "20")
    r16["y"], r20["y"] = r20["y"], r16["y"]
    issues = GeometryChecker().run(_ctx(landmarks=lm, faces=fc))
    rules = {i.rule_id for i in issues}
    assert "X_GEOM_SELF_INTERSECT" in rules
    assert "X_GEOM_ORDER_SWAP" in rules


def test_geom_detects_inner_lip_outside_outer_lip():
    lm, fc = _make_clean_face()
    r44 = next(r for r in lm if r["point_id"] == "44")
    r44["y"] = "290.0"  # way above upper outer lip (y=315)
    issues = GeometryChecker().run(_ctx(landmarks=lm, faces=fc))
    assert any(i.rule_id == "X_GEOM_INNER_OUTSIDE_OUTER" for i in issues)


def test_geom_scale_invariant_on_small_and_large_faces():
    for scale in (0.35, 3.0):
        lm, fc = _make_clean_face(closed_eye=False)
        for r in lm:
            r["x"] = str(float(r["x"]) * scale)
            r["y"] = str(float(r["y"]) * scale)
        for f in fc:
            for k in ("x1", "y1", "x2", "y2"):
                f[k] = str(float(f[k]) * scale)
        assert GeometryChecker().run(_ctx(landmarks=lm, faces=fc)) == []


def test_ear_math_and_invalid_denom():
    lm, _ = _make_clean_face(closed_eye=False)
    pts = {int(r["point_id"]): r for r in lm}
    ear_l, status = compute_ear(pts, CFG.skeleton_raw["ear"]["left"])
    assert status == "ok" and ear_l is not None and math.isclose(ear_l, 15.0 / 40.0, rel_tol=1e-4)

    # Occluded point -> None, not invalid_denom
    pts[15]["visibility"] = "occluded"
    val_occ, st_occ = compute_ear(pts, CFG.skeleton_raw["ear"]["left"])
    assert val_occ is None and st_occ == "unobservable"

    # Zero-width corners while visible -> invalid_denom
    pts[15]["visibility"] = "visible"
    pts[18]["x"] = pts[14]["x"]
    pts[18]["y"] = pts[14]["y"]
    val_bad, st_bad = compute_ear(pts, CFG.skeleton_raw["ear"]["left"])
    assert val_bad is None and st_bad == "invalid_denom"


def test_eye_signal_conflict_and_perclos_coverage():
    lm, fc = _make_clean_face(clip_id="c1", sf=10, closed_eye=False)
    # State claims eye_left=closed when EAR=0.40 -> conflict
    states = [{"clip_id": "c1", "source_frame": str(f), "visible_track": "1", "eye_left": "closed", "eye_right": "open", "eye": "unknown"} for f in range(30)]
    issues = EyeSignalChecker().run(_ctx(states=states, landmarks=lm, faces=fc))
    rules = {i.rule_id for i in issues}
    assert "X_EAR_STATE_CONFLICT" in rules
    assert "X_PERCLOS_LOW_COVERAGE" in rules  # 0/30 valid eye frames < 80%

    # Valid PERCLOS proxy when >= 80% valid
    ok_states = [{"clip_id": "c1", "source_frame": str(f), "visible_track": "1", "eye": "closed" if f < 10 else "open"} for f in range(50)]
    res = compute_perclos_proxy(ok_states)
    assert res["status"] == "ok" and math.isclose(res["perclos_proxy"], 0.20)


def test_normalized_submission_zero_bonus_errors():
    norm_dir = REPO_ROOT / "submission/normalized"
    if not (norm_dir / "landmarks.csv").exists():
        return
    def rd(name):
        p = norm_dir / name
        return list(csv.DictReader(p.open(newline="", encoding="utf-8"))) if p.exists() else []
    ctx = _ctx(rd("states.csv"), rd("landmarks.csv"), rd("faces.csv"), rd("events.csv"))
    assert GeometryChecker().run(ctx) == []
    assert EyeSignalChecker().run(ctx) == []
