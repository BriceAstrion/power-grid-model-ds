# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Prepare independent inspector records with scenario inputs and outputs."""

from typing import Any

from power_grid_model import ComponentType
from power_grid_model.data_types import BatchDataset

from power_grid_model_ds._core.visualizer.scenario_selection import (
    get_component_state,
    get_effective_component_state,
    get_scenario_count,
    is_valid_scenario_index,
)
from power_grid_model_ds.arrays import IdArray

OUTPUT_PREFIX = "output__"


def base_rows(array_data: IdArray) -> list[dict[str, Any]]:
    """Return independent Python values for the existing attribute inspector."""
    rows = []
    for entry in array_data:
        row = {}
        for attribute in array_data.columns:
            value = entry[attribute]
            row[attribute] = value.item() if value.ndim == 1 else value.tolist().pop()
        rows.append(row)
    return rows


def scenario_rows(
    array_data: IdArray,
    group: str,
    scenario_index: int | None,
    update_data: BatchDataset | None,
    output_data: BatchDataset | None,
) -> list[dict[str, Any]]:
    """Overlay scenario inputs and append outputs to existing inspector records."""
    rows = base_rows(array_data)
    count = get_scenario_count(update_data, output_data)
    if scenario_index is None or not is_valid_scenario_index(scenario_index, count):
        return rows
    component_type = ComponentType(group)
    for index, row in enumerate(rows):
        component_id = int(row["id"])
        effective = get_effective_component_state(row, update_data, component_type, component_id, scenario_index)
        if output_data is not None:
            output = get_component_state(output_data, component_type, component_id, scenario_index)
            if output:
                effective.update({f"{OUTPUT_PREFIX}{key}": value for key, value in output.items() if key != "id"})
        rows[index] = effective
    return rows
