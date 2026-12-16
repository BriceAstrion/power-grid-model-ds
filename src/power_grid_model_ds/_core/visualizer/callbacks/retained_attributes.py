# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Retain ordinary attributes alongside measurement comparisons."""

from dash import ALL, Input, Output, State, callback, callback_context, dcc, html, no_update
from power_grid_model import ComponentType

from power_grid_model_ds._core.visualizer.callbacks.element_selection import (
    cell_selection_graph,
    hide_active_graphs_when_retained,
)
from power_grid_model_ds._core.visualizer.graph_action_styles import (
    GRAPH_ACTION_BUTTON_STYLE,
    GRAPH_ACTION_HEADER_STYLE,
)
from power_grid_model_ds._core.visualizer.graph_selections import (
    add_graph_selection,
    clear_graph_selections,
    remove_graph_selection,
)


def _remove_retained_graph(triggered_id, retained):
    """Remove a graph when a valid Remove button is clicked."""
    if triggered_id.get("type") != "remove-retained-graph":
        return no_update

    triggered = callback_context.triggered

    # A dynamically created button starts with n_clicks=0.
    # Its initial appearance must not remove a graph.
    if (
        not triggered
        or not isinstance(triggered[0].get("value"), int)
        or isinstance(triggered[0]["value"], bool)
        or triggered[0]["value"] <= 0
    ):
        return no_update

    index = triggered_id.get("index")

    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(retained):
        return no_update

    return remove_graph_selection(
        retained,
        retained[index],
    )


def _add_retained_graph(selected_cell, retained):
    """Add a valid cell selection without duplicating a graph."""
    if not isinstance(selected_cell, dict):
        return no_update

    group = selected_cell.get("group")
    component_id = selected_cell.get("id")
    column = selected_cell.get("column")

    if (
        not isinstance(group, str)
        or not isinstance(component_id, int)
        or isinstance(component_id, bool)
        or not isinstance(column, str)
    ):
        return no_update

    selection = {
        "group": group,
        "id": component_id,
        "column": column,
    }

    return add_graph_selection(
        retained,
        selection,
    )


@callback(
    Output("retained-graph-selections", "data"),
    Input("selection-graph", "figure"),
    Input("clear-retained-graphs", "n_clicks"),
    Input(
        {
            "type": "remove-retained-graph",
            "index": ALL,
        },
        "n_clicks",
    ),
    State("retained-graph-selections", "data"),
    State("selected-selection-cell", "data"),
    prevent_initial_call=True,
)
def retain_attribute_graph(figure, clear_clicks, remove_clicks, retained, selected_cell):
    """Route comparisons to their diagnostic workspace and retain other attributes here."""
    if callback_context.triggered_id == "selection-graph":
        if not isinstance(figure, dict) or not figure.get("data"):
            return no_update
        if hide_active_graphs_when_retained(figure, selected_cell)["display"] == "none":
            return no_update
    return update_retained_graph_selections(selected_cell, clear_clicks, remove_clicks, retained)


def update_retained_graph_selections(
    selected_cell,
    _clear_clicks,
    _remove_clicks,
    retained_selections,
):
    """Add, remove or clear retained graph selections."""
    triggered_id = callback_context.triggered_id
    retained = retained_selections or []

    if triggered_id == "clear-retained-graphs":
        return clear_graph_selections()

    if isinstance(triggered_id, dict):
        return _remove_retained_graph(
            triggered_id,
            retained,
        )

    if triggered_id not in ("selected-selection-cell", "selection-graph"):
        return no_update

    return _add_retained_graph(
        selected_cell,
        retained,
    )


@callback(
    Output("retained-graphs-container", "children"),
    Input("retained-graph-selections", "data"),
    State("valid-sigma-multiplier", "data"),
)
def render_retained_graphs(
    retained_selections,
    sigma_multiplier,
):
    """Render every retained graph using the existing figure logic."""
    if not retained_selections:
        return []

    graph_cards = []
    for index, selection in enumerate(retained_selections):
        if not isinstance(selection, dict):
            continue
        group = selection.get("group")
        component_id = selection.get("id")
        column = selection.get("column")
        if (
            not isinstance(group, str)
            or not isinstance(component_id, int)
            or isinstance(component_id, bool)
            or not isinstance(column, str)
        ):
            continue
        graph_cards.append(_render_retained_graph_card(index, selection, sigma_multiplier))
    return graph_cards


def _render_retained_graph_card(index, selection, sigma_multiplier):
    """Render one retained graph and its controls."""
    group = selection["group"]
    component_id = selection["id"]
    column = selection["column"]
    # Retained graphs do not depend on the current
    # Cytoscape network selection.
    figure, graph_style = cell_selection_graph(
        selection,
        sigma_multiplier=sigma_multiplier,
    )

    title = f"{group} | ID {component_id} | {column}"

    if graph_style.get("display") == "none":
        graph_content = html.P("Graph data unavailable for this selection or the current sigma multiplier is invalid.")
    else:
        graph_content = dcc.Graph(
            figure=figure,
            config={"displaylogo": False},
        )

    scenario_range = "Scenario range unavailable"

    if figure.data and figure.data[0].x is not None:
        x_values = figure.data[0].x

        if len(x_values) > 0:
            scenario_range = f"Scenario indices: {x_values[0]} to {x_values[-1]}"

    # The voltage-comparison figure explicitly identifies volts.
    # Other attribute figures do not yet provide unit metadata.
    is_voltage_comparison = (
        group == ComponentType.sym_voltage_sensor.value
        and column == "u_measured"
        and graph_style.get("display") == "block"
        and figure.layout.yaxis.title.text == "Voltage (V)"
    )

    unit_label = "Unit: V" if is_voltage_comparison else "Unit: not specified"

    if column == "u_angle_measured" and figure.layout.yaxis.title.text == "Voltage angle (rad)":
        unit_label = "Unit: rad"

    return html.Div(
        [
            html.Div(
                [
                    html.H5(title),
                    html.Button(
                        [
                            html.I(
                                className="fa-solid fa-xmark",
                                style={"marginRight": "8px"},
                                **{"aria-hidden": "true"},
                            ),
                            "Remove",
                        ],
                        id={
                            "type": "remove-retained-graph",
                            "index": index,
                        },
                        n_clicks=0,
                        className="btn btn-outline-danger",
                        title=f"Remove graph for {title}",
                        style={**GRAPH_ACTION_BUTTON_STYLE, "minWidth": "110px"},
                    ),
                ],
                style=GRAPH_ACTION_HEADER_STYLE,
            ),
            html.P(f"{unit_label} | {scenario_range}"),
            graph_content,
        ],
        style={
            "border": "1px solid #dddddd",
            "borderRadius": "6px",
            "padding": "12px",
            "marginBottom": "15px",
        },
    )
