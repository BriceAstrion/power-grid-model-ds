# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Regression checks for optional overlays in the retained graph workspace."""

from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest
from dash import dcc
from power_grid_model import ComponentType as C, MeasuredTerminalType as Terminal, initialize_array

from power_grid_model_ds._core.visualizer.callbacks import element_selection as es
from power_grid_model_ds._core.visualizer.callbacks.element_selection import render_retained_uncertainty_diagnostics
from power_grid_model_ds._core.visualizer.residual_groups import (
    QUANTITIES,
    eligible_groups,
    group_options,
    measurement_node,
    toggle_quantity,
)


def entry(node, sensor, quantity="u_measured"):
    group = "sym_voltage_sensor" if quantity == "u_measured" else "sym_power_sensor"
    return {
        "key": f"{group}|{sensor}|{quantity}",
        "comparison": {"layout": {"meta": {"scenario_indices": [0, 1, 2]}}},
        "diagnostic": {
            "layout": {"meta": {"node_id": node, "retention_sensor_id": sensor, "retention_attribute": quantity}},
            "data": [{"x": [0, 1, 2], "y": [0.5, None, 1.3], "connectgaps": False, "customdata": [[1], [2], [3]]}],
        },
    }


@pytest.mark.parametrize("quantity", ["u_measured", "p_measured", "q_measured"])
def test_opt_in_and_restore(quantity):
    entries = [entry(11, 101, quantity), entry(12, 102, quantity)]
    before = deepcopy(entries)
    _, separate = render_retained_uncertainty_diagnostics(entries)
    assert len(separate) == 2
    assert all(isinstance(card.children[-1], dcc.Graph) for card in separate)
    _, combined = render_retained_uncertainty_diagnostics(entries, [quantity])
    assert len(combined) == 3
    assert all(isinstance(card.children[1], dcc.Graph) for card in combined[1:])
    first, second = combined[0].children[0].figure["data"]
    assert first["name"] == "Node 11 · Sensor 101"
    assert second["name"] == "Node 12 · Sensor 102"
    assert first["line"]["dash"] != second["line"]["dash"]
    assert first["line"]["color"] != second["line"]["color"]
    assert first["y"] == [0.5, None, 1.3]
    assert first["connectgaps"] is False
    assert first["customdata"] == [[1], [2], [3]]
    assert entries == before
    _, restored = render_retained_uncertainty_diagnostics(entries, [])
    assert restored[0].children[-1].figure == before[0]["diagnostic"]


def test_quantity_and_node_boundaries():
    rows = [
        entry(1, 1),
        entry(1, 2),
        entry(2, 3, "p_measured"),
        entry(3, 4, "q_measured"),
        entry(4, 5, "u_angle_measured"),
    ]
    assert group_options(rows, ["u_measured"]) == ([], [])
    rows.append(entry(3, 6, "p_measured"))
    assert list(eligible_groups(rows)) == ["p_measured"]
    rows[-1]["comparison"]["layout"]["meta"]["scenario_indices"] = [1, 2, 3]
    assert eligible_groups(rows) == {}


def test_removing_diagnostic_or_clearing_drops_only_ineligible_choices():
    rows = [entry(1, 1), entry(2, 2), entry(1, 3, "q_measured"), entry(2, 4, "q_measured")]
    rows[0]["diagnostic"] = None
    assert group_options(rows, ["u_measured", "q_measured"])[1] == ["q_measured"]
    assert group_options([], ["q_measured"]) == ([], [])


def test_isolated_points_and_unavailable_scenarios():
    rows = [entry(1, 1), entry(2, 2)]
    graph = rows[1]["diagnostic"]
    graph["data"].append({"mode": "markers", "x": [2], "y": [1.3]})
    graph["layout"].update(
        shapes=[{"y0": 1, "y1": 1}],
        annotations=[
            {"yref": "paper", "text": "Unavailable scenarios (1): 1"},
            {"yref": "y", "text": "1 sigma reference"},
        ],
    )
    _, cards = render_retained_uncertainty_diagnostics(rows, ["u_measured"])
    plot, warnings = cards[0].children
    assert len(plot.figure["layout"]["shapes"]) == 1
    assert len(plot.figure["layout"]["annotations"]) == 1
    assert "Node 2" in warnings.children[0].children
    _, line, marker = plot.figure["data"]
    assert line["legendgroup"] == marker["legendgroup"]
    assert marker["showlegend"] is False


def test_source_id_is_resolved_to_node():
    grid = SimpleNamespace(
        sym_power_sensor=SimpleNamespace(id=np.array([101]), measured_object=[20], measured_terminal_type=[2]),
        source=SimpleNamespace(id=np.array([30, 20]), node=[5, 6]),
    )
    assert measurement_node(grid, "sym_power_sensor", 101) == 6
    assert measurement_node(grid, "sym_power_sensor", 999) is None


