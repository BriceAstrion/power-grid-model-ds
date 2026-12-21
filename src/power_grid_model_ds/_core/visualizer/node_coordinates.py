# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Match externally supplied planar coordinates to nodes for display."""

import csv
from collections.abc import Mapping
from dataclasses import dataclass
from math import sqrt
from numbers import Integral
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from power_grid_model_ds import Grid
from power_grid_model_ds._core.visualizer.grid_utils import dynamic_grid_obj_from_grid

NodeCoordinates = Mapping[int, tuple[float, float]] | str | Path
_MIN_SPAN = 1100
_NODE_SPACING = 180


def _read_points(path: Path) -> dict[int, tuple[float, float]]:
    """Read numeric node IDs and projected coordinates, rejecting repeated IDs."""
    points = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != ["node_id", "x", "y"]:
            raise ValueError("Expected CSV header node_id,x,y")
        for row in rows:
            try:
                key = int(row["node_id"])
                point = (float(row["x"]), float(row["y"]))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid coordinate on CSV line {rows.line_num}") from exc
            if key in points or None in row:
                raise ValueError(f"Duplicate node ID or extra field on CSV line {rows.line_num}")
            points[key] = point
    return points


def _display_points(grid: Grid, coordinates: NodeCoordinates) -> NDArray[np.float64]:
    points = _read_points(Path(coordinates)) if isinstance(coordinates, (str, Path)) else coordinates
    ids = list(map(int, grid.node.id))
    if any(isinstance(key, bool) or not isinstance(key, Integral) for key in points):
        raise ValueError("Node IDs must be integers")
    if not ids or len(ids) != len(set(ids)) or set(ids) != set(points):
        raise ValueError("Supply exactly one coordinate pair for every grid node ID")
    try:
        xy = np.array([points[key] for key in ids], dtype=np.float64)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Expected numeric coordinate pairs") from exc
    if xy.shape != (len(ids), 2) or not np.isfinite(xy).all():
        raise ValueError("Expected two finite coordinates per node")
    if len(np.unique(xy, axis=0)) != len(ids):
        raise ValueError("Coincident coordinates would hide distinct nodes")
    # Keep one scale for both axes. The existing parser inverts Y for the screen.
    with np.errstate(over="ignore"):
        xy -= xy.min(axis=0)
    span = xy.max()
    if not np.isfinite(span):
        raise ValueError("Coordinate range is too large")
    if span:
        xy = xy / span * max(_MIN_SPAN, sqrt(len(ids)) * _NODE_SPACING)
    return xy


def positioned_grid(grid: Grid, coordinates: NodeCoordinates) -> Grid:
    """Preserve the caller's grid and any custom node attributes."""
    xy = _display_points(grid, coordinates)
    node_type = type(
        "PositionedNodes", (type(grid.node),), {"__annotations__": {"x": NDArray[np.float64], "y": NDArray[np.float64]}}
    )
    grid_type: type[Grid] = dataclass(type("PositionedGrid", (type(grid),), {"__annotations__": {"node": node_type}}))
    result = dynamic_grid_obj_from_grid(grid_type, grid)
    result.node.x = xy[:, 0]
    result.node.y = xy[:, 1]
    return result
