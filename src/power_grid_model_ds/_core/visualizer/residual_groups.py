# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Compare retained residuals without changing the saved measurements."""

from collections import defaultdict

import numpy as np
from dash import Output, dcc, html

from power_grid_model_ds._core.visualizer.measurement_comparison import sensor_terminal

QUANTITIES = {
    "u_measured": "Voltage magnitude",
    "p_measured": "Active power",
    "q_measured": "Reactive power",
    "i_measured": "Current magnitude",
    "i_angle_measured": "Current angle",
}
_PAIR_SIZE = 2
_COLORS = ("#0055a4", "#b43b00", "#007455", "#783da5", "#a21859", "#435563")
_DASHES = ("solid", "dash", "dot", "dashdot", "longdash")


def measurement_node(grid, group, sensor_id):
    """Resolve voltage sensors directly and power sensors via their actual terminals."""
    sensors = getattr(grid, group)
    indices = np.flatnonzero(sensors.id == sensor_id)
    if len(indices) != 1:
        return None
    target = int(sensors.measured_object[indices[0]])
    if group == "sym_voltage_sensor":
        return target
    component, field = sensor_terminal(grid, sensors, indices[0], "p_measured")
    rows = getattr(grid, component.value)
    matches = np.flatnonzero(rows.id == target)
    node_field = {"p_from": "from_node", "p_to": "to_node", "p_1": "node_1", "p_2": "node_2", "p_3": "node_3"}.get(
        field, "node"
    )
    return int(getattr(rows, node_field)[matches[0]]) if len(matches) == 1 else None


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


def group_options(entries, selected):
    """Offer only groups with compatible retained measurements."""
    return available_options(eligible_groups(entries), selected)


def available_options(groups, selected):
    """Forget a choice when its group is removed."""
    return [{"label": f"{QUANTITIES[q]} ({len(rows)})", "value": q} for q, rows in groups.items()], [
        q for q in selected or [] if q in groups
    ]


def residual_toolbar():
    """Show only the quantities with a compatible comparison."""
    return html.Div(
        [
            dcc.Store(id="combined-quantities", data=[]),
            html.Strong("Combine residuals"),
            *[
                html.Button(id=f"toggle-{q}", type="button", hidden=True, **{"aria-pressed": "false"})
                for q in QUANTITIES
            ],
        ],
        id="combine-residuals",
        role="group",
        hidden=True,
        **{"aria-label": "Combine residuals"},
    )


def toggle_quantity(selected, trigger):
    """Keep simultaneous comparisons independent."""
    active = list(selected or [])
    q = str(trigger).removeprefix("toggle-")
    if q in QUANTITIES:
        if q in active:
            active.remove(q)
        else:
            active.append(q)
    return active


def toolbar_state(options, active):
    """Counts reflect all eligible sensors, even when comparing a subset."""
    labels = {opt["value"]: opt["label"] for opt in options}
    state = [not labels, active]
    for q, name in QUANTITIES.items():
        count = labels.get(q, "").removeprefix(name).strip()
        state.extend([q not in labels, str(q in active).lower(), [name, html.Span(count)]])
    return state


def toolbar_outputs():
    """Expose the current state on each native button."""
    return [
        Output("combine-residuals", "hidden"),
        Output("combined-quantities", "data"),
        *[Output(f"toggle-{q}", prop) for q in QUANTITIES for prop in ("hidden", "aria-pressed", "children")],
    ]


def picker_outputs():
    """Return one independent selector and status per quantity."""
    return [
        out
        for q in QUANTITIES
        for out in (
            Output(f"pick-{q}", "options"),
            Output(f"pick-{q}", "value"),
            Output(f"filter-{q}", "hidden"),
            Output(f"hint-{q}", "children"),
        )
    ]


def residual_picker(quantity):
    """An empty selection includes every compatible residual in this quantity."""
    return html.Div(
        [
            html.Label(f"{QUANTITIES[quantity]} sensors", htmlFor=f"pick-{quantity}"),
            dcc.Dropdown(
                id=f"pick-{quantity}",
                multi=True,
                options=[],
                value=[],
                placeholder="All sensors · select a subset",
            ),
            html.Small(id=f"hint-{quantity}", role="status"),
        ],
        id=f"filter-{quantity}",
        hidden=True,
        className="residual-picker",
    )


def prepare_overlays(entries, selected, choices):
    """Prepare plots and picker state from the same retained snapshots."""
    groups = eligible_groups(entries)
    options, active = available_options(groups, selected)
    cards, combined, controls = select_residuals(groups, active, choices or [None] * len(QUANTITIES))
    return cards, combined, options, active, controls


def select_residuals(groups, active, choices):
    """Keep unselected diagnostic plots separate, including incomplete selections."""
    controls = []
    overlays = []
    combined = set()
    for quantity, requested in zip(QUANTITIES, choices, strict=True):
        rows = groups.get(quantity, []) if quantity in active else []
        options = [{"label": f"Node {row[0]} · Sensor {row[1]}", "value": row[3]["key"]} for row in rows]
        selected_keys = set(requested or []) if len(rows) > _PAIR_SIZE else set()
        chosen = [row for row in rows if row[3]["key"] in selected_keys]
        subset = chosen or rows
        hint = f"Comparing {len(subset)} of {len(rows)}." + (" Clear the selection to include all." if chosen else "")
        if len({row[0] for row in subset}) > 1:
            overlays.append(combined_card(quantity, subset))
            combined.update(row[3]["key"] for row in subset)
        elif rows:
            hint = "Select sensors on at least two different nodes. Residuals are shown separately."
        controls.extend([options, [row[3]["key"] for row in chosen], len(rows) <= _PAIR_SIZE, hint])
    return overlays, combined, controls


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
