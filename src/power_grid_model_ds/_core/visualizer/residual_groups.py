# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Compare retained residuals without changing the saved measurements."""

from collections import defaultdict
from typing import Any, NamedTuple

import numpy as np
from dash import dcc, html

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


class Residual(NamedTuple):
    """A retained series with its physical node and scenario axis."""

    node: int
    sensor: int
    axis: list[int]
    key: str
    figure: Any


def group_residuals(prepared, grid):
    """Only group visible diagnostics from distinct nodes on identical axes."""
    groups = defaultdict(list)
    for card in prepared:
        meta = card.figure.layout.meta
        if not card.key or not isinstance(meta, dict) or not meta.get("scenario_indices"):
            continue
        graph = next((c for c in card.diagnostic if isinstance(c, dcc.Graph)), None)
        if graph is None:
            continue
        selection = card.selection
        node = measurement_node(grid, selection["group"], selection["id"])
        if node is not None:
            groups[selection["column"]].append(
                Residual(node, selection["id"], meta["scenario_indices"], card.key, graph.figure)
            )
    return {
        q: rows
        for q, rows in groups.items()
        if len({r.node for r in rows}) > 1 and all(r.axis == rows[0].axis for r in rows)
    }


def group_options(groups, selected):
    """Forget a choice when its group is removed."""
    return [
        {"label": f" Combine {QUANTITIES[q].lower()} residuals ({len(rows)})", "value": q} for q, rows in groups.items()
    ], [q for q in selected or [] if q in groups]


def combined_card(quantity, rows):
    """Reuse the original traces, including gap markers and hover values."""
    traces = []
    warnings = []
    layout = rows[0].figure.layout.to_plotly_json()
    layout.pop("meta", None)
    layout.pop("annotations", None)
    for index, row in enumerate(rows):
        label = f"Node {row.node} · Sensor {row.sensor}"
        color = _COLORS[index % len(_COLORS)]
        diagnostic = row.figure.to_plotly_json()
        warnings.extend(
            html.Li(f"{label} — {a['text']}")
            for a in diagnostic["layout"].get("annotations", [])
            if a.get("yref") == "paper"
        )
        traces.extend(_series(diagnostic, row.key, label, index, color))
    reference = next((r.figure.layout.to_plotly_json() for r in rows if r.figure.layout.shapes), {})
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
