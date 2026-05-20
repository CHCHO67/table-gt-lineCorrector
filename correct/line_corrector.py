"""Drawing-priority line corrector — main entry point.

correct_lines(gt, pdf_path=...) → CorrectResult

Accepts a docling-format GT dict (see docs/INPUT_SCHEMA.md), produces a
new dict with h_lines/v_lines replaced by the drawing-priority result.
PDF is optional: without it, only ``cells_only`` (cell-bbox midpoints)
is applied.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import numpy as np


# ---------------------------------------------------------------------------
# Cells-only base (text-aware midpoints)
# ---------------------------------------------------------------------------

def _collect_bounds_from_cells(cells, num_rows, num_cols):
    """For each internal h/v line, gather (lower, upper) bound from text bboxes."""
    n_h = max(num_rows - 1, 0)
    n_v = max(num_cols - 1, 0)
    h_lower = np.full(n_h, -np.inf)
    h_upper = np.full(n_h, +np.inf)
    v_lower = np.full(n_v, -np.inf)
    v_upper = np.full(n_v, +np.inf)

    for c in cells:
        bb = c.get("bbox_px")
        if bb is None or len(bb) != 4:
            continue
        bx0, by0, bx1, by1 = (float(v) for v in bb)
        row, end_row = int(c["row"]), int(c["end_row"])
        col, end_col = int(c["col"]), int(c["end_col"])
        if end_row < num_rows:
            idx = end_row - 1
            h_lower[idx] = max(h_lower[idx], by1)
        if row > 0:
            idx = row - 1
            h_upper[idx] = min(h_upper[idx], by0)
        if end_col < num_cols:
            idx = end_col - 1
            v_lower[idx] = max(v_lower[idx], bx1)
        if col > 0:
            idx = col - 1
            v_upper[idx] = min(v_upper[idx], bx0)

    return (
        list(zip(h_lower.tolist(), h_upper.tolist())),
        list(zip(v_lower.tolist(), v_upper.tolist())),
    )


def _interpolate_unbounded(vals, axis_max):
    """Fill NaN positions by linear interpolation between finite neighbors."""
    n = len(vals)
    out = list(vals)
    i = 0
    while i < n:
        if np.isfinite(out[i]):
            i += 1
            continue
        j = i + 1
        while j < n and not np.isfinite(out[j]):
            j += 1
        v_left = out[i - 1] if i - 1 >= 0 and np.isfinite(out[i - 1]) else 0.0
        v_right = out[j] if j < n and np.isfinite(out[j]) else axis_max
        seg = j - i + 1
        for k in range(j - i):
            out[i + k] = v_left + (v_right - v_left) * (k + 1) / seg
        i = j
    return out


def _midpoint_or_interpolate(bounds, axis_max):
    """Convert (lower, upper) bounds to line positions."""
    raw = []
    for lo, hi in bounds:
        lo_fin, hi_fin = np.isfinite(lo), np.isfinite(hi)
        if lo_fin and hi_fin:
            raw.append((lo + hi) / 2.0 if lo <= hi else lo)
        elif lo_fin:
            raw.append(lo)
        elif hi_fin:
            raw.append(hi)
        else:
            raw.append(float("nan"))
    return _interpolate_unbounded(raw, axis_max)


def _monotone(xs, eps=0.1):
    """Force strictly increasing by clamping."""
    out = list(xs)
    for i in range(1, len(out)):
        if out[i] <= out[i - 1]:
            out[i] = out[i - 1] + eps
    return out


def _cells_only(cells, num_rows, num_cols, table_w, table_h):
    h_bounds, v_bounds = _collect_bounds_from_cells(cells, num_rows, num_cols)
    new_h = _midpoint_or_interpolate(h_bounds, table_h)
    new_v = _midpoint_or_interpolate(v_bounds, table_w)
    return _monotone(new_h), _monotone(new_v)


# ---------------------------------------------------------------------------
# Greedy snap to drawn anchors
# ---------------------------------------------------------------------------

def _greedy_snap(positions, anchors, tol):
    """1-to-1 greedy snap: each position to nearest unused anchor within tol."""
    if not anchors:
        return list(positions), 0
    out = list(positions)
    used = set()
    snapped = 0
    sorted_anchors = sorted(anchors)
    for i, p in enumerate(out):
        best = None
        best_d = float("inf")
        for j, a in enumerate(sorted_anchors):
            if j in used:
                continue
            d = abs(a - p)
            if d < best_d and d <= tol:
                best_d = d
                best = j
        if best is not None:
            out[i] = float(sorted_anchors[best])
            used.add(best)
            snapped += 1
    return out, snapped


# ---------------------------------------------------------------------------
# Cell containment check (audit metric)
# ---------------------------------------------------------------------------

def _cell_containment_pass(cells, h_lines, v_lines, table_w, table_h,
                           num_rows, num_cols, tol=0.5):
    """Count cells whose text bbox fits inside their grid rectangle."""
    n_pass = 0
    for c in cells:
        bb = c.get("bbox_px")
        if bb is None:
            continue
        bx0, by0, bx1, by1 = (float(v) for v in bb)
        col, end_col = int(c["col"]), int(c["end_col"])
        row, end_row = int(c["row"]), int(c["end_row"])
        gx0 = v_lines[col - 1] if col > 0 else 0.0
        gx1 = v_lines[end_col - 1] if end_col < num_cols else table_w
        gy0 = h_lines[row - 1] if row > 0 else 0.0
        gy1 = h_lines[end_row - 1] if end_row < num_rows else table_h
        if (bx0 >= gx0 - tol and by0 >= gy0 - tol
                and bx1 <= gx1 + tol and by1 <= gy1 + tol):
            n_pass += 1
    return n_pass


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

@dataclass
class CorrectResult:
    """Outcome of correct_lines()."""
    gt: dict
    audit: dict


def correct_lines(
    gt: dict,
    pdf_path: str | Path | None = None,
    *,
    snap_tol_px: float = 10.0,
    span_min_frac: float = 0.5,
    cluster_tol_px: float = 2.0,
) -> CorrectResult:
    """Correct ``h_lines`` / ``v_lines`` in a docling-format GT dict.

    Parameters
    ----------
    gt
        docling-format dict. Required keys: ``num_rows``, ``num_cols``,
        ``image_size`` (W, H), ``cells`` (with ``bbox_px``). For drawing
        snap also: ``table_bbox_px``, ``source_pdf``, ``page_no``.
    pdf_path
        Path to the source PDF. If ``None`` or file missing, no drawing
        snap is applied — result is pure ``cells_only`` (cell-midpoint).
    snap_tol_px
        Maximum table-local pixel distance for a cell midpoint to snap to
        a drawn anchor.
    span_min_frac
        Drawn line must span at least this fraction of the perpendicular
        table extent to count as an anchor.
    cluster_tol_px
        Drawn segments within this distance are clustered into one anchor.

    Returns
    -------
    CorrectResult
        ``result.gt`` is a deep-copied dict with corrected lines and an
        ``_corrector`` audit field. ``result.audit`` mirrors that field.
    """
    out = copy.deepcopy(gt)

    num_rows = int(gt.get("num_rows", 0))
    num_cols = int(gt.get("num_cols", 0))
    cells = list(gt.get("cells", []))
    img_w, img_h = gt.get("image_size", [0, 0])
    table_w = float(img_w)
    table_h = float(img_h)

    new_h, new_v = _cells_only(cells, num_rows, num_cols, table_w, table_h)

    orig_h = sorted(float(v) for v in (gt.get("h_lines") or {}).values())
    orig_v = sorted(float(v) for v in (gt.get("v_lines") or {}).values())
    if len(orig_h) == max(num_rows - 1, 0) and len(orig_v) == max(num_cols - 1, 0):
        n_pass_before = _cell_containment_pass(
            cells, orig_h, orig_v, table_w, table_h, num_rows, num_cols
        )
    else:
        n_pass_before = -1

    drawn_h = []
    drawn_v = []
    has_pdf = False
    if pdf_path is not None:
        from .pdf_signals import (
            cluster_segments_to_anchors,
            extract_drawn_segments_local,
        )
        p = Path(pdf_path)
        if p.exists():
            has_pdf = True
            try:
                h_segs, v_segs = extract_drawn_segments_local(gt, p)
                drawn_h = [a for a in cluster_segments_to_anchors(
                    h_segs, perp_extent_px=table_w,
                    span_min_frac=span_min_frac,
                    cluster_tol_px=cluster_tol_px,
                ) if -2 < a < table_h + 2]
                drawn_v = [a for a in cluster_segments_to_anchors(
                    v_segs, perp_extent_px=table_h,
                    span_min_frac=span_min_frac,
                    cluster_tol_px=cluster_tol_px,
                ) if -2 < a < table_w + 2]
            except Exception:
                drawn_h, drawn_v = [], []

    new_h, sh = _greedy_snap(new_h, drawn_h, snap_tol_px)
    new_v, sv = _greedy_snap(new_v, drawn_v, snap_tol_px)
    new_h = _monotone(new_h)
    new_v = _monotone(new_v)

    n_pass_after = _cell_containment_pass(
        cells, new_h, new_v, table_w, table_h, num_rows, num_cols
    )
    n_cells_with_bbox = sum(1 for c in cells if c.get("bbox_px") is not None)

    out["h_lines"] = {str(i): float(v) for i, v in enumerate(new_h)}
    out["v_lines"] = {str(i): float(v) for i, v in enumerate(new_v)}

    audit: dict[str, Any] = {
        "name": "drawing_priority",
        "snap_tol_px": snap_tol_px,
        "span_min_frac": span_min_frac,
        "cluster_tol_px": cluster_tol_px,
        "has_pdf": has_pdf,
        "n_drawn_h": len(drawn_h),
        "n_drawn_v": len(drawn_v),
        "n_snapped_h": sh,
        "n_snapped_v": sv,
        "n_cells": len(cells),
        "n_cells_with_bbox": n_cells_with_bbox,
        "n_pass_before": n_pass_before,
        "n_pass_after": n_pass_after,
    }
    out["_corrector"] = audit

    return CorrectResult(gt=out, audit=audit)
