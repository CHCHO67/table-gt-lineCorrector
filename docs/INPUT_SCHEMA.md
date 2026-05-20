# Input schema — docling-format GT dict

`correct_lines()` accepts a Python dict with the following keys. Output
is a deep-copied dict with the same schema, only ``h_lines``/``v_lines``
replaced and ``_corrector`` added.

## Required keys

| Key | Type | Description |
|---|---|---|
| `num_rows` | int | Number of logical rows. |
| `num_cols` | int | Number of logical columns. |
| `image_size` | [W, H] | Cropped table image size in pixels. |
| `cells` | list[dict] | One entry per logical cell (see below). |

### `cells[i]` required fields

| Key | Type | Description |
|---|---|---|
| `row` | int | 0-based row anchor (inclusive). |
| `col` | int | 0-based column anchor (inclusive). |
| `end_row` | int | Row exclusive end (`row + row_span`). |
| `end_col` | int | Column exclusive end (`col + col_span`). |
| `bbox_px` | [x0, y0, x1, y1] | Text tight box in table-local pixel coords. May be `None` for empty cells. |

`text` and span flags (`is_column_header`, etc.) are preserved
through the pipeline but not used by the corrector.

## Optional keys (enable drawing snap)

| Key | Type | Description |
|---|---|---|
| `table_bbox_px` | [x0, y0, x1, y1] | Table region in **page-pixel** coords. Needed to map PDF points into table-local px. |
| `source_pdf` | str | PDF filename (used by callers; the corrector itself takes `pdf_path` as an arg). |
| `page_no` | int | 1-based page number inside the PDF. |

If you call ``correct_lines(gt, pdf_path=None)``, drawing snap is
skipped and the result is pure ``cells_only``.

## Output additions

```jsonc
{
  // ... all input keys preserved ...
  "h_lines": { "0": 22.19, "1": 43.58, ... },   // replaced
  "v_lines": { "0": 571.27, ... },              // replaced
  "_corrector": {
    "name": "drawing_priority",
    "snap_tol_px": 10.0,
    "span_min_frac": 0.5,
    "cluster_tol_px": 2.0,
    "has_pdf": true,
    "n_drawn_h": 22,
    "n_drawn_v": 3,
    "n_snapped_h": 17,
    "n_snapped_v": 2,
    "n_cells": 77,
    "n_cells_with_bbox": 77,
    "n_pass_before": 73,
    "n_pass_after": 75
  }
}
```

## Coordinate conventions

- `cells[*].bbox_px`, `h_lines[*]`, `v_lines[*]`: **table-local** pixel
  coords (origin = top-left of the cropped table image).
- `table_bbox_px`: **page-pixel** coords. Used only to map PDF points
  (PyMuPDF output) into table-local px. DocLayNet rasterizes pages at
  `GT_SCALE = 1.5` pixel/PDF-point — this constant is hard-coded.
- `h_lines[k]`: y-coordinate of the boundary between row `k` and `k+1`.
  Sorted ascending. Length = `num_rows - 1`.
- `v_lines[k]`: x-coordinate of the boundary between column `k` and `k+1`.
  Sorted ascending. Length = `num_cols - 1`.
