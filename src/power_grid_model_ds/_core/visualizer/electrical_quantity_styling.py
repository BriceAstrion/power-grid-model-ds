# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Map electrical quantity results to Cytoscape element data."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from power_grid_model_ds._core.visualizer.feeder_colors import FEEDER_CLASS

SENSOR_GROUPS = frozenset(
    {
        "sym_voltage_sensor",
        "asym_voltage_sensor",
        "sym_power_sensor",
        "asym_power_sensor",
        "sym_current_sensor",
        "asym_current_sensor",
    }
)

MISSING_COLOR = "#9CA3AF"
ELECTRICAL_HEATMAP_CLASS = "electrical-heatmap"
TERMINAL_CLASSES = {"from": "terminal-from", "to": "terminal-to"}
HEATMAP_CLASSES = {ELECTRICAL_HEATMAP_CLASS, *TERMINAL_CLASSES.values()}

# Continuous rainbow-style scale: purple -> blue -> cyan -> green -> yellow -> orange -> red.
RAINBOW_STOPS = (
    (106, 13, 173),
    (83, 49, 201),
    (49, 81, 212),
    (16, 123, 224),
    (0, 164, 221),
    (0, 187, 200),
    (0, 194, 172),
    (8, 196, 151),
    (22, 198, 133),
    (91, 202, 81),
    (166, 214, 45),
    (222, 222, 32),
    (255, 207, 27),
    (255, 162, 19),
    (255, 104, 24),
    (248, 54, 25),
    (220, 38, 38),
)

LOW_COLOR = RAINBOW_STOPS[0]
HIGH_COLOR = RAINBOW_STOPS[-1]


# Equal steps on either side of zero keep opposite signs comparable.
SIGNED_STOPS = (
    (145, 0, 25),
    (187, 24, 43),
    (226, 66, 34),
    (249, 126, 35),
    (255, 203, 147),
    (255, 255, 255),
    (165, 226, 182),
    (87, 190, 130),
    (31, 154, 91),
    (0, 120, 67),
    (0, 89, 49),
)


POWER_ATTRIBUTES = frozenset(
    f"{quantity}{suffix}" for quantity in ("p", "q") for suffix in ("", "_from", "_to", "_1", "_2", "_3")
)


def supports_signed_scale(quantity: str | None) -> bool:
    """Offer sign-aware colouring only for power and residuals."""
    return bool(quantity and (quantity in POWER_ATTRIBUTES or quantity.endswith("_residual")))


def colour_scale(quantity, minimum, maximum, mode):
    """Use the same bounds and colours on the network and in its legend."""
    if mode == "signed" and supports_signed_scale(quantity):
        limit = max(abs(minimum), abs(maximum))
        return -limit, limit, SIGNED_STOPS
    return minimum, maximum, RAINBOW_STOPS


def _interpolate_color(value: float, minimum: float, maximum: float, stops=RAINBOW_STOPS) -> str:
    """Interpolate a colour over the selected value range."""
    fraction = 0.5 if minimum == maximum else (value - minimum) / (maximum - minimum)
    fraction = max(0.0, min(1.0, fraction))

    position = fraction * (len(stops) - 1)
    lower_index = min(int(position), len(stops) - 2)
    local_fraction = position - lower_index

    low = stops[lower_index]
    high = stops[lower_index + 1]

    channels = [round(a + (b - a) * local_fraction) for a, b in zip(low, high, strict=True)]

    # Very small non-zero residuals can round to white in 8-bit RGB.
    if stops is SIGNED_STOPS and value and channels == [255, 255, 255]:
        return "#FFF1EF" if value < 0 else "#EDFFF2"
    return f"#{channels[0]:02X}{channels[1]:02X}{channels[2]:02X}"


def _remove_electrical_styling(element: dict[str, Any]) -> None:
    """Remove electrical data and its styling class from an element."""
    data = element.get("data", {})

    for side in ("from", "to"):
        data.pop(f"{side}_color", None)
        data.pop(f"{side}_reading", None)
    data.pop("electrical_value", None)
    data.pop("electrical_color", None)

    classes = element.get("classes", "").split()

    if HEATMAP_CLASSES.intersection(classes):
        element["classes"] = " ".join(style_class for style_class in classes if style_class not in HEATMAP_CLASSES)


def _enable_electrical_styling(element: dict[str, Any]) -> None:
    """Activate electrical colouring while preserving component classes."""
    classes = element.get("classes", "").split()

    if ELECTRICAL_HEATMAP_CLASS not in classes:
        classes.append(ELECTRICAL_HEATMAP_CLASS)

    element["classes"] = " ".join(classes)


def _terminal_readings(data, group, values):
    """Select a residual per instrumented end, preserving the sensor ID and sign."""
    sensors = data["associated_ids"].get(group, [])
    for side, ids in data["power_terminals"].items():
        candidates = set(ids).intersection(sensors)
        if candidates:
            valid = candidates.intersection(values)
            sensor = max(valid, key=lambda key: (abs(values[key]), -key)) if valid else min(candidates)
            yield side, sensor, values.get(sensor)


