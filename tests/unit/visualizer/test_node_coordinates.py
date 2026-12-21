# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Coordinate import, layout choice and preservation of grid data."""

from unittest.mock import patch

import numpy as np
import pytest
from power_grid_model import ComponentType, initialize_array

from power_grid_model_ds import Grid
from power_grid_model_ds._core.visualizer.layout.layout_config import LayoutOptions, get_default_graph_layout
from power_grid_model_ds._core.visualizer.node_coordinates import positioned_grid
from power_grid_model_ds._core.visualizer.parsers import parse_node_array
from power_grid_model_ds.visualizer import visualize

POINTS = {3: (500, 300), 1: (100, 500), 2: (300, 100)}


@pytest.fixture
def grid():
    return Grid.from_txt("S1 2", "2 3")


@pytest.mark.parametrize("use_csv", [False, True])
def test_positions_by_id(grid, tmp_path, use_csv):
    path = tmp_path / "nodes.csv"
    path.write_text("node_id,x,y\n3,500,300\n1,100,500\n2,300,100\n", encoding="utf-8-sig")
    view = positioned_grid(grid, path if use_csv else POINTS)
    assert get_default_graph_layout(grid.node) == LayoutOptions.BREADTHFIRST
    assert get_default_graph_layout(view.node) == LayoutOptions.PRESET
    parsed = parse_node_array(view.node)
    for key, (x, y) in POINTS.items():
        assert parsed[str(key)]["position"] == pytest.approx({"x": (x - 100) * 2.75, "y": -(y - 100) * 2.75})
    for array in ("line", "node"):
        for field in getattr(grid, array).columns:
            np.testing.assert_array_equal(getattr(grid, array).data[field], getattr(view, array).data[field])


def test_override_is_local(grid):
    first = positioned_grid(grid, POINTS)
    before = first.node.x.copy()
    second = positioned_grid(first, {**POINTS, 2: (400, 100)})
    np.testing.assert_array_equal(first.node.x, before)
    assert not np.array_equal(first.node.x, second.node.x)


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {**POINTS, 4: (0, 1)},
        {**POINTS, 3: (100, 500)},
        {**POINTS, 2: (np.inf, 0)},
        {**POINTS, 2: (0, np.nan)},
        {**POINTS, 1: (1,)},
        {True: (0, 1), 2: (3, 4), 3: (5, 6)},
    ],
)
def test_invalid_positions(grid, bad):
    with pytest.raises(ValueError, match=r"node|coordinate|ID"):
        positioned_grid(grid, bad)


@pytest.mark.parametrize("text", ["id,x,y\n", "node_id,x,y\n1,2,3\n1,4,5", "node_id,x,y\n1,2", "node_id,x,y\n1,2,3,4"])
def test_invalid_csv(grid, tmp_path, text):
    path = tmp_path / "nodes.csv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="CSV"):
        positioned_grid(grid, path)


@pytest.mark.parametrize("coordinates", [None, POINTS])
def test_visualize_preserves_layout_with_batch_data(grid, coordinates):
    output = initialize_array("sym_output", "node", (2, 3))
    output["id"] = grid.node.id
    updates = initialize_array("update", "line", (2, 2))
    updates["id"] = grid.line.id
    with (
        patch("power_grid_model_ds.visualizer.Dash") as dash,
        patch("power_grid_model_ds.visualizer.server_state.set_app_state") as state,
        patch("power_grid_model_ds.visualizer.get_app_layout") as layout,
    ):
        visualize(grid, {ComponentType.line: updates}, {ComponentType.node: output}, node_coordinates=coordinates)
    dash.return_value.run.assert_called_once()
    expected = LayoutOptions.PRESET if coordinates else LayoutOptions.BREADTHFIRST
    for target in (layout.call_args.args[0], state.call_args.args[0]):
        assert get_default_graph_layout(target.node) == expected
        if coordinates:
            assert parse_node_array(target.node)["2"]["position"] == {"x": 550, "y": 0}
