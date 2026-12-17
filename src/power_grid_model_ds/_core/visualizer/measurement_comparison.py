# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Prepare symmetric voltage measurement comparisons."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from power_grid_model import ComponentType, MeasuredTerminalType
from power_grid_model.data_types import BatchDataset

from power_grid_model_ds import Grid
from power_grid_model_ds._core.visualizer.grid_utils import get_attr_data_from_dataset

DENSE_BATCH_NDIM = 2


@dataclass(frozen=True)
class VoltageComparison:
    """Measured and calculated voltages aligned by scenario."""

    scenario_indices: NDArray[np.intp]
    measured: NDArray[np.float64]
    estimated: NDArray[np.float64]
    sigma: NDArray[np.float64]


def _require_dense_ids(dataset: BatchDataset, component: ComponentType) -> NDArray:
    """Return a dense component array with explicit IDs."""
    component_data = dataset[component]

    if not isinstance(component_data, np.ndarray) or component_data.ndim != DENSE_BATCH_NDIM:
        raise NotImplementedError(
            "Voltage comparison currently supports only dense batch arrays. "
            "Sparse and columnar batch data are not implemented."
        )

    if component_data.dtype.names is None or "id" not in component_data.dtype.names:
        raise NotImplementedError(
            "Voltage comparison requires an explicit 'id' field. "
            "Batch data without explicit component IDs are not implemented."
        )

    return component_data


def _get_estimated_voltages(output_data: BatchDataset, node_id: int, field: str = "u") -> NDArray[np.float64]:
    """Return calculated node voltages, preserving missing scenarios as NaN."""
    node_output = _require_dense_ids(output_data, ComponentType.node)
    if node_output.dtype.names is None or field not in node_output.dtype.names:
        raise ValueError(f"Node output must contain a '{field}' field")

    scenario_indices, voltages = get_attr_data_from_dataset(output_data, ComponentType.node, field, node_id)
    if len(np.unique(scenario_indices)) != len(scenario_indices):
        raise ValueError(f"Duplicate node ID {node_id} in output")

    estimated = np.full(node_output.shape[0], np.nan, dtype=np.float64)
    estimated[scenario_indices] = voltages
    return estimated


def _apply_sensor_updates(
    update_data: BatchDataset | None,
    scenario_count: int,
    sensor_id: int,
    **fields: NDArray[np.float64],
) -> None:
    """Apply specified sensor updates at their original scenario positions."""
    if update_data is None or ComponentType.sym_voltage_sensor not in update_data:
        return

    sensor_updates = _require_dense_ids(update_data, ComponentType.sym_voltage_sensor)
    if sensor_updates.shape[0] != scenario_count:
        raise ValueError("Sensor updates must match the output scenario count")

    sensor_fields = sensor_updates.dtype.names
    if sensor_fields is None:
        raise NotImplementedError("Sensor updates require named fields")

    for attribute, target in fields.items():
        if attribute not in sensor_fields:
            continue

        scenario_indices, values = get_attr_data_from_dataset(
            update_data, ComponentType.sym_voltage_sensor, attribute, sensor_id
        )
        if len(np.unique(scenario_indices)) != len(scenario_indices):
            raise ValueError(f"Duplicate sensor ID {sensor_id} in updates")

        specified = ~np.isnan(values)
        target[scenario_indices[specified]] = values[specified]


def get_symmetric_voltage_comparison(
    grid: Grid,
    update_data: BatchDataset | None,
    output_data: BatchDataset | None,
    sensor_id: int,
) -> VoltageComparison | None:
    """Compare base or updated sensor values with calculated node voltages.

    Scenario positions are preserved, and unspecified floating-point sensor
    updates retain the base-grid values. Only dense batch arrays with explicit
    IDs are currently supported.
    """
    sensors = grid.sym_voltage_sensor
    sensor_matches = np.flatnonzero(sensors.id == sensor_id)

    if sensor_matches.size == 0:
        raise ValueError(f"Voltage sensor with ID {sensor_id} was not found")
    if sensor_matches.size != 1:
        raise ValueError(f"Expected exactly one voltage sensor with ID {sensor_id}")

    sensor_index = int(sensor_matches[0])
    node_id = int(sensors.measured_object[sensor_index])

    if output_data is None or ComponentType.node not in output_data:
        return None

    estimated = _get_estimated_voltages(output_data, node_id)
    scenario_count = len(estimated)
    scenario_indices = np.arange(scenario_count, dtype=np.intp)

    measured = np.full(scenario_count, float(sensors.u_measured[sensor_index]), dtype=np.float64)
    sigma = np.full(scenario_count, float(sensors.u_sigma[sensor_index]), dtype=np.float64)
    _apply_sensor_updates(update_data, scenario_count, sensor_id, u_measured=measured, u_sigma=sigma)

    return VoltageComparison(
        scenario_indices=scenario_indices,
        measured=measured,
        estimated=estimated,
        sigma=sigma,
    )