def _collect_terminals(element, group, matched_elements, terminals, values):
    """Count unavailable instrumented terminals separately."""
    data = element["data"]
    missing_count = 0
    for side, sensor, value in _terminal_readings(data, group, values):
        # Cytoscape may retain old data keys when Dash replaces the element.
        element["classes"] = f"{element.get('classes', '')} {TERMINAL_CLASSES[side]}".strip()
        reading = {"sensor": sensor, "electrical_color": MISSING_COLOR}
        data[f"{side}_reading"] = reading
        terminals.append((data, side, reading))
        if value is None:
            missing_count += 1
        else:
            matched_elements.append((reading, value))
    return missing_count


def _remove_feeder_styling(element: dict[str, Any]) -> None:
    """Remove the feeder class while preserving other element classes."""
    if "feeder_color" in element.get("data", {}):
        element["classes"] = " ".join(c for c in element["classes"].split() if c != FEEDER_CLASS)


def _associated_component_ids(data: dict[str, Any], component_group: str) -> list[Any] | None:
    """Get eligible associated IDs, or indicate that the element does not match."""
    associated_ids = data.get("associated_ids", {}).get(component_group, [])
    if component_group in SENSOR_GROUPS:
        excluded = data.get("selection_only_sensors", [])
        eligible = [component_id for component_id in associated_ids if component_id not in excluded]
        return eligible or None
    return associated_ids if data.get("group") == component_group else None


def _prepare_electrical_element(
    element: dict[str, Any],
    component_group: str,
    values: Mapping[int, float],
    matched_elements: list[tuple[dict[str, Any], float]],
    terminals: list[tuple[dict[str, Any], str, dict[str, Any]]],
) -> int:
    """Apply electrical state to one element and return its missing-result count."""
    _remove_electrical_styling(element)
    _remove_feeder_styling(element)

    data = element.get("data", {})
    if component_group.endswith("power_sensor") and data.get("power_terminals"):
        return _collect_terminals(element, component_group, matched_elements, terminals, values)

    associated_ids = _associated_component_ids(data, component_group)
    if associated_ids is None:
        return 0

    matching_ids = [component_id for component_id in associated_ids if component_id in values]
    if component_group not in SENSOR_GROUPS and len(matching_ids) > 1:
        raise ValueError("A visual element maps to multiple electrical values.")

    _enable_electrical_styling(element)
    if not matching_ids:
        data["electrical_color"] = MISSING_COLOR
        return 1

    selected_id = max(matching_ids, key=lambda component_id: (abs(values[component_id]), -component_id))
    matched_elements.append((data, values[selected_id]))
    return 0


def apply_electrical_colors(
    elements: Sequence[dict[str, Any]],
    component_group: str,
    values: Mapping[int, float],
    quantity: str = "",
    *,
    mode: str = "absolute",
) -> tuple[list[dict[str, Any]], dict[str, float | int | None]]:
    """Add electrical display data to matching Cytoscape elements.

    The original elements are not modified. Missing results receive a
    neutral colour. Previous electrical styling is removed. Sensor values
    use existing associations; the largest absolute residual retains its sign.
    Equal magnitudes are resolved by the lowest sensor ID.
    """
    updated_elements = deepcopy(list(elements))
    matched_elements: list[tuple[dict[str, Any], float]] = []
    missing_count = 0

    terminals: list[tuple[dict[str, Any], str, dict[str, Any]]] = []

    for element in updated_elements:
        missing_count += _prepare_electrical_element(element, component_group, values, matched_elements, terminals)

    bounds = _colour_range(matched_elements, quantity, mode)
    _set_terminal_colors(terminals)

    return updated_elements, {
        "minimum": bounds[0],
        "maximum": bounds[1],
        "missing_count": missing_count,
    }


def clear_electrical_colors(
    elements: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Restore default component styling without modifying source elements."""
    updated_elements = deepcopy(list(elements))

    for element in updated_elements:
        _remove_electrical_styling(element)
        if "feeder_color" in element.get("data", {}) and FEEDER_CLASS not in element["classes"].split():
            element["classes"] += " " + FEEDER_CLASS

    return updated_elements


def _colour_range(matched_elements, quantity, mode):
    """Use one colour scale for component and terminal results."""
    # Compute magnitudes before taking extrema. The smallest magnitude can be an interior reading.
    absolute = mode == "absolute" and supports_signed_scale(quantity)
    mapped = [abs(value) if absolute else value for _, value in matched_elements]
    minimum = min(mapped, default=None)
    maximum = max(mapped, default=None)
    if minimum is not None and maximum is not None:
        lower, upper, stops = colour_scale(quantity, minimum, maximum, mode)
        for (data, original), mapped_value in zip(matched_elements, mapped, strict=True):
            data["electrical_value"] = original
            data["electrical_color"] = _interpolate_color(mapped_value, lower, upper, stops)
    return minimum, maximum


def _set_terminal_colors(terminals):
    """Store each terminal colour on the edge for the network renderer."""
    for data, side, reading in terminals:
        data[f"{side}_color"] = reading.pop("electrical_color")
