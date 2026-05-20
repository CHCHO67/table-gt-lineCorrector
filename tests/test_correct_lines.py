"""Basic sanity tests for correct_lines()."""
from __future__ import annotations

from table_gt_line_corrector import correct_lines


def _minimal_gt():
    """2x2 table, simple cells, no PDF available."""
    return {
        "num_rows": 2,
        "num_cols": 2,
        "image_size": [100, 60],
        "cells": [
            {"row": 0, "col": 0, "end_row": 1, "end_col": 1,
             "bbox_px": [5.0, 5.0, 45.0, 25.0]},
            {"row": 0, "col": 1, "end_row": 1, "end_col": 2,
             "bbox_px": [55.0, 5.0, 95.0, 25.0]},
            {"row": 1, "col": 0, "end_row": 2, "end_col": 1,
             "bbox_px": [5.0, 35.0, 45.0, 55.0]},
            {"row": 1, "col": 1, "end_row": 2, "end_col": 2,
             "bbox_px": [55.0, 35.0, 95.0, 55.0]},
        ],
        "h_lines": {"0": 30.0},
        "v_lines": {"0": 50.0},
    }


def test_no_pdf_returns_cells_only():
    gt = _minimal_gt()
    res = correct_lines(gt, pdf_path=None)
    # h_line[0] = midpoint of (max bottom of row 0, min top of row 1) = (25 + 35)/2 = 30
    assert abs(res.gt["h_lines"]["0"] - 30.0) < 1e-6
    # v_line[0] = midpoint of (max right of col 0, min left of col 1) = (45 + 55)/2 = 50
    assert abs(res.gt["v_lines"]["0"] - 50.0) < 1e-6
    assert res.audit["has_pdf"] is False
    assert res.audit["n_drawn_h"] == 0
    assert res.audit["n_pass_after"] == 4


def test_input_dict_not_mutated():
    gt = _minimal_gt()
    snapshot = dict(gt)
    snapshot_cells = [dict(c) for c in gt["cells"]]
    correct_lines(gt, pdf_path=None)
    assert gt["h_lines"] == snapshot["h_lines"]
    assert gt["v_lines"] == snapshot["v_lines"]
    assert gt["cells"] == snapshot_cells


def test_pdf_missing_path_falls_back_to_cells_only():
    gt = _minimal_gt()
    res = correct_lines(gt, pdf_path="/no/such/path.pdf")
    assert res.audit["has_pdf"] is False
    assert abs(res.gt["h_lines"]["0"] - 30.0) < 1e-6


def test_audit_fields_present():
    gt = _minimal_gt()
    res = correct_lines(gt, pdf_path=None)
    audit = res.audit
    for k in ("name", "snap_tol_px", "has_pdf", "n_drawn_h", "n_drawn_v",
              "n_snapped_h", "n_snapped_v", "n_cells", "n_pass_before", "n_pass_after"):
        assert k in audit, "missing audit key: " + k
    assert audit["name"] == "drawing_priority"


def test_cells_with_none_bbox_skipped():
    gt = _minimal_gt()
    gt["cells"][0]["bbox_px"] = None
    res = correct_lines(gt, pdf_path=None)
    assert "0" in res.gt["h_lines"]
    assert "0" in res.gt["v_lines"]
