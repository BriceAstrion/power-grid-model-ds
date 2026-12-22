# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Manage graph selections retained for comparison."""

from typing import TypedDict

_SUPPORTED_MEASUREMENTS = {
    ("sym_voltage_sensor", "u_measured"),
    ("sym_power_sensor", "p_measured"),
    ("sym_power_sensor", "q_measured"),
    ("sym_current_sensor", "i_measured"),
    ("sym_current_sensor", "i_angle_measured"),
}


class GraphSelection(TypedDict):
    """Identity of a selected component attribute."""

    group: str
    id: int
    column: str


def add_graph_selection(
    selections: list[GraphSelection],
    selection: GraphSelection,
) -> list[GraphSelection]:
    """Add a selection without duplicating an existing graph."""
    if selection in selections:
        return selections.copy()

    return [*selections, selection.copy()]


def remove_graph_selection(
    selections: list[GraphSelection],
    selection: GraphSelection,
) -> list[GraphSelection]:
    """Remove one selected graph while retaining the others."""
    return [item for item in selections if item != selection]


def clear_graph_selections() -> list[GraphSelection]:
    """Remove all retained graph selections."""
    return []


def measurement_key(selection):
    """Use a stable key that distinguishes voltage, active and reactive power."""
    if not isinstance(selection, dict):
        return None
    group, column, sensor_id = (selection.get(k) for k in ("group", "column", "id"))
    if (group, column) not in _SUPPORTED_MEASUREMENTS or isinstance(sensor_id, bool):
        return None
    try:
        return f"{group}|{int(sensor_id)}|{column}"
    except (TypeError, ValueError, OverflowError):
        return None
