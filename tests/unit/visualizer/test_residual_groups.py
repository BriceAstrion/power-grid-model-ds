# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Regression checks for optional overlays in the retained graph workspace."""

from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pytest
from dash import dcc

from power_grid_model_ds._core.visualizer.callbacks.element_selection import render_retained_uncertainty_diagnostics
from power_grid_model_ds._core.visualizer.residual_groups import eligible_groups, group_options, measurement_node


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
        sym_power_sensor=SimpleNamespace(id=np.array([101]), measured_object=[20]),
        source=SimpleNamespace(id=np.array([30, 20]), node=[5, 6]),
    )
    assert measurement_node(grid, "sym_power_sensor", 101) == 6
    assert measurement_node(grid, "sym_power_sensor", 999) is None
