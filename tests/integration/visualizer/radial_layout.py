# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Generate display coordinates for single-source radial examples."""

from collections import defaultdict

from power_grid_model_ds import Grid
from power_grid_model_ds._core.visualizer.node_coordinates import positioned_grid


def position_radial_grid(grid: Grid) -> Grid:
    """Place the source above the feeders, keeping each subtree together."""
    root = int(grid.source.node.item())
    neighbours: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for row in grid.line:
        if row.from_status and row.to_status:
            start, end = int(row.from_node.item()), int(row.to_node.item())
            neighbours[start].append((end, int(row.id.item())))
            neighbours[end].append((start, int(row.id.item())))
    depth = {root: 0}
    children: dict[int, list[int]] = defaultdict(list)
    queue = [root]
    visited_edges: set[int] = set()
    for node in queue:
        for child, edge in sorted(neighbours[node], key=lambda pair: pair[1]):
            if edge in visited_edges:
                continue
            if child in depth:
                raise ValueError("The example requires a radial grid.")
            visited_edges.add(edge)
            children[node].append(child)
            depth[child] = depth[node] + 1
            queue.append(child)
    return _positioned_grid(grid, _drawing(children, root, depth))


def _drawing(children, root, depth):
    """Fit adjacent subtrees using only levels they share. Coordinates are illustrative."""

    def place(node):
        occupied: dict[int, float] = {}
        starts = []
        offsets = {}
        for child in children[node]:
            subtree = place(child)
            shift = max((occupied[depth[k]] + 1 - x for k, x in subtree.items() if depth[k] in occupied), default=0)
            starts.append(shift)
            for k, x in subtree.items():
                offsets[k] = x + shift
                level = depth[k]
                occupied[level] = max(occupied.get(level, x + shift), x + shift)
        centre = (starts[0] + starts[-1]) / 2 if starts else 0
        return {node: 0, **{k: x - centre for k, x in offsets.items()}}

    horizontal = place(root)
    gap: dict[int, float] = defaultdict(float)
    for k, x in horizontal.items():
        for child in children[k]:
            level = depth[child]
            gap[level] = max(gap[level], 2.2, 0.65 * abs(horizontal[child] - x))
    _balance_source_gap(gap)
    return {k: (x, -sum(gap[i] for i in range(1, depth[k] + 1))) for k, x in horizontal.items()}


def _positioned_grid(grid, coordinates):
    """Use the coordinate API and uniformly enlarge dense demo layouts for readable symbols."""

    result = positioned_grid(grid, coordinates)
    span = max(x for x, y in coordinates.values()) - min(x for x, y in coordinates.values())
    if span:
        ratio = max(1, 170 * span / (result.node.x.max() - result.node.x.min()))
        result.node.x *= ratio
        result.node.y *= ratio
    return result


def _balance_source_gap(gaps: dict[int, float]) -> None:
    """Share excess source spacing across lower levels without shrinking the drawing."""
    lower_levels = len(gaps) - 1
    if lower_levels < 1:
        return
    # Keep extra space for fan-out, capped at three times the final mean lower gap.
    ratio = 3.0
    limit = sum(gaps.values()) * ratio / (lower_levels + ratio)
    if gaps[1] > limit:
        extra = (gaps[1] - limit) / lower_levels
        gaps[1] = limit
        for level in range(2, lower_levels + 2):
            gaps[level] += extra