def wrapped_angle_difference(measured: np.ndarray, estimated: np.ndarray) -> np.ndarray:
    """Return measured minus estimated in radians, wrapped to (-pi, pi]."""
    measured = np.asarray(measured, dtype=np.float64)
    estimated = np.asarray(estimated, dtype=np.float64)
    if measured.shape != estimated.shape:
        raise ValueError("Measured and estimated angles must have matching shapes")
    with np.errstate(invalid="ignore"):
        difference = (measured - estimated + np.pi) % (2 * np.pi) - np.pi
    return np.where(np.isfinite(difference) & (difference <= -np.pi), np.pi, difference)


def get_symmetric_voltage_angle_comparison(
    grid: Grid,
    update_data: BatchDataset | None,
    output_data: BatchDataset | None,
    sensor_id: int,
) -> "MeasurementComparison | None":
    """Align voltage-angle measurements with node angle results (radians).

    No angular sigma is available in the symmetric voltage sensor schema.
    """
    sensors = grid.sym_voltage_sensor
    matches = np.flatnonzero(sensors.id == sensor_id)
    if matches.size != 1:
        raise ValueError(f"Expected exactly one voltage sensor with ID {sensor_id}")
    if output_data is None or ComponentType.node not in output_data:
        return None

    node_output = output_data[ComponentType.node]
    if not isinstance(node_output, np.ndarray) or node_output.ndim != DENSE_BATCH_NDIM:
        return None
    names = node_output.dtype.names
    if names is None or not {"id", "u_angle"}.issubset(names):
        return None
    field_dtype = node_output.dtype.fields["u_angle"][0]
    if field_dtype.subdtype is not None:
        return None

    scenario_count = node_output.shape[0]
    node_id = int(sensors.measured_object[int(matches[0])])
    estimated = _get_estimated_voltages(output_data, node_id, "u_angle")
    measured = np.full(scenario_count, float(sensors.u_angle_measured[int(matches[0])]), dtype=np.float64)
    _apply_sensor_updates(update_data, scenario_count, sensor_id, u_angle_measured=measured)
    return MeasurementComparison(
        scenario_indices=np.arange(scenario_count, dtype=np.intp),
        measured=measured,
        estimated=estimated,
        sigma=None,
    )


