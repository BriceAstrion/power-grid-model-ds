# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Network hover snapshot tests."""

import pytest
from power_grid_model import ComponentType, initialize_array

from power_grid_model_ds import Grid
from power_grid_model_ds._core.visualizer.callbacks import hover


@pytest.fixture
def grid_data(monkeypatch):
    grid = Grid.from_txt("S1 2 101", "2 3 102")
    lines = initialize_array("sym_output", "line", (2, 2))
    lines["id"] = [102, 101]
    lines["p_from"] = [[8, 10], [12, 14]]
    lines["p_to"] = [[-7, -9], [-11, -13]]
    updates = initialize_array("update", "line", (2, 1))
    updates["id"] = 101
    updates["to_status"] = [[1], [0]]
    monkeypatch.setattr(hover.server_state, "get_grid", lambda: grid)
    monkeypatch.setattr(hover.server_state, "get_update_data", lambda: {ComponentType.line: updates})
    monkeypatch.setattr(hover.server_state, "get_output_data", lambda: {ComponentType.line: lines})


@pytest.mark.usefixtures("grid_data")
@pytest.mark.parametrize(("index", "expected"), [(None, 1), (0, 0)])
def test_endpoints(index, expected):
    data = hover.snapshot(index, 2, "p_from")
    assert data["index"] == expected
    line = data["items"]["101"]
    assert line["p_from"] == [10, 14][expected]
    assert line["p_to"] == [-9, -13][expected]
    assert line["to"] == [2, 1 - expected]
    assert line["q_from"] is None


@pytest.mark.usefixtures("grid_data")
@pytest.mark.parametrize("index", [None, 2])
def test_no_results(index):
    data = hover.snapshot(index, None, None)
    assert data["index"] is None
    assert data["items"]["101"]["p_from"] is None
    assert data["items"]["2"]["u"] is None


@pytest.mark.usefixtures("grid_data")
@pytest.mark.parametrize("number", [0, -1, 1.5, 3, True])
def test_invalid_heatmap_number_keeps_static_terminals(number):
    data = hover.snapshot(None, number, "p_from")
    assert data["index"] is None
    assert data["items"]["101"]["to"] == [2, 1]


@pytest.mark.usefixtures("grid_data")
def test_no_results_keeps_switch_updates(monkeypatch):
    monkeypatch.setattr(hover.server_state, "get_output_data", lambda: None)
    data = hover.snapshot(1, None, None)
    assert not data["hasResults"]
    assert data["items"]["101"]["to"] == [2, 0]
    assert data["items"]["101"]["p_to"] is None


@pytest.mark.usefixtures("grid_data")
def test_topology_only(monkeypatch):
    monkeypatch.setattr(hover.server_state, "get_output_data", lambda: None)
    monkeypatch.setattr(hover.server_state, "get_update_data", lambda: None)
    data = hover.snapshot(None, None, None)
    assert data["count"] is None
    assert data["items"]["101"]["from"] == [1, 1]


@pytest.mark.usefixtures("grid_data")
def test_node_phases_and_missing_values(monkeypatch):
    nodes = initialize_array("asym_output", "node", (2, 3))
    nodes["id"] = [3, 1, 2]
    nodes["u"][1, 2] = [230, float("nan"), 231]
    nodes["energized"][1, 2] = 1
    monkeypatch.setattr(hover.server_state, "get_output_data", lambda: {ComponentType.node: nodes})
    node = hover.snapshot(1, None, None)["items"]["2"]
    assert node["u"] == [230, None, 231]
    assert node["energized"] == 1