def _flow_cards(ids, field):
    entries = []
    group = "sym_current_sensor" if field.startswith("i") else "sym_power_sensor"
    for sid in ids:
        cell = dict(group=group, id=int(sid), column=field)
        figure = es._get_power_comparison_figure(int(sid), field).to_plotly_json()
        diagnostic, style = es.update_uncertainty_diagnostic_graph(figure, {"display": "block"}, cell)
        assert style["display"] == "block"
        entries.append(dict(key=str(sid), comparison=figure, diagnostic=diagnostic.to_plotly_json()))
    return render_retained_uncertainty_diagnostics(entries, [field])[1]


def test_two_sensor_pair_and_selected_subset():
    rows = [entry(i, i + 100) for i in (1, 2, 3)]
    choices = {q: [] for q in QUANTITIES}
    choices["u_measured"] = [rows[0]["key"], rows[2]["key"]]
    for size in (2, 3):
        _, cards, *controls = render_retained_uncertainty_diagnostics(
            rows[:size], ["u_measured"], list(choices.values())
        )
        lines = cards[0].children[0].figure["data"]
        assert [line["name"] for line in lines] == ["Node 1 · Sensor 101", f"Node {size} · Sensor {size + 100}"]
        assert controls[2 + 3 * len(QUANTITIES) + 2] is (size == 2)
    assert isinstance(cards[2].children[-1], dcc.Graph)


@pytest.mark.parametrize("quantity", ["p", "q"])
def test_branch_and_load_residuals(monkeypatch, quantity):
    sensors = SimpleNamespace(
        id=np.array([21, 22, 23]),
        measured_object=[10, 10, 11],
        measured_terminal_type=[Terminal.branch_from, Terminal.branch_to, Terminal.load],
        p_measured=[10.0, 10.0, 10.0],
        q_measured=[10.0, 10.0, 10.0],
        p_sigma=[np.nan] * 3,
        q_sigma=[np.nan] * 3,
        power_sigma=[np.sqrt(8)] * 3,
    )
    grid = SimpleNamespace(
        sym_power_sensor=sensors,
        line=SimpleNamespace(id=np.array([10]), from_node=[1], to_node=[2]),
        sym_load=SimpleNamespace(id=np.array([11]), node=[3]),
    )
    line = initialize_array("sym_output", "line", (2, 1))
    line["id"] = 10
    line[quantity + "_from"] = 8
    line[quantity + "_to"] = -6
    load = initialize_array("sym_output", "sym_load", (2, 1))
    load["id"] = 11
    load[quantity] = 4
    monkeypatch.setattr(es, "get_grid", lambda: grid)
    monkeypatch.setattr(es, "get_output_data", lambda: {C.line: line, C.sym_load: load})
    monkeypatch.setattr(es, "get_update_data", lambda: None)
    field = quantity + "_measured"
    cards = _flow_cards(sensors.id, field)
    traces = cards[0].children[0].figure["data"]
    assert [t["name"] for t in traces] == ["Node 1 · Sensor 21", "Node 2 · Sensor 22", "Node 3 · Sensor 23"]
    np.testing.assert_allclose([float(t["customdata"][0][0]) for t in traces], [1, 8, 3])


@pytest.mark.parametrize("quantity", ["i", "i_angle"])
def test_current_residuals(monkeypatch, quantity):
    sensors = SimpleNamespace(
        id=np.array([21, 22]),
        measured_object=[10, 10],
        measured_terminal_type=[Terminal.branch_from, Terminal.branch_to],
        i_measured=[10.0, 10.0],
        i_angle_measured=[1.0, 1.0],
        i_sigma=[0.1] * 2,
        i_angle_sigma=[0.1] * 2,
    )
    grid = SimpleNamespace(
        sym_current_sensor=sensors, line=SimpleNamespace(id=np.array([10]), from_node=[1], to_node=[2])
    )
    output = initialize_array("sym_output", "sym_current_sensor", (2, 2))
    output["id"] = [21, 22]
    output["energized"] = 1
    output[quantity + "_residual"] = [0.2, -0.3]
    monkeypatch.setattr(es, "get_grid", lambda: grid)
    monkeypatch.setattr(es, "get_output_data", lambda: {C.sym_current_sensor: output})
    monkeypatch.setattr(es, "get_update_data", lambda: None)
    field = quantity + "_measured"
    cards = _flow_cards(sensors.id, field)
    traces = cards[0].children[0].figure["data"]
    np.testing.assert_allclose([float(t["customdata"][0][0]) for t in traces], [2, 3])


def test_quantity_buttons_toggle_independently():
    voltage = toggle_quantity([], "toggle-u_measured")
    both = toggle_quantity(voltage, "toggle-p_measured")
    assert both == ["u_measured", "p_measured"]
    assert toggle_quantity(both, "toggle-u_measured") == ["p_measured"]
    assert toggle_quantity(both, "pick-u_measured") == both
