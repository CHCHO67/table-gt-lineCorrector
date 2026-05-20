"""Drawing-priority gridline corrector for docling-format table GT.

Pipeline:
  1. ``cells_only``: derive h/v line positions from cell bbox midpoints
     (text-aware, never cuts a cell's text bbox).
  2. ``drawing snap``: for each line, replace with the nearest PDF drawn
     anchor within ``snap_tol_px``. Drawn lines = visual ground truth.

Public API
----------
- correct_lines(gt, pdf_path=None, ...) → CorrectResult
- Input/output: docling-format dict (see docs/INPUT_SCHEMA.md)
"""
from __future__ import annotations

from .line_corrector import CorrectResult, correct_lines

__all__ = ["correct_lines", "CorrectResult"]
__version__ = "0.1.0"
