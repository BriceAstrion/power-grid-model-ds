# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Timestamp mapping and component-state extraction for batch results."""

from collections.abc import Mapping, Sequence

from power_grid_model import ComponentType
from power_grid_model.data_types import DenseBatchArray

from power_grid_model_ds._core.visualizer.scenario_selection import (
    component_position,
    is_valid_scenario_index,
    parse_timestamps,
    validate_timestamp_count,
)

BatchData = Mapping[ComponentType, DenseBatchArray]

BATCH_DIMENSIONS = 2


def _get_scenario_count(datasets: tuple[BatchData | None, ...]) -> int:
    """Determine the common scenario count across supplied batch datasets."""
    scenario_counts = set()

    for dataset in datasets:
        if dataset is None:
            continue

        for array in dataset.values():
            if array.ndim != BATCH_DIMENSIONS:
                raise ValueError("Timestamp selection requires two-dimensional batch arrays")

            scenario_counts.add(array.shape[0])

    if not scenario_counts:
        raise ValueError("Timestamp selection requires batch data")

    if len(scenario_counts) != 1:
        raise ValueError("Batch datasets have inconsistent scenario counts")

    return scenario_counts.pop()


def validate_timestamps(
    timestamps: Sequence[str],
    *datasets: BatchData | None,
) -> tuple[str, ...]:
    """Validate timezone-aware timestamps against batch scenario counts."""
    return validate_timestamp_count(parse_timestamps(timestamps), _get_scenario_count(datasets))


def get_component_state(
    dataset: BatchData,
    component_type: ComponentType,
    component_id: int,
    scenario_index: int,
) -> dict[str, object] | None:
    """Return a component's available fields in one batch scenario.

    Component IDs are matched within the selected scenario because component
    ordering may differ between scenarios. Missing components return None.
    """
    if component_type not in dataset:
        return None

    array = dataset[component_type]

    if array.ndim != BATCH_DIMENSIONS:
        raise ValueError("Component-state inspection requires batch data")

    if not is_valid_scenario_index(scenario_index, array.shape[0]):
        raise IndexError("Scenario index is outside the available batch range")

    scenario = array[scenario_index]
    index = component_position(scenario["id"], component_id, scenario_index)
    if index is None:
        return None
    record = scenario[index]

    return {field: record[field].tolist() for field in record.dtype.names or ()}
