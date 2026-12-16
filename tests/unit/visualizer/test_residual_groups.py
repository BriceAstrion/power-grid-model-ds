# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Optional residual overlays in the integrated retained workspace."""

from types import SimpleNamespace

import numpy as np
import pytest
from dash import dcc

from power_grid_model_ds._core.visualizer.callbacks import element_selection as es
from power_grid_model_ds._core.visualizer.comparison_plot import (
    ComparisonPlotOptions,
    create_measurement_comparison_figure,
)
from power_grid_model_ds._core.visualizer.measurement_comparison import MeasurementComparison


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
        sym_power_sensor=SimpleNamespace(id=np.array([201, 202]), measured_object=[4, 7]),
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
    lines = [line for line in plot["data"] if line["showlegend"]]
    assert [line["name"] for line in lines] == [f"Node 1 · Sensor {start}", f"Node 2 · Sensor {start + 1}"]
    assert lines[0]["line"]["dash"] != lines[1]["line"]["dash"]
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
    assert len({line["line"]["dash"] for line in lines}) == 3
