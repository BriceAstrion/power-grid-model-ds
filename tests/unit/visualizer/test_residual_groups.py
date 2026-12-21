# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Optional residual overlays in the integrated retained workspace."""

from types import SimpleNamespace

import numpy as np
import pytest
from dash import dcc
from power_grid_model import ComponentType as C, MeasuredTerminalType as Terminal, initialize_array

from power_grid_model_ds._core.visualizer.callbacks import element_selection as es
from power_grid_model_ds._core.visualizer.comparison_plot import (
    ComparisonPlotOptions,
    create_measurement_comparison_figure,
)
from power_grid_model_ds._core.visualizer.measurement_comparison import MeasurementComparison
from power_grid_model_ds._core.visualizer.residual_groups import QUANTITIES, toggle_quantity


def sensor(number, column="u_measured"):
    return {
        "id": number,
        "column": column,
        "group": "sym_voltage_sensor" if column == "u_measured" else "sym_power_sensor",
    }


@pytest.fixture
def workspace(monkeypatch):
    grid = SimpleNamespace(
        sym_voltage_sensor=SimpleNamespace(id=np.array([101, 102, 103]), measured_object=[1, 2, 1]),
        sym_power_sensor=SimpleNamespace(
            id=np.array([201, 202]), measured_object=[4, 7], measured_terminal_type=[2, 2]
        ),
        source=SimpleNamespace(id=np.array([7, 4]), node=[2, 1]),
    )
    monkeypatch.setattr(es, "get_grid", lambda: grid)
    axes = {}

    def plot(selection, multiplier):
        sid = selection["id"]
        comparison = MeasurementComparison(
            scenario_indices=np.array(axes.get(sid, [10, 20, 30])),
            measured=np.array([230.0, 230.0, 230.0]),
            estimated=np.array([231.0, np.nan, 233.0]),
            sigma=np.array([2.0, 2.0, 2.0]),
        )
        options = ComparisonPlotOptions("Measurement", "Voltage", "V", sid, selection["group"], selection["column"])
        return create_measurement_comparison_figure(comparison, options, multiplier), {"display": "block"}, {}

    monkeypatch.setattr(es, "cell_selection_graph", plot)
    return axes


@pytest.mark.parametrize(("quantity", "start"), [("u_measured", 101), ("p_measured", 201), ("q_measured", 201)])
@pytest.mark.usefixtures("workspace")
def test_combine_and_restore(quantity, start):
    selections = [sensor(start, quantity), sensor(start + 1, quantity)]
    separate, options, active = es.render_retained_workspace(selections, [], [], 2)
    assert len(separate) == 2
    assert options[0]["value"] == quantity
    assert not active
    cards, _, active = es.render_retained_workspace(selections, [], [quantity], 2)
    assert active == [quantity]
    assert len(cards) == 3
    plot = cards[0].children[0].figure
    assert plot["layout"]["legend"] == {
        "orientation": "v",
        "x": 1.01,
        "xanchor": "left",
        "y": 1,
        "yanchor": "top",
        "font": {"size": 12},
        "tracegroupgap": 0,
    }
    lines = [line for line in plot["data"] if line["showlegend"]]
    assert [line["name"] for line in lines] == [f"Node 1 · Sensor {start}", f"Node 2 · Sensor {start + 1}"]
    assert {line["line"]["dash"] for line in lines} == {
        "u_measured": {"solid"},
        "p_measured": {"dash"},
        "q_measured": {"dot"},
    }[quantity]
    assert lines[0]["line"]["color"] != lines[1]["line"]["color"]
    assert len(plot["layout"]["shapes"]) == 1
    assert len(cards[0].children[1].children) == 2
    for i, card in enumerate(cards[1:]):
        original = separate[i].children[3].children[-1].figure.to_plotly_json()["data"][0]
        for field in ("x", "y", "customdata", "connectgaps"):
            assert lines[i][field] == original[field]
        assert len(card.children[2].figure.data) == 4
        assert len(card.children[3].children) == 1
    restored, _, _ = es.render_retained_workspace(selections, [], [], 2)
    assert all(isinstance(card.children[3].children[-1], dcc.Graph) for card in restored)


def test_same_node_or_mismatched_axes_stay_separate(workspace):
    assert es.render_retained_workspace([sensor(101), sensor(103)], [], ["u_measured"], 2)[1:] == ([], [])
    workspace[102] = [11, 21, 31]
    assert es.render_retained_workspace([sensor(101), sensor(102)], [], ["u_measured"], 2)[1:] == ([], [])


@pytest.mark.usefixtures("workspace")
def test_quantities_remain_independent():
    selections = [sensor(i, q) for q in ["p_measured", "q_measured"] for i in [201, 202]]
    cards, options, active = es.render_retained_workspace(selections, [], ["p_measured"], 2)
    assert len(options) == 2
    assert active == ["p_measured"]
    assert len(cards) == 5
    assert len(cards[-1].children[3].children) == 2
    assert es.render_retained_workspace(selections[1:3], [], active, 2)[1:] == ([], [])


@pytest.mark.usefixtures("workspace")
def test_remove_residual_preserves_measurements_and_clear_resets():
    selections = [sensor(101), sensor(102)]
    cards, options, active = es.render_retained_workspace(
        selections, ["sym_voltage_sensor|101|u_measured"], ["u_measured"], 2
    )
    assert len(cards) == 2
    assert all(isinstance(card.children[2], dcc.Graph) for card in cards)
    assert not options
    assert not active
    assert es.render_retained_workspace([], [], ["u_measured"], 2) == ([], [], [])


