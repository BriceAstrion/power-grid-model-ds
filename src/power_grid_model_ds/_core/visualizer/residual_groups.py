# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Compare retained residuals without changing the saved measurements."""

from collections import defaultdict
from typing import Any, NamedTuple

import numpy as np
from dash import Input, Output, clientside_callback, dcc, html, no_update
from dash.exceptions import PreventUpdate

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
_DASHES = {
    "u_measured": "solid",
    "p_measured": "dash",
    "q_measured": "dot",
    "i_measured": "dashdot",
    "i_angle_measured": "longdash",
}
_SYMBOLS = ("circle", "square", "diamond", "triangle-up", "cross", "x")


def _node_colors(groups):
    """Assign colours across all eligible groups before filtering the visible sensors."""
    nodes = sorted({row.node for rows in groups.values() for row in rows})
    return {
        node: _COLORS[i] if i < len(_COLORS) else f"hsl({(i * 137.508) % 360:.3f},65%,36%)"
        for i, node in enumerate(nodes)
    }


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


class Residual(NamedTuple):
    """A retained series with its physical node and scenario axis."""

    node: int
    sensor: int
    axis: list[int]
    key: str
    figure: Any
    quantity: str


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
        try:
            node = measurement_node(grid, selection["group"], selection["id"])
        except (AttributeError, NotImplementedError):
            continue
        if node is not None:
            groups[selection["column"]].append(
                Residual(node, selection["id"], meta["scenario_indices"], card.key, graph.figure, selection["column"])
            )
    return {
        q: rows
        for q, rows in groups.items()
        if len({r.node for r in rows}) > 1 and all(r.axis == rows[0].axis for r in rows)
    }


def group_options(groups, selected):
    """Forget a choice when its group is removed."""
    return [{"label": f"{QUANTITIES[q]} ({len(rows)})", "value": q} for q, rows in groups.items()], [
        q for q in selected or [] if q in groups
    ]


def residual_toolbar():
    """Show only the quantities with a compatible comparison."""
    return html.Div(
        [
            dcc.Store(id="combined-quantities", data=[]),
            dcc.Store(id="rendered-residual-picks"),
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
                placeholder="All sensors selected",
            ),
            html.Small(id=f"hint-{quantity}", role="status"),
        ],
        id=f"filter-{quantity}",
        hidden=True,
        className="residual-picker",
    )


def update_comparison(render, context, retained, hidden, args):
    """Skip equivalent filters and avoid writing browser choices back during selection."""
    choices = args[len(QUANTITIES) : -3]
    picker_only = bool(context.triggered_prop_ids) and all(
        prop.startswith("pick-") for prop in context.triggered_prop_ids
    )
    if picker_only and same_comparison(choices, args[-2]):
        raise PreventUpdate
    selected = toggle_quantity(args[-3], context.triggered_id)
    cards, options, active, *controls = render(retained, hidden, selected, *choices, args[-1])
    rendered = rendered_picks(controls)
    toolbar = toolbar_state(options, active)
    if picker_only:
        # Keep the open menu and its latest checkboxes under browser control.
        toolbar = [no_update] * len(toolbar)
        hints = controls[3::4]
        controls = [no_update] * len(controls)
        controls[3::4] = hints
    return cards, *toolbar, *controls, rendered


def rendered_picks(controls):
    """Record the eligible and plotted keys per picker in this browser session."""
    result = []
    for options, values in zip(controls[::4], controls[1::4], strict=True):
        keys = [option["value"] for option in options]
        result.append([keys, values or keys])
    return result


def same_comparison(choices, rendered):
    """An empty filter and an explicit full selection plot identical series."""
    return bool(rendered) and all(
        set(choice or keys) == set(plotted) for choice, (keys, plotted) in zip(choices, rendered, strict=True)
    )


def _residual_picker(quantity, rows, requested, colors):
    """Build the overlay and controls for one residual quantity."""
    options = [{"label": f"Node {row.node} · Sensor {row.sensor}", "value": row.key} for row in rows]
    selected_keys = set(requested or []) if len(rows) > _PAIR_SIZE else set()
    chosen = [row for row in rows if row.key in selected_keys]
    subset = chosen or rows
    if rows and len(subset) == len(rows):
        hint = f"Comparing all {len(rows)} sensors."
    else:
        hint = f"Comparing {len(subset)} of {len(rows)} sensors."
        if chosen:
            hint += " Clear the selection to include all."
    overlays = []
    combined = set()
    if len({row.node for row in subset}) > 1:
        overlays.append(combined_card(quantity, subset, colors))
        combined.update(row.key for row in subset)
    elif rows:
        hint = "Select sensors on at least two different nodes. Residuals are shown separately."
    controls = [options, [row.key for row in chosen], len(rows) <= _PAIR_SIZE, hint]
    return overlays, combined, controls


