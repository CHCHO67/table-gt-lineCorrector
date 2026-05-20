"""Optional validation metrics for line-correction quality.

These are *not* used to gate correction (the corrector trusts drawn anchors
unconditionally) — they are for downstream evaluation / inspection.

- ``word_straddle_ratio``: fraction of words that a grid line cuts (↓ better).
- ``drawing_align_ratio``: fraction of grid lines backed by a PDF drawn anchor (↑ better).
- ``drawing_coverage_ratio``: fraction of drawn anchors covered by a grid line (↑ better).
- ``cell_containment_ratio``: fraction of cells whose text bbox fits its grid rect (↑ better).
"""
from __future__ import annotations


def word_straddle_ratio(word_bboxes, h_lines, v_lines, tol_px: float = 1.5):
    """Fraction of word bboxes that a grid line cuts through (above tol)."""
    if not word_bboxes:
        return 0.0
    n_cut = 0
    for x0, y0, x1, y1 in word_bboxes:
        cut = False
        for y in h_lines:
            if y0 + tol_px < y < y1 - tol_px:
                cut = True
                break
        if not cut:
            for x in v_lines:
                if x0 + tol_px < x < x1 - tol_px:
                    cut = True
                    break
        if cut:
            n_cut += 1
    return n_cut / len(word_bboxes)


def drawing_align_ratio(h_lines, v_lines, drawn_h, drawn_v, tol_px: float = 3.0):
    """Fraction of grid lines with a drawn anchor within tol_px.

    Returns (ratio, n_aligned, n_total).
    """
    total = len(h_lines) + len(v_lines)
    if total == 0:
        return 1.0, 0, 0
    aligned = 0
    for y in h_lines:
        for dy in drawn_h:
            if abs(y - dy) <= tol_px:
                aligned += 1
                break
    for x in v_lines:
        for dx in drawn_v:
            if abs(x - dx) <= tol_px:
                aligned += 1
                break
    return aligned / total, aligned, total


def drawing_coverage_ratio(h_lines, v_lines, drawn_h, drawn_v, tol_px: float = 3.0):
    """Fraction of drawn anchors covered by a grid line within tol_px.

    Returns (ratio, n_covered, n_total).
    """
    total = len(drawn_h) + len(drawn_v)
    if total == 0:
        return 1.0, 0, 0
    covered = 0
    for dy in drawn_h:
        for y in h_lines:
            if abs(y - dy) <= tol_px:
                covered += 1
                break
    for dx in drawn_v:
        for x in v_lines:
            if abs(x - dx) <= tol_px:
                covered += 1
                break
    return covered / total, covered, total


def cell_containment_ratio(cells, h_lines, v_lines, num_rows, num_cols,
                           table_w: float, table_h: float, tol_px: float = 0.5):
    """Fraction of cells whose text bbox fits in its grid rectangle.

    Returns (ratio, n_pass, n_total_with_bbox).
    """
    n_pass = 0
    n_total = 0
    for c in cells:
        bb = c.get("bbox_px")
        if bb is None:
            continue
        n_total += 1
        bx0, by0, bx1, by1 = (float(v) for v in bb)
        col, end_col = int(c["col"]), int(c["end_col"])
        row, end_row = int(c["row"]), int(c["end_row"])
        gx0 = v_lines[col - 1] if col > 0 else 0.0
        gx1 = v_lines[end_col - 1] if end_col < num_cols else table_w
        gy0 = h_lines[row - 1] if row > 0 else 0.0
        gy1 = h_lines[end_row - 1] if end_row < num_rows else table_h
        if (bx0 >= gx0 - tol_px and by0 >= gy0 - tol_px
                and bx1 <= gx1 + tol_px and by1 <= gy1 + tol_px):
            n_pass += 1
    if n_total == 0:
        return 1.0, 0, 0
    return n_pass / n_total, n_pass, n_total
