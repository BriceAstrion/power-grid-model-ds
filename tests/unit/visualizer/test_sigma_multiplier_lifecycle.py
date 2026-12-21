# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Regression tests for the shared sigma multiplier callback lifecycle."""

from unittest.mock import Mock

import plotly.graph_objects as go
import pytest
from dash.exceptions import PreventUpdate

from power_grid_model_ds._core.visualizer.callbacks import element_selection


@pytest.mark.parametrize("value", [0, 0.5, 2, 5.0])
def test_store_accepts_valid_multiplier(value):
    """Store a valid multiplier for subsequent measurement selections."""
    stored = element_selection.store_valid_sigma_multiplier(value)

    assert stored == float(value)
    assert isinstance(stored, float)


@pytest.mark.parametrize(
    "value",
    [None, -1, True, "2", float("nan"), float("inf"), -float("inf")],
)
def test_store_rejects_invalid_multiplier(value):
    """Do not replace the last valid multiplier with invalid input."""
    with pytest.raises(PreventUpdate):
        element_selection.store_valid_sigma_multiplier(value)


@pytest.mark.parametrize(
    ("group", "attribute", "helper_name"),
    [
        (
            "sym_voltage_sensor",
            "u_measured",
            "_try_voltage_comparison",
        ),
        (
            "sym_power_sensor",
            "p_measured",
            "_flow_comparison_graph",
        ),
        (
            "sym_power_sensor",
            "q_measured",
            "_flow_comparison_graph",
        ),
    ],
)
def test_new_selection_receives_stored_multiplier(monkeypatch, group, attribute, helper_name):
    """Forward the current valid multiplier to the comparison builder."""
    multiplier = element_selection.store_valid_sigma_multiplier(1.5)

    expected = go.Figure(data=[go.Scatter(y=[1.0, 2.0])])
    builder = Mock(return_value=(expected, {"display": "block"}, {}))

    monkeypatch.setattr(element_selection, helper_name, builder)

    figure, style, _ = element_selection.cell_selection_graph(
        {"group": group, "id": 17, "column": attribute},
        node_data=[{"id": "node-1"}],
        edge_data=[],
        sigma_multiplier=multiplier,
    )

    assert figure is expected
    assert style == {"display": "block"}

    if group == "sym_voltage_sensor":
        builder.assert_called_once_with(17, multiplier)
    else:
        builder.assert_called_once_with(17, attribute, multiplier)


@pytest.mark.parametrize("multiplier", [0.0, 1.5, 3.0])
def test_multiplier_preserves_hidden_diagnostic(monkeypatch, multiplier):
    """Changing the multiplier keeps a removed residual hidden."""
    cell = {"group": "sym_voltage_sensor", "id": 17, "column": "u_measured"}
    hidden = ["sym_voltage_sensor|17|u_measured"]
    builder = Mock(return_value=(go.Figure(), {"display": "block"}, {}))
    monkeypatch.setattr(element_selection, "_try_voltage_comparison", builder)
    cards = element_selection._prepare_cards([cell], multiplier, hidden)
    builder.assert_called_once_with(17, multiplier)
    assert len(cards) == 1
    assert cards[0].diagnostic == []


@pytest.mark.parametrize("multiplier", [0.0, 1.5, 3.0])
def test_multiplier_does_not_restore_removed_cards(multiplier):
    """Cleared comparisons stay absent even with residual selections."""
    assert element_selection.render_retained_workspace([], [], ["u_measured"], multiplier)[0] == []
