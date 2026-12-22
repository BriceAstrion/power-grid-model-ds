# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

import numpy as np
import pytest
from power_grid_model import ComponentType, DatasetType, initialize_array

from power_grid_model_ds import Grid
from power_grid_model_ds._core.visualizer.callbacks import element_selection as selection


@pytest.fixture
def voltage_grid():
    grid = Grid.empty()

    nodes = grid.node.__class__.empty(2)
    nodes.id = np.array([1001, 2001], dtype=np.int32)
    grid.append(nodes)

    sensors = grid.sym_voltage_sensor.__class__.empty(2)
    sensors.id = np.array([12001, 12002], dtype=np.int32)
    sensors.measured_object = np.array([1001, 2001], dtype=np.int32)
    grid.append(sensors)

    return grid


@pytest.fixture
def voltage_datasets():
    updates = initialize_array(
        DatasetType.update,
        ComponentType.sym_voltage_sensor,
        (2, 2),
    )
    updates["id"][:] = [[12001, 12002], [12001, 12002]]
    updates["u_measured"][:] = [[230.0, 235.0], [231.0, 236.0]]
    updates["u_sigma"][:] = [[1.0, 2.0], [1.5, 2.5]]

    outputs = initialize_array(
        DatasetType.sym_output,
        ComponentType.node,
        (2, 2),
    )
    outputs["id"][:] = [[1001, 2001], [1001, 2001]]
    outputs["u"][:] = [[229.5, 234.5], [230.5, 235.5]]

    return (
        {ComponentType.sym_voltage_sensor: updates},
        {ComponentType.node: outputs},
    )


@pytest.fixture
def render_voltage(voltage_grid, voltage_datasets, monkeypatch):
    """Use the same dense voltage callback as retained measurement graphs."""
    updates, outputs = voltage_datasets
    monkeypatch.setattr(selection, "get_grid", lambda: voltage_grid)
    monkeypatch.setattr(selection, "get_update_data", lambda: updates)
    monkeypatch.setattr(selection, "get_output_data", lambda: outputs)
    return selection._voltage_comparison_graph


@pytest.mark.parametrize(
    ("sensor_id", "measured", "estimated", "sigma"),
    [(12001, [230, 231], [229.5, 230.5], [1, 1.5]), (12002, [235, 236], [234.5, 235.5], [2, 2.5])],
)
def test_selected_sensor_and_sigma_changes(render_voltage, sensor_id, measured, estimated, sigma):
    for multiplier in (0, 2, 3):
        figure, graph, controls = render_voltage(sensor_id, multiplier)
        assert graph == controls == {"display": "block"}
        assert figure.layout.xaxis.title.text == "Scenario Index"
        assert figure.layout.yaxis.title.text == "Voltage (V)"
        lower, upper, measurement, calculation = figure.data
        width = multiplier * np.array(sigma)
        np.testing.assert_allclose(lower.y, measured - width)
        np.testing.assert_allclose(upper.y, measured + width)
        np.testing.assert_allclose(measurement.y, measured)
        np.testing.assert_allclose(calculation.y, estimated)
        for trace in figure.data:
            np.testing.assert_array_equal(trace.x, [0, 1])


@pytest.mark.parametrize(("sensor_id", "multiplier"), [(99999, 3), (12001, -1), (12001, np.nan)])
def test_invalid_selection_never_displays_previous_series(render_voltage, sensor_id, multiplier):
    assert len(render_voltage(12001, 3)[0].data) == 4
    figure, graph, _ = render_voltage(sensor_id, multiplier)
    assert graph == {"display": "none"}
    assert len(figure.data) == 0


def test_no_calculation_output(render_voltage, monkeypatch):
    monkeypatch.setattr(selection, "get_output_data", lambda: None)
    assert render_voltage(12001, 3) is None
