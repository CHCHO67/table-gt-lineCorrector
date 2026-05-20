# table-gt-line-corrector

Drawing-priority gridline corrector for **docling-format** table GT.

Refines `h_lines` / `v_lines` in a table GT dict by combining two signals:

1. **`cells_only` base** — derive grid lines from cell text-bbox midpoints
   (never cuts a cell's text bbox).
2. **Drawing snap** — for each line, replace with the nearest PDF
   **drawn ruled line** within a tolerance. PDF vector lines are the
   visual ground truth.

PDF is optional. Without it, only `cells_only` is applied.

## When to use

After a triage / classifier decides a table GT is keepable (e.g. from
[`table-gt-classifier`](https://github.com/CHCHO67/table-gt-classifier)),
run this on the docling-format dict to fine-tune grid line positions.
The cell tree (row/col/span/text) is **never modified** — so downstream
TEDS / structure metrics are unchanged.

## Install

```bash
pip install -e .
# uv
uv pip install -e .
```

Requires Python ≥ 3.10 and PyMuPDF.

## Quickstart

```python
from table_gt_line_corrector import correct_lines

gt = json.load(open("path/to/table_gt.json"))
result = correct_lines(
    gt,
    pdf_path="path/to/source.pdf",   # optional; without it, cells_only only
    snap_tol_px=10.0,
)
corrected = result.gt        # docling-format dict, h_lines/v_lines refined
audit = result.audit         # snap counts, cell containment before/after, ...
```

## Input/Output

See [`docs/INPUT_SCHEMA.md`](docs/INPUT_SCHEMA.md) for the dict schema and
coordinate conventions.

Output preserves the input schema. Only `h_lines`, `v_lines`, and a new
`_corrector` audit field are added/replaced.

## Validation metrics (optional)

`table_gt_line_corrector.metrics` provides quality metrics for comparing two line sets
on the same table (e.g. before vs after correction, this corrector vs
another):

```python
from table_gt_line_corrector.metrics import (
    word_straddle_ratio,
    drawing_align_ratio,
    drawing_coverage_ratio,
    cell_containment_ratio,
)
from table_gt_line_corrector.pdf_signals import (
    extract_word_bboxes_local,
    extract_drawn_segments_local,
    cluster_segments_to_anchors,
)
```

These are *not* used during correction — they are for downstream
inspection.

## Algorithm rationale

Two metrics are in tension on table GTs:

- **cell containment**: line should not cut a cell's text bbox. Best
  served by cell-midpoint placement.
- **visual accuracy**: line should sit on top of the PDF's drawn ruled
  line. Best served by drawing-anchored placement.

`cells_only` covers the first. Drawing snap covers the second. The
greedy 1-to-1 snap (`snap_tol_px = 10`) keeps the cell midpoint
*unless* a drawn anchor is close — drawn anchors win whenever they
exist nearby. Lines without nearby anchors stay at the cell midpoint.

Empirically on 15,668 DocLayNet tables this gives:

| Metric | docling raw GT | this corrector |
|---|---:|---:|
| cell_containment | 91.96% | 96.07% |
| drawing_align | 0.388 | 0.472 |
| word_straddle ↓ | 0.046 | 0.040 |

Cells / structure / text — unchanged. TEDS / TEDS-S — unchanged.

## License

MIT.
