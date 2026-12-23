# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0
"""Send one ID-indexed snapshot per scenario. Pointer events stay in the browser."""

import math

import numpy as np
from dash import Input, Output, callback, clientside_callback
from power_grid_model import ComponentType
from power_grid_model.utils import get_dataset_scenario

from power_grid_model_ds._core.model.constants import EMPTY_ID
from power_grid_model_ds._core.visualizer import server_state
from power_grid_model_ds._core.visualizer.electrical_quantity_legend import UNIT_FACTORS
from power_grid_model_ds._core.visualizer.scenario_selection import get_scenario_count, is_valid_scenario_index

GROUPS = ("node", "line", "asym_line", "generic_branch", "link", "transformer")


def _records(batch, group):
    rows = batch.get(ComponentType(group))
    if rows is None:
        return {}
    return {int(row["id"]): row for row in np.atleast_1d(rows)}


def _reading(record, name):
    if record is None or name not in record.dtype.names:
        return None
    value = record[name]
    if np.ndim(value):
        return [_scalar(x) for x in value]
    return _scalar(value)


def _scalar(value):
    return float(value) if math.isfinite(value) else None


def _terminal(array, index, update, end):
    status = _reading(update, end + "_status")
    if status not in (0, 1):
        status = int(getattr(array, end + "_status")[index])
    return [int(getattr(array, end + "_node")[index]), status if status in (0, 1) else None]


def _group_snapshot(array, group, updates, outputs):
    items = {}
    for index, key in enumerate(array.id):
        feeder = int(array.feeder_branch_id[index])
        item = {"group": group, "feeder": None if feeder == EMPTY_ID else feeder}
        output = outputs.get(int(key))
        if group == "node":
            item.update(u=_reading(output, "u"), pu=_reading(output, "u_pu"), energized=_reading(output, "energized"))
        else:
            for end in ("from", "to"):
                item[end] = _terminal(array, index, updates.get(int(key)), end)
                for kind in ("p", "q"):
                    name = f"{kind}_{end}"
                    item[name] = _reading(output, name)
        items[str(key)] = item
    return items


def _requested_index(index, number, quantity):
    if index is not None or not quantity or quantity == "none":
        return index
    if isinstance(number, bool) or not isinstance(number, (int, float)) or not float(number).is_integer():
        return None
    return int(number) - 1


@callback(
    Output("network-hover-data", "data"),
    Input("scenario-selector", "value", allow_optional=True),
    Input("electrical-scenario-input", "value", allow_optional=True),
    Input("electrical-quantity-dropdown", "value", allow_optional=True),
)
def snapshot(index, number, quantity):
    """Use Network state first, otherwise use an active heatmap's one-based number."""
    grid = server_state.get_grid()
    inputs, results = server_state.get_update_data(), server_state.get_output_data()
    requested = _requested_index(index, number, quantity)
    count = get_scenario_count(inputs, results)
    selected = requested if is_valid_scenario_index(requested, count) else None
    updates = get_dataset_scenario(inputs, selected) if inputs and selected is not None else {}
    outputs = get_dataset_scenario(results, selected) if results and selected is not None else {}
    items = {}
    for group in GROUPS:
        array = getattr(grid, group)
        if len(array):
            items.update(_group_snapshot(array, group, _records(updates, group), _records(outputs, group)))
    return {
        "items": items,
        "index": selected,
        "request": [index, number, quantity],
        "count": count,
        "hasResults": results is not None,
        "factors": {unit: UNIT_FACTORS[unit] for unit in ("W", "V", "p.u.")},
    }


clientside_callback(
    """function(data,unit,index,number,quantity) {
        const current = data && JSON.stringify(data.request) === JSON.stringify([index,number,quantity]);
        window.pgmHoverUpdate(current ? data : null, unit);
        return window.dash_clientside.no_update;
    }""",
    Output("network-hover-sync", "children"),
    Input("network-hover-data", "data"),
    Input("electrical-unit", "value", allow_optional=True),
    Input("scenario-selector", "value", allow_optional=True),
    Input("electrical-scenario-input", "value", allow_optional=True),
    Input("electrical-quantity-dropdown", "value", allow_optional=True),
)
