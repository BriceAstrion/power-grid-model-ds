# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Regression tests for F05 table presentation and attribute traces."""

from types import SimpleNamespace

import numpy as np
import plotly.graph_objects as go
import pytest
from power_grid_model import ComponentType

from power_grid_model_ds._core.visualizer.attribute_plot import add_attribute_traces
from power_grid_model_ds._core.visualizer.callbacks import element_selection
from power_grid_model_ds._core.visualizer.layout.attribute_table import attribute_table


def test_output_columns_have_readable_headers_and_widths():
    array_data = SimpleNamespace(columns=["id", "u_rated"])
    rows = [
        {
            "id": 1,
            "u_rated": 400.0,
            "output__u": 401.0,
            "output__p": 100.0,
        }
    ]

    table = attribute_table(array_data, "node", rows)
    assert table.id == {"type": "selection-inspector", "group": "node"}
    assert table.children[0].data == rows
    # The integrated inspector displays attributes vertically, not as AG Grid columns.
    attribute_rows = table.children[2:]
    labels = [row.children[0].children[0].children for row in attribute_rows]
    assert "u_rated" in labels
    assert "Output: u" in labels
    assert "Output: p" in labels
    assert all(row.children[0].children[0].style["overflowWrap"] == "anywhere" for row in attribute_rows)


def test_table_preserves_missing_output_values():
    array_data = SimpleNamespace(columns=["id"])
    rows = [{"id": 1, "output__u": None}]

    table = attribute_table(array_data, "node", rows)

    assert table.children[0].data[0]["output__u"] is None


@pytest.mark.parametrize("series_count", [1, 2, 3, 4])
def test_multiseries_graph_accepts_different_series_counts(series_count):
    figure = go.Figure()
    x_values = np.arange(4)
    y_values = np.arange(4 * series_count).reshape(4, series_count)

    result = add_attribute_traces(figure, x_values, y_values, "u")

    assert result is True
    assert len(figure.data) == series_count

    for index, trace in enumerate(figure.data):
        assert trace.name == f"u_phase_{index}"
        assert len(trace.x) == 4
        assert len(trace.y) == 4


def test_scalar_graph_creates_one_trace():
    figure = go.Figure()

    result = add_attribute_traces(
        figure,
        np.array([0, 1, 2]),
        np.array([230.0, 231.0, 229.0]),
        "u",
    )

    assert result is True
    assert len(figure.data) == 1


@pytest.mark.parametrize(
    ("x_values", "y_values"),
    [
        (np.array([]), np.array([])),
        (np.array([0, 1]), np.array([230.0])),
        (np.array([0, 1]), np.ones((3, 2))),
        (np.array([0, 1]), np.empty((2, 0))),
        (np.array([0, 1]), np.ones((2, 2, 2))),
    ],
)
def test_invalid_graph_shapes_are_rejected(x_values, y_values):
    figure = go.Figure()

    result = add_attribute_traces(figure, x_values, y_values, "u")

    assert result is False
    assert len(figure.data) == 0


@pytest.mark.parametrize(("shape", "count"), [((3,), 1), ((3, 4), 4), ((0,), 0), ((2, 3), 0)])
def test_attribute_callback_uses_validated_traces(monkeypatch, shape, count):
    monkeypatch.setattr(element_selection, "_get_y_data_for_cell_selection", lambda *_: (np.arange(3), np.ones(shape)))
    figure, style, _ = element_selection._create_attribute_graph(ComponentType.node, 1, "u")
    assert len(figure.data) == count
    assert style["display"] == ("block" if count else "none")