@pytest.mark.usefixtures("workspace")
def test_three_voltage_residuals():
    grid = es.get_grid()
    grid.sym_voltage_sensor.measured_object = [1, 2, 3]
    selections = [sensor(sid) for sid in (101, 102, 103)]
    cards, options, active = es.render_retained_workspace(selections, [], ["u_measured"], 2)
    assert active == ["u_measured"]
    assert options[0]["label"].endswith("(3)")
    lines = [line for line in cards[0].children[0].figure["data"] if line["showlegend"]]
    assert len(cards) == 4
    assert len({line["name"] for line in lines}) == 3
    assert {line["line"]["dash"] for line in lines} == {"solid"}
    assert len({line["line"]["color"] for line in lines}) == 3


@pytest.mark.usefixtures("workspace")
def test_subset_keeps_other_residuals():
    es.get_grid().sym_voltage_sensor.measured_object = [1, 2, 3]
    selections = [sensor(sid) for sid in (101, 102, 103)]
    picks = {q: [] for q in QUANTITIES}
    picks["u_measured"] = ["sym_voltage_sensor|101|u_measured", "sym_voltage_sensor|103|u_measured"]

    def render():
        return es.update_residual_workspace(selections, [], ["u_measured"], *picks.values(), 3)[0]

    cards = render()
    lines = [t["name"] for t in cards[0].children[0].figure["data"] if t["showlegend"]]
    assert lines == ["Node 1 · Sensor 101", "Node 3 · Sensor 103"]
    assert isinstance(cards[2].children[3].children[-1], dcc.Graph)
    picks["u_measured"].pop()
    assert len(render()) == 3
    picks["u_measured"].clear()
    assert len(render()) == 4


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
    cards, _, active = es.render_retained_workspace([sensor(i, field) for i in sensors.id.tolist()], [], [field], 3)
    assert active == [field]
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
    cards, _, active = es.render_retained_workspace(
        [dict(sensor(i, field), group="sym_current_sensor") for i in [21, 22]], [], [field], 3
    )
    assert active == [field]
    traces = cards[0].children[0].figure["data"]
    assert {t["line"]["dash"] for t in traces} == {"dashdot" if quantity == "i" else "longdash"}
    np.testing.assert_allclose([float(t["customdata"][0][0]) for t in traces], [2, 3])


def test_quantity_buttons_toggle_independently():
    voltage = toggle_quantity([], "toggle-u_measured")
    both = toggle_quantity(voltage, "toggle-p_measured")
    assert both == ["u_measured", "p_measured"]
    assert toggle_quantity(both, "toggle-u_measured") == ["p_measured"]
    assert toggle_quantity(both, "pick-u_measured") == both


@pytest.mark.usefixtures("workspace")
def test_pair_combines_without_filter_after_third_sensor_removed():
    field = "u_measured"
    choices = {q: [] for q in QUANTITIES}
    choices[field] = ["sym_voltage_sensor|101|u_measured", "sym_voltage_sensor|103|u_measured"]
    cards, _, _, *controls = es.update_residual_workspace([sensor(101), sensor(102)], [], [field], *choices.values(), 3)
    assert len(cards) == 3
    offset = list(QUANTITIES).index(field) * 4
    assert controls[offset + 1] == []
    assert controls[offset + 2] is True


@pytest.mark.parametrize("choice", [[], ["a", "b", "c"], ["c", "a", "b"]])
def test_full_selection_skips_replot(choice):
    options = [{"value": key} for key in "abc"]
    rendered = es.residuals.rendered_picks([options, [], False, ""])
    assert es.residuals.same_comparison([choice], rendered)
    assert not es.residuals.same_comparison([["b", "c"]], rendered)
    partial = es.residuals.rendered_picks([options, ["a", "b"], False, ""])
    assert not es.residuals.same_comparison([choice], partial)


@pytest.mark.usefixtures("workspace")
def test_color_identifies_node_across_reversed_sensor_orders():
    selections = [sensor(101), sensor(102), sensor(202, "p_measured"), sensor(201, "p_measured")]
    cards, _, _ = es.render_retained_workspace(selections, [], ["u_measured", "p_measured"], 2)

    def colors(card):
        return {t["name"].split(" · ")[0]: t["line"]["color"] for t in card.children[0].figure["data"]}

    assert colors(cards[0]) == colors(cards[1])
    for card in cards[:2]:
        for trace in card.children[0].figure["data"]:
            assert trace["marker"]["color"] == trace["line"]["color"]


@pytest.mark.usefixtures("workspace")
def test_filter_does_not_reassign_node_colors():
    es.get_grid().sym_voltage_sensor.measured_object = [1, 2, 3]
    selections = [sensor(sid) for sid in (101, 102, 103)]

    def colors(picks):
        cards, *_ = es.render_retained_workspace(selections, [], ["u_measured"], 2, [picks, [], [], [], []])
        return [t["line"]["color"] for t in cards[0].children[0].figure["data"] if t["showlegend"]]

    assert colors(["sym_voltage_sensor|102|u_measured", "sym_voltage_sensor|103|u_measured"]) == colors([])[1:]


@pytest.mark.usefixtures("workspace")
def test_same_node_sensors_share_line_but_have_different_symbols():
    cards, _, _ = es.render_retained_workspace([sensor(101), sensor(102), sensor(103)], [], ["u_measured"], 2)
    first, other, last = [t for t in cards[0].children[0].figure["data"] if t["showlegend"]]
    assert first["line"] == last["line"]
    assert first["marker"]["symbol"] != last["marker"]["symbol"]
    assert other["mode"] == "lines"
