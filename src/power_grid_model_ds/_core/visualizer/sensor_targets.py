# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Resolve sensor terminals to component types and output fields."""

import numpy as np
from power_grid_model import ComponentType, MeasuredTerminalType

from power_grid_model_ds._core.model.grids.base import Grid

_BRANCH_COMPONENT_TYPES = (
    ComponentType.line,
    ComponentType.asym_line,
    ComponentType.link,
    ComponentType.generic_branch,
    ComponentType.transformer,
)

_FLOW_SENSOR_TERMINAL_COMPONENT_TYPES: dict[MeasuredTerminalType, tuple[ComponentType, ...]] = {
    MeasuredTerminalType.branch_from: _BRANCH_COMPONENT_TYPES,
    MeasuredTerminalType.branch_to: _BRANCH_COMPONENT_TYPES,
    MeasuredTerminalType.branch3_1: (ComponentType.three_winding_transformer,),
    MeasuredTerminalType.branch3_2: (ComponentType.three_winding_transformer,),
    MeasuredTerminalType.branch3_3: (ComponentType.three_winding_transformer,),
    MeasuredTerminalType.source: (ComponentType.source,),
    MeasuredTerminalType.shunt: (ComponentType.shunt,),
    MeasuredTerminalType.load: (ComponentType.sym_load, ComponentType.asym_load),
    MeasuredTerminalType.generator: (ComponentType.sym_gen, ComponentType.asym_gen),
}

_FLOW_SENSOR_OUTPUT_ATTRIBUTES: dict[str, dict[MeasuredTerminalType, str]] = {
    measured: {
        MeasuredTerminalType.branch_from: f"{quantity}_from",
        MeasuredTerminalType.branch_to: f"{quantity}_to",
        MeasuredTerminalType.branch3_1: f"{quantity}_1",
        MeasuredTerminalType.branch3_2: f"{quantity}_2",
        MeasuredTerminalType.branch3_3: f"{quantity}_3",
        MeasuredTerminalType.source: quantity,
        MeasuredTerminalType.shunt: quantity,
        MeasuredTerminalType.load: quantity,
        MeasuredTerminalType.generator: quantity,
    }
    for measured, quantity in (
        ("p_measured", "p"),
        ("q_measured", "q"),
        ("i_measured", "i"),
    )
}

_SIGMA_ATTRIBUTES = {
    "u_measured": "u_sigma",
    "p_measured": "p_sigma",
    "q_measured": "q_sigma",
    "i_measured": "i_sigma",
}


def flow_sensor_target(terminal: MeasuredTerminalType, measured_attr: str) -> tuple[tuple[ComponentType, ...], str]:
    """Share the terminal mapping between individual graphs and batch agreement."""
    candidates = _FLOW_SENSOR_TERMINAL_COMPONENT_TYPES.get(terminal)
    attributes = _FLOW_SENSOR_OUTPUT_ATTRIBUTES.get(measured_attr)
    if candidates is None or attributes is None or terminal not in attributes:
        raise ValueError(f"Unsupported terminal/attribute combination: {terminal}, {measured_attr}")
    return candidates, attributes[terminal]


def get_associated_sensor_data(
    grid: Grid, sensor_type: ComponentType, sensor_id: int, measured_attr: str
) -> tuple[ComponentType, str, int]:
    """Resolve a sensor's measured object to an output component and field.

    This is a lookup only. The output schema and phase dimensionality must be
    validated separately before constructing a comparison.
    """
    if measured_attr not in _SIGMA_ATTRIBUTES:
        raise ValueError(f"Unsupported measured attribute: {measured_attr}")
    if sensor_type not in (
        ComponentType.sym_voltage_sensor,
        ComponentType.asym_voltage_sensor,
        ComponentType.sym_power_sensor,
        ComponentType.asym_power_sensor,
        ComponentType.sym_current_sensor,
        ComponentType.asym_current_sensor,
    ):
        raise ValueError(f"Unsupported sensor type: {sensor_type}")

    sensor_array = getattr(grid, sensor_type.value)
    matches = np.flatnonzero(sensor_array.id == sensor_id)
    if matches.size != 1:
        raise ValueError(f"Expected exactly one {sensor_type.value} with ID {sensor_id}")
    sensor_index = int(matches[0])
    component_id = int(sensor_array.measured_object[sensor_index])

    if sensor_type in (ComponentType.sym_voltage_sensor, ComponentType.asym_voltage_sensor):
        if measured_attr != "u_measured":
            raise ValueError("Voltage sensors require 'u_measured'")
        return ComponentType.node, "u", component_id

    terminal = MeasuredTerminalType(int(sensor_array.measured_terminal_type[sensor_index]))
    candidates, field = flow_sensor_target(terminal, measured_attr)
    for candidate in candidates:
        # Not every grid contains every possible component type.
        component_array = getattr(grid, candidate.value, None)
        if component_array is None:
            continue
        if np.any(component_array.id == component_id):
            return candidate, field, component_id
    raise ValueError(f"Measured component ID {component_id} was not found")


def sensor_terminal(grid, sensors, index, field):
    """Resolve the measured object before selecting a branch side or appliance."""
    terminal = int(sensors.measured_terminal_type[index])
    try:
        candidates, attribute = flow_sensor_target(MeasuredTerminalType(terminal), field)
    except ValueError as exc:
        raise NotImplementedError(f"Unsupported terminal type {terminal}") from exc
    if candidates == (ComponentType.source,):
        return ComponentType.source, attribute
    target = int(sensors.measured_object[index])
    matches = [
        kind for kind in candidates if np.count_nonzero(getattr(getattr(grid, kind.value, None), "id", None) == target)
    ]
    if len(matches) != 1:
        raise NotImplementedError(f"Cannot resolve terminal type {terminal} for object {target}")
    return matches[0], attribute
