"""Bonus A: Scale-normalized facial landmark geometry checker (read-only).

Detects:
  - X_GEOM_SELF_INTERSECT: proper intersection of non-adjacent edges inside a closed cluster.
    Touching endpoints and collinear overlaps (e.g. closed eyes/lips) are valid and NOT flagged.
  - X_GEOM_INNER_OUTSIDE_OUTER: non-outside inner lip points lying outside outer lip polygon.
  - X_GEOM_ORDER_SWAP: anatomical left/right or top/bottom ordering violations (e.g. swapped IDs).
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from dms_lab.report import Issue
from dms_lab.student_extensions.protocol import ExtensionContext

CLOSED_CLUSTERS = ("mattrai", "matphai", "moingoai", "moitrong")


def _parse_pt(row: dict) -> tuple[float, float] | None:
    if row.get("visibility") == "outside":
        return None
    try:
        x = float(row["x"])
        y = float(row["y"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    return (x, y)


def _orient(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def proper_intersect(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
    eps: float = 1e-9,
) -> bool:
    """True only if open segments (a, b) and (c, d) cross strictly at an interior point.

    Collinear / overlapping / endpoint-touching segments return False so closed eyelids and
    closed lips remain valid.
    """
    if max(a[0], b[0]) <= min(c[0], d[0]) + eps or max(c[0], d[0]) <= min(a[0], b[0]) + eps:
        return False
    if max(a[1], b[1]) <= min(c[1], d[1]) + eps or max(c[1], d[1]) <= min(a[1], b[1]) + eps:
        return False
    o1 = _orient(a, b, c)
    o2 = _orient(a, b, d)
    o3 = _orient(c, d, a)
    o4 = _orient(c, d, b)
    return (o1 * o2 < -eps) and (o3 * o4 < -eps)


def _point_seg_dist(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    vx, vy = b[0] - a[0], b[1] - a[1]
    wx, wy = p[0] - a[0], p[1] - a[1]
    denom = vx * vx + vy * vy
    if denom <= 1e-12:
        return math.hypot(wx, wy)
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / denom))
    return math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vy))


def point_in_or_near_poly(p: tuple[float, float], poly: list[tuple[float, float]], tol: float) -> bool:
    """True if point p is inside polygon or within normalized distance `tol` of any edge."""
    n = len(poly)
    if n < 3:
        return True
    for i in range(n):
        if _point_seg_dist(p, poly[i], poly[(i + 1) % n]) <= tol:
            return True
    inside = False
    px, py = p
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            x_int = (x2 - x1) * (py - y1) / (y2 - y1) + x1
            if px < x_int:
                inside = not inside
    return inside


def _face_scale(face_rows: list[dict], pts: dict[int, tuple[float, float]]) -> float:
    for f in face_rows:
        try:
            d = math.hypot(float(f["x2"]) - float(f["x1"]), float(f["y2"]) - float(f["y1"]))
            if d > 1e-3:
                return d
        except (KeyError, TypeError, ValueError):
            pass
    if 14 in pts and 26 in pts:
        d = math.hypot(pts[26][0] - pts[14][0], pts[26][1] - pts[14][1])
        if d > 1e-3:
            return d * 2.5
    if len(pts) >= 2:
        xs = [p[0] for p in pts.values()]
        ys = [p[1] for p in pts.values()]
        d = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
        if d > 1e-3:
            return d
    return 200.0


@dataclass
class GeometryChecker:
    name: str = "vptt_geometry_checker"
    rule_ids: tuple[str, ...] = (
        "X_GEOM_SELF_INTERSECT",
        "X_GEOM_INNER_OUTSIDE_OUTER",
        "X_GEOM_ORDER_SWAP",
    )

    def run(self, ctx: ExtensionContext) -> list[Issue]:
        groups: dict[tuple[str, str, str, str], list[dict]] = defaultdict(list)
        for r in ctx.landmarks:
            groups[(r["clip_id"], str(r["source_frame"]), r["image_name"], str(r["group_id"]))].append(r)
        faces_by_key: dict[tuple[str, str, str, str], list[dict]] = defaultdict(list)
        for f in ctx.faces:
            faces_by_key[(f["clip_id"], str(f["source_frame"]), f["image_name"], str(f["group_id"]))].append(f)

        issues: list[Issue] = []
        for key, rows in sorted(groups.items()):
            clip, sf, img, gid = key
            face_uid = rows[0].get("face_uid", "")
            pts: dict[int, tuple[float, float]] = {}
            for r in rows:
                if str(r.get("point_id", "")).isdigit():
                    xy = _parse_pt(r)
                    if xy is not None:
                        pts[int(r["point_id"])] = xy
            scale = _face_scale(faces_by_key.get(key, []), pts)

            def mk_issue(rule: str, field: str, observed: str, expected: str, point_id: str | int = "") -> Issue:
                return Issue(
                    rule,
                    "error",
                    clip_id=clip,
                    source_frame_start=int(sf),
                    source_frame_end=int(sf),
                    face_uid=face_uid,
                    point_id=point_id,
                    field=field,
                    observed=observed,
                    expected=expected,
                    evidence_ref=f"{img} group {gid}",
                )

            # 1. Self-intersection in closed clusters (non-adjacent edges)
            for sk_name in CLOSED_CLUSTERS:
                sk = ctx.cfg.skeletons.get(sk_name)
                if not sk:
                    continue
                ids = sk.ids
                n = len(ids)
                if not all(pid in pts for pid in ids):
                    continue
                edges = [(ids[i], ids[(i + 1) % n]) for i in range(n)]
                crossed = False
                for i in range(n):
                    if crossed:
                        break
                    a_id, b_id = edges[i]
                    for j in range(i + 2, n):
                        if i == 0 and j == n - 1:
                            continue
                        c_id, d_id = edges[j]
                        if proper_intersect(pts[a_id], pts[b_id], pts[c_id], pts[d_id]):
                            issues.append(
                                mk_issue(
                                    "X_GEOM_SELF_INTERSECT",
                                    sk_name,
                                    f"edges p{a_id}-p{b_id} and p{c_id}-p{d_id} cross",
                                    "simple non-self-intersecting contour (touching closed lids/lips allowed)",
                                    point_id=a_id,
                                )
                            )
                            crossed = True
                            break

            # 2. Inner lip outside outer lip
            outer_ids = ctx.cfg.skeletons["moingoai"].ids
            inner_ids = ctx.cfg.skeletons["moitrong"].ids
            if all(pid in pts for pid in outer_ids):
                outer_poly = [pts[pid] for pid in outer_ids]
                tol = 0.02 * scale
                bad_in = [pid for pid in inner_ids if pid in pts and not point_in_or_near_poly(pts[pid], outer_poly, tol)]
                if bad_in:
                    issues.append(
                        mk_issue(
                            "X_GEOM_INNER_OUTSIDE_OUTER",
                            "moitrong",
                            f"inner lip point(s) {bad_in} outside outer lip polygon (tol={tol:.1f}px)",
                            "all inner lip points (42..49) inside or on outer lip (30..41)",
                            point_id=bad_in[0],
                        )
                    )

            # 3. Anatomical ID ordering checks (scale-normalized slack for pose/tilt)
            slack = 0.025 * scale
            for sk_name, pids, axis_idx in (
                ("longmaytrai", [0, 1, 2, 3, 4], 0),
                ("longmayphai", [5, 6, 7, 8, 9], 0),
                ("songmui", [10, 11, 12, 13], 1),
            ):
                present = [pid for pid in pids if pid in pts]
                for a, b in zip(present, present[1:]):
                    if pts[a][axis_idx] > pts[b][axis_idx] + slack:
                        axis_lbl = "x" if axis_idx == 0 else "y"
                        issues.append(
                            mk_issue(
                                "X_GEOM_ORDER_SWAP",
                                sk_name,
                                f"p{a}.{axis_lbl}={pts[a][axis_idx]:.1f} > p{b}.{axis_lbl}={pts[b][axis_idx]:.1f}",
                                f"monotonic {axis_lbl} order along {sk_name}",
                                point_id=a,
                            )
                        )
                        break

            for sk_name, c_left, c_right in (("mattrai", 14, 18), ("matphai", 22, 26)):
                if c_left in pts and c_right in pts and pts[c_left][0] > pts[c_right][0] + slack:
                    issues.append(
                        mk_issue(
                            "X_GEOM_ORDER_SWAP",
                            sk_name,
                            f"p{c_left}.x={pts[c_left][0]:.1f} > p{c_right}.x={pts[c_right][0]:.1f}",
                            f"p{c_left} (image-left corner) must lie left of p{c_right}",
                            point_id=c_left,
                        )
                    )


            for sk_name, up_id, lo_id in (("mattrai", 16, 20), ("matphai", 24, 28)):
                if up_id in pts and lo_id in pts and pts[up_id][1] > pts[lo_id][1] + 0.015 * scale:
                    issues.append(
                        mk_issue(
                            "X_GEOM_ORDER_SWAP",
                            sk_name,
                            f"upper p{up_id}.y={pts[up_id][1]:.1f} below lower p{lo_id}.y={pts[lo_id][1]:.1f}",
                            f"upper lid p{up_id} must not lie below lower lid p{lo_id}",
                            point_id=up_id,
                        )
                    )

        return issues


EXTENSION = GeometryChecker()
