"""Bonus C: Eye Aspect Ratio (EAR) & PERCLOS proxy signal checker (read-only).

References:
  - Soukupova & Cech (2016): Real-Time Eye Blink Detection using Facial Landmarks.
  - PERCLOS review (PMC10108649): short-clip PERCLOS (<60s) is a clip-level proxy, NOT clinical PERCLOS-60s.

Detects:
  - X_EAR_INVALID_DENOM: all 6 EAR points marked visible but horizontal corner distance <= 1e-6.
  - X_EAR_STATE_CONFLICT: visible EAR disagrees with frame-level eye_left/eye_right state on matching frame.
  - X_PERCLOS_LOW_COVERAGE: clip-level valid eye coverage < 80% (status='insufficient').
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from dms_lab.report import Issue
from dms_lab.student_extensions.protocol import ExtensionContext


def compute_ear(pts_by_id: dict[int, dict], ear_spec: dict, *, require_visible: bool = True) -> tuple[float | None, str]:
    """Compute 6-point EAR = (||p_u1-p_l1|| + ||p_u2-p_l2||) / (2 * ||c0-c1||).

    Returns (ear_value | None, reason):
      - ('ok'): finite EAR value
      - ('unobservable'): missing or non-visible point(s) -> returns None
      - ('invalid_denom'): all points visible yet corner distance <= 1e-6 -> returns None
    """
    corners = ear_spec["corners"]
    pairs = ear_spec["pairs"]
    needed = list(corners) + [p for pair in pairs for p in pair]
    coords: dict[int, tuple[float, float]] = {}
    for pid in needed:
        row = pts_by_id.get(pid)
        if row is None:
            return None, "unobservable"
        vis = row.get("visibility", "")
        if vis == "outside" or (require_visible and vis != "visible"):
            return None, "unobservable"
        try:
            x, y = float(row["x"]), float(row["y"])
        except (KeyError, TypeError, ValueError):
            return None, "unobservable"
        if not (math.isfinite(x) and math.isfinite(y)):
            return None, "unobservable"
        coords[pid] = (x, y)

    c0, c1 = coords[corners[0]], coords[corners[1]]
    horiz = math.hypot(c1[0] - c0[0], c1[1] - c0[1])
    if horiz <= 1e-6:
        return None, "invalid_denom"
    vert_sum = sum(math.hypot(coords[a][0] - coords[b][0], coords[a][1] - coords[b][1]) for a, b in pairs)
    return vert_sum / (2.0 * horiz), "ok"


def compute_perclos_proxy(state_rows: list[dict], fps: float = 30.0, min_coverage: float = 0.80) -> dict:
    """Compute clip-level PERCLOS proxy with explicit coverage gate (<80% -> insufficient)."""
    n_total = len(state_rows)
    n_valid = sum(1 for r in state_rows if r.get("visible_track") == "1" and r.get("eye") in ("open", "half", "closed"))
    n_closed = sum(1 for r in state_rows if r.get("visible_track") == "1" and r.get("eye") == "closed")
    coverage = (n_valid / n_total) if n_total else 0.0
    if n_valid == 0 or coverage < min_coverage:
        return {
            "n_total": n_total,
            "n_valid": n_valid,
            "n_closed": n_closed,
            "coverage": coverage,
            "perclos_proxy": None,
            "status": "insufficient",
            "window_s": n_total / fps if fps > 0 else None,
        }
    return {
        "n_total": n_total,
        "n_valid": n_valid,
        "n_closed": n_closed,
        "coverage": coverage,
        "perclos_proxy": n_closed / n_valid,
        "status": "ok",
        "window_s": n_total / fps if fps > 0 else None,
    }


@dataclass
class EyeSignalChecker:
    name: str = "vptt_eye_signal_checker"
    rule_ids: tuple[str, ...] = (
        "X_EAR_STATE_CONFLICT",
        "X_EAR_INVALID_DENOM",
        "X_PERCLOS_LOW_COVERAGE",
    )
    closed_ear_max: float = 0.20
    open_ear_min: float = 0.08
    min_coverage: float = 0.80

    def run(self, ctx: ExtensionContext) -> list[Issue]:
        ear_cfg = ctx.cfg.skeleton_raw.get("ear", {})
        issues: list[Issue] = []

        # Index states by (clip_id, source_frame)
        state_idx: dict[tuple[str, str], dict] = {}
        states_by_clip: dict[str, list[dict]] = defaultdict(list)
        for r in ctx.states:
            state_idx[(r["clip_id"], str(r["source_frame"]))] = r
            states_by_clip[r["clip_id"]].append(r)

        # 1. Per-clip PERCLOS proxy coverage gate
        fps = ctx.cfg.fps_num / max(ctx.cfg.fps_den, 1)
        for clip, rows in sorted(states_by_clip.items()):
            p = compute_perclos_proxy(rows, fps=fps, min_coverage=self.min_coverage)
            if p["status"] == "insufficient":
                issues.append(
                    Issue(
                        "X_PERCLOS_LOW_COVERAGE",
                        "review",
                        clip_id=clip,
                        source_frame_start=0,
                        source_frame_end=max(len(rows) - 1, 0),
                        field="eye",
                        observed=f"coverage={p['coverage']:.1%} ({p['n_valid']}/{p['n_total']}), status=insufficient",
                        expected=f"valid eye coverage >= {self.min_coverage:.0%} to compute clip-level PERCLOS proxy",
                        evidence_ref=f"states.csv {clip}",
                    )
                )

        # 2. EAR vs eye_left / eye_right state consistency on video-linked anchor frames
        lm_groups: dict[tuple[str, str, str, str], dict[int, dict]] = defaultdict(dict)
        for r in ctx.landmarks:
            if str(r.get("point_id", "")).isdigit():
                lm_groups[(r["clip_id"], str(r["source_frame"]), r["image_name"], str(r["group_id"]))][int(r["point_id"])] = r

        for (clip, sf, img, gid), pts_map in sorted(lm_groups.items()):
            face_uid = next(iter(pts_map.values())).get("face_uid", "")
            st = state_idx.get((clip, sf))
            for side, state_field in (("left", "eye_left"), ("right", "eye_right")):
                spec = ear_cfg.get(side)
                if not spec:
                    continue
                ear_val, status = compute_ear(pts_map, spec, require_visible=True)
                if status == "invalid_denom":
                    issues.append(
                        Issue(
                            "X_EAR_INVALID_DENOM",
                            "error",
                            clip_id=clip,
                            source_frame_start=int(sf),
                            source_frame_end=int(sf),
                            face_uid=face_uid,
                            field=state_field,
                            observed=f"EAR({side}) denominator ~ 0 with all 6 points visible",
                            expected="non-zero distance between eye corners (or mark occluded/outside)",
                            evidence_ref=f"{img} group {gid}",
                        )
                    )
                    continue
                if ear_val is None or st is None or st.get("visible_track") != "1":
                    continue
                eye_state = st.get(state_field, "unknown")
                if eye_state == "closed" and ear_val > self.closed_ear_max:
                    issues.append(
                        Issue(
                            "X_EAR_STATE_CONFLICT",
                            "error",
                            clip_id=clip,
                            source_frame_start=int(sf),
                            source_frame_end=int(sf),
                            face_uid=face_uid,
                            field=state_field,
                            observed=f"{state_field}=closed but EAR={ear_val:.3f} (> {self.closed_ear_max:.2f})",
                            expected=f"EAR <= {self.closed_ear_max:.2f} when {state_field}=closed",
                            evidence_ref=f"{img} vs states.csv {clip}@{sf}",
                        )
                    )
                elif eye_state == "open" and ear_val < self.open_ear_min:
                    issues.append(
                        Issue(
                            "X_EAR_STATE_CONFLICT",
                            "error",
                            clip_id=clip,
                            source_frame_start=int(sf),
                            source_frame_end=int(sf),
                            face_uid=face_uid,
                            field=state_field,
                            observed=f"{state_field}=open but EAR={ear_val:.3f} (< {self.open_ear_min:.2f})",
                            expected=f"EAR >= {self.open_ear_min:.2f} when {state_field}=open",
                            evidence_ref=f"{img} vs states.csv {clip}@{sf}",
                        )
                    )

        return issues


EXTENSION = EyeSignalChecker()