def get_voltage_sigma_bounds(
    comparison: VoltageComparison,
    multiplier: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Return measurement-centred bounds; non-finite sigma produces NaNs."""
    if not np.isfinite(multiplier) or multiplier < 0:
        raise ValueError("Sigma multiplier must be finite and non-negative")

    sigma = np.where(np.isfinite(comparison.sigma), comparison.sigma, np.nan)
    lower = comparison.measured - multiplier * sigma
    upper = comparison.measured + multiplier * sigma
    return lower, upper


@dataclass(frozen=True)
class MeasurementComparison:
    """Measured and calculated quantities aligned by scenario."""

    scenario_indices: NDArray[np.intp]
    measured: NDArray[np.float64]
    estimated: NDArray[np.float64]
    sigma: NDArray[np.float64] | None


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


def flow_sensor_target(terminal: MeasuredTerminalType, measured_attr: str) -> tuple[tuple[ComponentType, ...], str]:
    """Share the terminal mapping between individual graphs and batch agreement."""
    candidates = _FLOW_SENSOR_TERMINAL_COMPONENT_TYPES.get(terminal)
    attributes = _FLOW_SENSOR_OUTPUT_ATTRIBUTES.get(measured_attr)
    if candidates is None or attributes is None or terminal not in attributes:
        raise ValueError(f"Unsupported terminal/attribute combination: {terminal}, {measured_attr}")
    return candidates, attributes[terminal]


def _apply_flow_updates(  # noqa: PLR0913  # pylint: disable=too-many-arguments
    update_data: BatchDataset | None,
    scenario_count: int,
    sensor_id: int,
    measured: NDArray[np.float64],
    sigma: NDArray[np.float64],
    *,
    component: ComponentType,
    measurement_attribute: str,
    sigma_attribute: str,
) -> None:
    """Apply explicitly specified sensor updates at their scenario positions."""
    if update_data is None or component not in update_data:
        return

    sensor_updates = _require_dense_ids(update_data, component)
    if sensor_updates.shape[0] != scenario_count:
        raise ValueError("Sensor updates must match the output scenario count")

    field_names = sensor_updates.dtype.names
    if field_names is None:
        raise ValueError("Sensor updates require structured component data")

    for attribute, target in ((measurement_attribute, measured), (sigma_attribute, sigma)):
        if attribute not in field_names:
            continue
        scenario_indices, values = get_attr_data_from_dataset(update_data, component, attribute, sensor_id)
        if len(np.unique(scenario_indices)) != len(scenario_indices):
            raise ValueError(f"Duplicate sensor ID {sensor_id} in updates")
        specified = ~np.isnan(values)
        target[scenario_indices[specified]] = values[specified]


def _get_estimated_series(
    output_data: BatchDataset, component: ComponentType, attribute: str, object_id: int
) -> NDArray[np.float64]:
    """Extract an estimated scalar quantity, retaining missing scenarios as NaN."""
    if component not in output_data:
        raise ValueError(f"{component.value} output is required for comparison")

    data = _require_dense_ids(output_data, component)
    field_names = data.dtype.names
    fields = data.dtype.fields
    if field_names is None or fields is None or attribute not in field_names:
        raise ValueError(f"{component.value} output requires scalar '{attribute}'")

    field_dtype = next((dtype for name, dtype in fields.items() if name == attribute), None)
    if field_dtype is None or field_dtype[0].subdtype is not None:
        raise ValueError(f"{component.value} output requires scalar '{attribute}'")

    indices, values = get_attr_data_from_dataset(output_data, component, attribute, object_id)
    if len(np.unique(indices)) != len(indices):
        raise ValueError(f"Duplicate {component.value} ID {object_id} in output")

    estimated = np.full(data.shape[0], np.nan, dtype=np.float64)
    estimated[indices] = values

    return estimated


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


def _fill_shared_sigma(grid, updates, index, sigma, field):
    """PGM splits apparent-power variance equally when neither component sigma is supplied."""
    sensors = grid.sym_power_sensor
    if not hasattr(sensors, "power_sigma"):
        return
    other = "q_sigma" if field == "p_measured" else "p_sigma"
    partner = np.full(len(sigma), float(getattr(sensors, other)[index]))
    shared = np.full(len(sigma), float(sensors.power_sigma[index]))
    _apply_flow_updates(
        updates,
        len(sigma),
        int(sensors.id[index]),
        partner,
        shared,
        component=ComponentType.sym_power_sensor,
        measurement_attribute=other,
        sigma_attribute="power_sigma",
    )
    fallback = np.isnan(sigma) & np.isnan(partner) & np.isfinite(shared) & (shared > 0)
    sigma[fallback] = shared[fallback] / np.sqrt(2.0)


def get_symmetric_current_comparison(
    grid: Grid, update_data: BatchDataset | None, output_data: BatchDataset, sensor_id: int, measurement_attribute: str
) -> MeasurementComparison:
    """Use PGM's signed sensor residual so current angles stay in the sensor's reference frame."""
    component = ComponentType.sym_current_sensor
    prefix = measurement_attribute.removesuffix("_measured")
    if prefix not in ("i", "i_angle"):
        raise ValueError("Unsupported current measurement")
    sensors = grid.sym_current_sensor
    (index,) = np.flatnonzero(sensors.id == sensor_id)
    residual = _get_estimated_series(output_data, component, f"{prefix}_residual", sensor_id)
    count = len(residual)
    measured = np.full(count, float(getattr(sensors, measurement_attribute)[index]))
    sigma = np.full(count, float(getattr(sensors, f"{prefix}_sigma")[index]))
    _apply_flow_updates(
        update_data,
        count,
        sensor_id,
        measured,
        sigma,
        component=component,
        measurement_attribute=measurement_attribute,
        sigma_attribute=f"{prefix}_sigma",
    )
    indices, energized = get_attr_data_from_dataset(output_data, component, "energized", sensor_id)
    residual[indices[energized != 1]] = np.nan
    if np.any(sigma < 0):
        raise ValueError("Sigma values must be non-negative")
    return MeasurementComparison(
        np.arange(count), measured, measured - residual, sigma if np.isfinite(sigma).any() else None
    )


def get_symmetric_power_comparison(
    grid: Grid, update_data: BatchDataset | None, output_data: BatchDataset, sensor_id: int, measurement_attribute: str
) -> MeasurementComparison:
    """Compare a power measurement with its own terminal's scalar estimate."""
    if measurement_attribute not in ("p_measured", "q_measured"):
        raise ValueError(f"Unsupported power measurement: {measurement_attribute}")

    sensors = grid.sym_power_sensor
    matches = np.flatnonzero(sensors.id == sensor_id)
    if matches.size != 1:
        raise ValueError(f"Expected exactly one power sensor with ID {sensor_id}")
    index = int(matches[0])
    component, field = sensor_terminal(grid, sensors, index, measurement_attribute)
    sigma_attribute = f"{measurement_attribute[0]}_sigma"
    estimated = _get_estimated_series(output_data, component, field, int(sensors.measured_object[index]))
    count = len(estimated)
    measured = np.full(count, float(getattr(sensors, measurement_attribute)[index]), dtype=np.float64)
    sigma = np.full(count, float(getattr(sensors, sigma_attribute)[index]), dtype=np.float64)
    _apply_flow_updates(
        update_data,
        count,
        sensor_id,
        measured,
        sigma,
        component=ComponentType.sym_power_sensor,
        measurement_attribute=measurement_attribute,
        sigma_attribute=sigma_attribute,
    )
    if np.any(np.isfinite(sigma) & (sigma < 0)):
        raise ValueError("Sigma values must be non-negative")

    if np.isnan(sigma).any():
        _fill_shared_sigma(grid, update_data, index, sigma, measurement_attribute)
    # Missing sigma means no uncertainty bands, but comparison lines remain.
    return MeasurementComparison(
        scenario_indices=np.arange(count, dtype=np.intp),
        measured=measured,
        estimated=estimated,
        sigma=sigma if np.isfinite(sigma).any() else None,
    )
