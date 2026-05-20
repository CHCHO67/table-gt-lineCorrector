"""PyMuPDF-based extraction of word bboxes and drawn ruled segments.

All returned coords are in **table-local pixel** space (matching the GT
JSON schema). DocLayNet rasters at GT_SCALE = 1.5 pixel/pt; we convert
PDF points → page px → table-local px using the GT's ``table_bbox_px``.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Sequence

GT_SCALE = 1.5


@lru_cache(maxsize=64)
def _open_doc(pdf_path_str: str):
    import fitz
    return fitz.open(pdf_path_str)


def _page_idx(page_no_1based: int) -> int:
    return int(page_no_1based) - 1


def _pt_to_px(pt: float, scale: float = GT_SCALE) -> float:
    return pt * scale


def extract_word_bboxes_local(gt, pdf_path):
    """PDF word bboxes inside the table region, in table-local px."""
    p = Path(pdf_path)
    if not p.exists():
        return []
    tbox_page = gt.get("table_bbox_px")
    if tbox_page is None or len(tbox_page) != 4:
        return []
    try:
        doc = _open_doc(str(p))
    except Exception:
        return []
    pidx = _page_idx(gt["page_no"])
    if pidx < 0 or pidx >= doc.page_count:
        return []
    page = doc[pidx]
    tx0, ty0, tx1, ty1 = (c / GT_SCALE for c in tbox_page)
    out = []
    for w in page.get_text("words"):
        x0, y0, x1, y1 = w[0], w[1], w[2], w[3]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if not (tx0 <= cx <= tx1 and ty0 <= cy <= ty1):
            continue
        out.append((
            _pt_to_px(x0) - tbox_page[0],
            _pt_to_px(y0) - tbox_page[1],
            _pt_to_px(x1) - tbox_page[0],
            _pt_to_px(y1) - tbox_page[1],
        ))
    return out


def extract_drawn_segments_local(gt, pdf_path):
    """Drawn horizontal / vertical line segments inside the table region."""
    p = Path(pdf_path)
    if not p.exists():
        return [], []
    tbox_page = gt.get("table_bbox_px")
    if tbox_page is None or len(tbox_page) != 4:
        return [], []
    try:
        doc = _open_doc(str(p))
    except Exception:
        return [], []
    pidx = _page_idx(gt["page_no"])
    if pidx < 0 or pidx >= doc.page_count:
        return [], []
    page = doc[pidx]
    tx0, ty0, tx1, ty1 = (c / GT_SCALE for c in tbox_page)

    def _local_y(y_pt):
        return _pt_to_px(y_pt) - tbox_page[1]

    def _local_x(x_pt):
        return _pt_to_px(x_pt) - tbox_page[0]

    h_segs = []
    v_segs = []
    for d in page.get_drawings():
        rect = d.get("rect")
        if rect is None:
            continue
        if (rect.x1 < tx0 - 1 or rect.x0 > tx1 + 1
                or rect.y1 < ty0 - 1 or rect.y0 > ty1 + 1):
            continue
        for item in d.get("items", []):
            kind = item[0]
            if kind == "l":
                p1, p2 = item[1], item[2]
                x1p, y1p, x2p, y2p = p1.x, p1.y, p2.x, p2.y
                if abs(y1p - y2p) < 0.5:
                    if ty0 - 1 < y1p < ty1 + 1:
                        xs = max(min(x1p, x2p), tx0)
                        xe = min(max(x1p, x2p), tx1)
                        if xe > xs:
                            h_segs.append((_local_y(y1p), _local_x(xs), _local_x(xe)))
                elif abs(x1p - x2p) < 0.5:
                    if tx0 - 1 < x1p < tx1 + 1:
                        ys = max(min(y1p, y2p), ty0)
                        ye = min(max(y1p, y2p), ty1)
                        if ye > ys:
                            v_segs.append((_local_x(x1p), _local_y(ys), _local_y(ye)))
            elif kind == "re":
                rec = item[1]
                xs = max(rec.x0, tx0)
                xe = min(rec.x1, tx1)
                ys = max(rec.y0, ty0)
                ye = min(rec.y1, ty1)
                if xe > xs and ye > ys:
                    if ty0 - 1 < rec.y0 < ty1 + 1:
                        h_segs.append((_local_y(rec.y0), _local_x(xs), _local_x(xe)))
                    if ty0 - 1 < rec.y1 < ty1 + 1:
                        h_segs.append((_local_y(rec.y1), _local_x(xs), _local_x(xe)))
                    if tx0 - 1 < rec.x0 < tx1 + 1:
                        v_segs.append((_local_x(rec.x0), _local_y(ys), _local_y(ye)))
                    if tx0 - 1 < rec.x1 < tx1 + 1:
                        v_segs.append((_local_x(rec.x1), _local_y(ys), _local_y(ye)))
    return h_segs, v_segs


def cluster_segments_to_anchors(
    segs,
    *,
    cluster_tol_px: float = 2.0,
    span_min_frac: float = 0.5,
    perp_extent_px = None,
):
    """Cluster segments by axis position; keep clusters spanning >= span_min_frac."""
    if not segs:
        return []
    segs = sorted(segs, key=lambda s: s[0])
    clusters = [[segs[0]]]
    for s in segs[1:]:
        if abs(s[0] - clusters[-1][-1][0]) <= cluster_tol_px:
            clusters[-1].append(s)
        else:
            clusters.append([s])
    out = []
    for cl in clusters:
        avg = sum(s[0] for s in cl) / len(cl)
        sp_min = min(s[1] for s in cl)
        sp_max = max(s[2] for s in cl)
        if perp_extent_px is not None:
            if (sp_max - sp_min) < span_min_frac * perp_extent_px:
                continue
        out.append(avg)
    return out
