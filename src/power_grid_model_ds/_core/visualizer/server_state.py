# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Server-side application state for the visualizer.

The grid and batch datasets are initialized before the Dash server starts.
The inspected visualizer callbacks read these objects without modifying
them in place.

State is stored at module scope and is not isolated between user sessions.
The application is intended for single-user use.
"""

from dataclasses import dataclass

import numpy as np
from power_grid_model import ComponentType, DatasetType, power_grid_meta_data
from power_grid_model._core.errors import PowerGridError
from power_grid_model.data_types import DenseBatchArray
from power_grid_model.utils import (
    get_dataset_batch_size,
    get_dataset_type,
    is_columnar,
)

from power_grid_model_ds._core.model.grids.base import Grid


@dataclass
class _AppState:
    """Container for application-level state."""

    grid: Grid | None = None
    update_data: dict[ComponentType, DenseBatchArray] | None = None
    output_data: dict[ComponentType, DenseBatchArray] | None = None
    timestamps: tuple[str, ...] | None = None


_state = _AppState()

_UPDATE_DATA = "update_data"
_OUTPUT_DATA = "output_data"

_ALLOWED_DATASET_TYPES = {
    _UPDATE_DATA: frozenset({DatasetType.update}),
    _OUTPUT_DATA: frozenset(
        {
            DatasetType.sym_output,
            DatasetType.asym_output,
            DatasetType.sc_output,
        }
    ),
}


def _validate_component_arrays(dataset: dict[ComponentType, DenseBatchArray], name: str) -> None:
    """Validate the shape and required fields of dense component arrays."""
    for component, data in dataset.items():
        if is_columnar(data):
            raise NotImplementedError(f"{name}: columnar data is not supported for {component}")

        if not isinstance(data, np.ndarray) or data.ndim not in (1, 2):
            raise ValueError(f"{name}: {component} must be a 1D or 2D structured array")

        if data.dtype.names is None or "id" not in data.dtype.names:
            raise NotImplementedError(f"{name}: {component} requires an 'id' field")


def _get_dataset_type(dataset: dict[ComponentType, DenseBatchArray], name: str) -> DatasetType:
    """Resolve and validate the PGM dataset type."""
    try:
        dataset_type = get_dataset_type(dataset)
    except (PowerGridError, ValueError, TypeError) as exc:
        raise ValueError(f"{name}: invalid or ambiguous PGM dataset schema") from exc

    if dataset_type not in _ALLOWED_DATASET_TYPES[name]:
        raise ValueError(f"{name}: unsupported dataset type {dataset_type}")

    return dataset_type


def _validate_component_dtypes(
    dataset: dict[ComponentType, DenseBatchArray], dataset_type: DatasetType, name: str
) -> None:
    """Validate component dtypes against PGM metadata."""
    for component, data in dataset.items():
        try:
            expected_dtype = power_grid_meta_data[dataset_type][component].dtype
        except KeyError as exc:
            raise ValueError(f"{name}: unsupported component {component} for {dataset_type}") from exc

        if data.dtype != expected_dtype:
            raise ValueError(f"{name}: {component} dtype does not match {dataset_type} metadata")


def _get_dataset_scenario_count(dataset: dict[ComponentType, DenseBatchArray], name: str) -> int:
    """Return the dataset scenario count or raise a validation error."""
    try:
        return get_dataset_batch_size(dataset)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name}: inconsistent or invalid dataset dimensions") from exc


def _validate_dataset(dataset: dict[ComponentType, DenseBatchArray] | None, name: str) -> int | None:
    """Validate dense PGM arrays and return their scenario count."""
    if not dataset:
        return None

    _validate_component_arrays(dataset, name)
    dataset_type = _get_dataset_type(dataset, name)
    _validate_component_dtypes(dataset, dataset_type, name)
    return _get_dataset_scenario_count(dataset, name)


def _validate_update_component_ids(
    component: ComponentType,
    ids: np.ndarray,
    grid_ids: np.ndarray,
    scenario_index: int,
) -> None:
    """Validate IDs for an update component at one scenario."""
    if len(np.unique(ids)) != len(ids):
        raise ValueError(f"{_UPDATE_DATA}: duplicate IDs for {component} at scenario {scenario_index}")

    if not np.all(np.isin(ids, grid_ids)):
        raise ValueError(
            f"{_UPDATE_DATA}: IDs must be a subset of grid IDs for {component} at scenario {scenario_index}"
        )


def _validate_output_component_ids(
    component: ComponentType,
    ids: np.ndarray,
    grid_ids: np.ndarray,
    scenario_index: int,
) -> None:
    """Validate IDs for an output component at one scenario."""
    if len(ids) != len(grid_ids) or not np.array_equal(np.sort(ids), np.sort(grid_ids)):
        raise ValueError(f"{_OUTPUT_DATA}: IDs must match grid IDs for {component} at scenario {scenario_index}")


def _validate_component_ids(grid: Grid, dataset: dict[ComponentType, DenseBatchArray] | None, name: str) -> None:
    """Validate update subsets or complete output component IDs."""
    if not dataset:
        return

    validators = {
        _UPDATE_DATA: _validate_update_component_ids,
        _OUTPUT_DATA: _validate_output_component_ids,
    }
    validator = validators[name]

    for component, data in dataset.items():
        grid_ids = getattr(grid, component.value).id
        scenario_ids = (data["id"],) if data.ndim == 1 else data["id"]

        for scenario_index, ids in enumerate(scenario_ids):
            validator(component, ids, grid_ids, scenario_index)


def _validate_datasets(
    grid: Grid,
    update_data: dict[ComponentType, DenseBatchArray] | None,
    output_data: dict[ComponentType, DenseBatchArray] | None,
) -> int | None:
    """Validate dataset schemas, scenario counts and component IDs."""
    update_count = _validate_dataset(update_data, _UPDATE_DATA)
    output_count = _validate_dataset(output_data, _OUTPUT_DATA)

    if update_count is not None and output_count is not None and update_count != output_count:
        raise ValueError("Update and output datasets must have the same scenario count")

    _validate_component_ids(grid, update_data, _UPDATE_DATA)
    _validate_component_ids(grid, output_data, _OUTPUT_DATA)

    return update_count if update_count is not None else output_count


def set_app_state(
    grid: Grid,
    update_data: dict[ComponentType, DenseBatchArray] | None = None,
    output_data: dict[ComponentType, DenseBatchArray] | None = None,
    *,
    timestamps: tuple[str, ...] | None = None,
) -> None:
    """Validate inputs before replacing application state."""
    scenario_count = _validate_datasets(grid, update_data, output_data)

    if timestamps is not None and scenario_count is not None and len(timestamps) != scenario_count:
        raise ValueError("Timestamp count must match the dataset scenario count")

    _state.grid = grid
    _state.update_data = update_data
    _state.output_data = output_data
    _state.timestamps = timestamps


def get_grid() -> Grid:
    """Get the grid, raising if it has not been initialized."""
    if _state.grid is None:
        raise RuntimeError(
            "Grid state not initialized. This should not happen during normal operation. Please report this as a bug."
        )
    return _state.grid


def get_update_data() -> dict[ComponentType, DenseBatchArray] | None:
    """Get the shared update data."""
    return _state.update_data


def get_output_data() -> dict[ComponentType, DenseBatchArray] | None:
    """Get the shared output data."""
    return _state.output_data


def get_timestamps() -> tuple[str, ...] | None:
    """Return the supplied timestamps, if available."""
    return _state.timestamps
