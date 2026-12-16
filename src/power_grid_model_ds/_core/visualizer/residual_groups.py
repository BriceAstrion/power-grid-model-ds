# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Compare retained residuals without changing the saved measurements."""

from collections import defaultdict

import numpy as np
from dash import Input, Output, State, callback, dcc, html

QUANTITIES = {"u_measured": "Voltage magnitude", "p_measured": "Active power", "q_measured": "Reactive power"}
_COLORS = ("#0055a4", "#b43b00", "#007455", "#783da5", "#a21859", "#435563")
_DASHES = ("solid", "dash", "dot", "dashdot", "longdash")


def measurement_node(grid, group, sensor_id):
    """Resolve voltage sensors directly and power sensors via the source terminal."""
    sensors = getattr(grid, group)
    indices = np.flatnonzero(sensors.id == sensor_id)
    if len(indices) != 1:
        return None
    target = int(sensors.measured_object[indices[0]])
    if group == "sym_voltage_sensor":
        return target
    sources = grid.source
    matches = np.flatnonzero(sources.id == target)
    return int(sources.node[matches[0]]) if len(matches) == 1 else None


def eligible_groups(entries):
    """Require two distinct nodes on the same scenario axis for each quantity."""
    groups = defaultdict(list)
    for item in entries or []:
        diagnostic = item.get("diagnostic")
        if not isinstance(diagnostic, dict) or not diagnostic.get("data"):
            continue
        meta = diagnostic.get("layout", {}).get("meta") or {}
        quantity = meta.get("retention_attribute")
        node = meta.get("node_id")
        sensor = meta.get("retention_sensor_id")
        axis = ((item.get("comparison") or {}).get("layout", {}).get("meta") or {}).get("scenario_indices")
        if (
            quantity in QUANTITIES
            and isinstance(node, int)
            and not isinstance(node, bool)
            and isinstance(axis, list)
            and axis
        ):
            groups[quantity].append((node, sensor, axis, item))
    return {
        q: rows for q, rows in groups.items() if len({r[0] for r in rows}) > 1 and all(r[2] == rows[0][2] for r in rows)
    }


@callback(
    Output("combine-residuals", "options"),
    Output("combine-residuals", "value"),
    Input("retained-uncertainty-store", "data"),
    State("combine-residuals", "value"),
)
def group_options(entries, selected):
    """Forget a choice when its group is removed."""
    groups = eligible_groups(entries)
    return [
        {"label": f" Combine {QUANTITIES[q].lower()} residuals ({len(rows)})", "value": q} for q, rows in groups.items()
    ], [q for q in selected or [] if q in groups]


def combined_card(quantity, rows):
    """Reuse the original traces, including gap markers and hover values."""
    traces = []
    warnings = []
    layout = dict(rows[0][3]["diagnostic"]["layout"])
    layout.pop("meta", None)
    layout.pop("annotations", None)
    for index, (node, sensor, _, item) in enumerate(rows):
        label = f"Node {node} · Sensor {sensor}"
        color = _COLORS[index % len(_COLORS)]
        diagnostic = item["diagnostic"]
        warnings.extend(
            html.Li(f"{label} — {a['text']}")
            for a in diagnostic["layout"].get("annotations", [])
            if a.get("yref") == "paper"
        )
        traces.extend(_series(diagnostic, item["key"], label, index, color))
    reference = next((r[3]["diagnostic"]["layout"] for r in rows if r[3]["diagnostic"]["layout"].get("shapes")), {})
    layout["shapes"] = reference.get("shapes", [])
    layout["annotations"] = [a for a in reference.get("annotations", []) if a.get("yref") != "paper"]
    layout.update(
        title={"text": f"{QUANTITIES[quantity]} · Normalized residuals", "font": {"size": 16}},
        showlegend=True,
        font={"size": 14},
        legend={"orientation": "h", "y": -0.22},
        hovermode="x unified",
        margin={"t": 65, "l": 65, "r": 25, "b": 95},
        height=460,
    )
    return html.Div(
        [dcc.Graph(figure={"data": traces, "layout": layout}), html.Ul(warnings) if warnings else None],
        className="combined-residuals",
    )


def _series(diagnostic, key, label, index, color):
    """Style each sensor and its isolated points as a single legend group."""
    for part, source in enumerate(diagnostic["data"]):
        trace = dict(source, name=label, legendgroup=key, showlegend=part == 0)
        trace["line"] = {**source.get("line", {}), "color": color, "dash": _DASHES[index % len(_DASHES)]}
        trace["marker"] = {**source.get("marker", {}), "color": color}
        trace["hovertemplate"] = f"<b>{label}</b><br>" + source.get("hovertemplate", "")
        yield trace