def select_residuals(groups, active, choices):
    """Keep unselected diagnostic plots separate, including incomplete selections."""
    controls = []
    colors = _node_colors(groups)
    overlays = []
    combined = set()
    for quantity, requested in zip(QUANTITIES, choices, strict=True):
        rows = groups.get(quantity, []) if quantity in active else []
        quantity_overlays, quantity_combined, quantity_controls = _residual_picker(quantity, rows, requested, colors)
        overlays.extend(quantity_overlays)
        combined.update(quantity_combined)
        controls.extend(quantity_controls)
    return overlays, combined, controls


def combined_card(quantity, rows, colors):
    """Reuse the original traces, including gap markers and hover values."""
    traces = []
    warnings = []
    layout = rows[0].figure.layout.to_plotly_json()
    layout.pop("meta", None)
    layout.pop("annotations", None)
    by_node = defaultdict(list)
    for row in rows:
        by_node[row.node].append(row.sensor)
    for row in rows:
        label = f"Node {row.node} · Sensor {row.sensor}"
        sensors = by_node[row.node]
        symbol = _SYMBOLS[sorted(sensors).index(row.sensor) % len(_SYMBOLS)] if len(sensors) > 1 else None
        diagnostic = row.figure.to_plotly_json()
        warnings.extend(
            html.Li(f"{label} — {a['text']}")
            for a in diagnostic["layout"].get("annotations", [])
            if a.get("yref") == "paper"
        )
        traces.extend(_series(diagnostic, row, label, colors[row.node], symbol))
    reference = next((r.figure.layout.to_plotly_json() for r in rows if r.figure.layout.shapes), {})
    layout["shapes"] = reference.get("shapes", [])
    layout["annotations"] = [a for a in reference.get("annotations", []) if a.get("yref") != "paper"]
    layout.update(
        title={"text": f"{QUANTITIES[quantity]} · Normalized residuals", "font": {"size": 16}},
        showlegend=True,
        font={"size": 14},
        legend={
            "orientation": "v",
            "x": 1.01,
            "xanchor": "left",
            "y": 1,
            "yanchor": "top",
            "font": {"size": 12},
            "tracegroupgap": 0,
        },
        hovermode="x unified",
        margin={"t": 65, "l": 65, "r": 25, "b": 60},
        height=460,
    )
    return html.Div(
        [dcc.Graph(figure={"data": traces, "layout": layout}), html.Ul(warnings) if warnings else None],
        className="combined-residuals",
    )


def _series(diagnostic, row, label, color, symbol):
    """Style each sensor and its isolated points as a single legend group."""
    for part, source in enumerate(diagnostic["data"]):
        trace = dict(source, name=label, legendgroup=row.key, showlegend=part == 0)
        trace["line"] = {**source.get("line", {}), "color": color, "dash": _DASHES[row.quantity]}
        trace["marker"] = {**source.get("marker", {}), "color": color}
        if symbol:
            trace["marker"]["symbol"] = symbol
            if trace.get("mode") == "lines":
                trace["mode"] = "lines+markers"
                trace["marker"].update(size=6, maxdisplayed=10)
        trace["hovertemplate"] = f"<b>{label}</b><br>" + source.get("hovertemplate", "")
        yield trace


def residual_picker_class(options, selected):
    """Summarise complete selections without changing selected values."""
    available = {option["value"] for option in options or []}
    chosen = set(selected or [])

    if available and chosen == available:
        return "residual-picker residual-picker-all-selected"

    return "residual-picker"


def update_residual_picker_summary(*values):
    """Update each sensor selector independently."""
    count = len(QUANTITIES)
    options = values[:count]
    selections = values[count:]

    return [residual_picker_class(available, selected) for available, selected in zip(options, selections, strict=True)]


# Keep dropdown presentation independent of server-side graph updates.
clientside_callback(
    """
    function (...values) {
        const count = values.length / 2;
        const options = values.slice(0, count);
        const selections = values.slice(count);

        return options.map((items, index) => {
            const available = new Set(
                (items || []).map(item => item.value)
            );

            const chosen = new Set(selections[index] || []);

            const allSelected =
                available.size > 0 &&
                chosen.size === available.size &&
                [...available].every(value => chosen.has(value));

            return allSelected
                ? "residual-picker residual-picker-all-selected"
                : "residual-picker";
        });
    }
    """,
    [Output(f"filter-{q}", "className") for q in QUANTITIES],
    [Input(f"pick-{q}", "options") for q in QUANTITIES],
    [Input(f"pick-{q}", "value") for q in QUANTITIES],
)
