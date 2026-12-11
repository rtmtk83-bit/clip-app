"""The crop path maths, without needing a real face."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.reframe import build_crop_path, crop_expression  # noqa: E402


def test_no_samples_keeps_the_centre():
    path = build_crop_path([], 10.0)
    assert path[0][1] == 0.5 and path[-1][1] == 0.5


def test_detections_are_interpolated_and_clamped():
    path = build_crop_path([(0.0, 0.2), (4.0, 0.8)], 4.0, control_interval=1.0, smoothing=0)
    values = [value for _, value in path]
    assert values[0] == 0.2
    assert values[-1] == 0.8
    assert all(0.0 <= value <= 1.0 for value in values)
    assert values == sorted(values)


def test_expression_is_bounded_by_the_frame():
    path = build_crop_path([(0.0, 0.0), (5.0, 1.0)], 5.0, smoothing=0)
    expr = crop_expression(path, 1080)
    assert expr.startswith("max(0,min(")
    assert "iw-1080" in expr
    assert "t" in expr


def test_expression_has_one_branch_per_control_point():
    path = build_crop_path([(0.0, 0.3), (2.0, 0.6), (4.0, 0.4)], 4.0,
                           control_interval=1.0, smoothing=0)
    expr = crop_expression(path, 1080)
    assert expr.count("if(lt(t,") == len(path) - 1
