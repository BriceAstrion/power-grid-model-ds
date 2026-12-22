# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

from typing import Any, cast

import numpy as np
import plotly.graph_objects as go
from dash import ALL, MATCH, Input, Output, State, callback, callback_context, html, no_update
from dash.exceptions import PreventUpdate
from power_grid_model import ComponentType

from power_grid_model_ds._core.model.grids.base import Grid
from power_grid_model_ds._core.visualizer import residual_groups as residuals
from power_grid_model_ds._core.visualizer.attribute_filters import filter_records
from power_grid_model_ds._core.visualizer.attribute_plot import add_attribute_traces
from power_grid_model_ds._core.visualizer.attribute_records import OUTPUT_PREFIX, scenario_rows
from power_grid_model_ds._core.visualizer.callbacks import (
    retained_uncertainty_integration,
    standalone_uncertainty_retention,
    uncertainty_callbacks,
)

# Compatibility exports for the standalone F15 retention tests.
# The integrated application uses retained_uncertainty_integration for its UI.
from power_grid_model_ds._core.visualizer.callbacks.standalone_uncertainty_retention import (
    _measurement_identity as measurement_identity_compat,
    _update_retained_measurements as update_retained_measurements_compat,
)
from power_grid_model_ds._core.visualizer.comparison_plot import (
    ComparisonPlotOptions,
    create_angle_figure,
    create_measurement_comparison_figure,
)
from power_grid_model_ds._core.visualizer.graph_selections import (
    GraphSelection,
    add_graph_selection,
    clear_graph_selections,
    remove_graph_selection,
)
from power_grid_model_ds._core.visualizer.grid_utils import get_attr_data_from_dataset
from power_grid_model_ds._core.visualizer.layout.attribute_table import (
    FILTER_POPUP_STYLE,
    attribute_table,
)
from power_grid_model_ds._core.visualizer.layout.selection_output import SELECTION_OUTPUT_HTML
from power_grid_model_ds._core.visualizer.measurement_comparison import (
    DENSE_BATCH_NDIM,
    MeasurementComparison,
    VoltageComparison,
    get_measurement_sigma_bounds,
    get_symmetric_current_comparison,
    get_symmetric_power_comparison,
    get_symmetric_voltage_comparison,
)
from power_grid_model_ds._core.visualizer.server_state import get_grid, get_output_data, get_update_data

_measurement_identity = measurement_identity_compat
_update_retained_measurements = update_retained_measurements_compat
hide_active_graphs_when_retained = standalone_uncertainty_retention.hide_active_graphs_when_retained
render_retained_uncertainty_diagnostics = standalone_uncertainty_retention.render_retained_uncertainty_diagnostics

# Preserve the existing imports used by callers and unit tests after moving
# the callback implementations to uncertainty_callbacks.py.
update_uncertainty_diagnostic_graph = uncertainty_callbacks.update_uncertainty_diagnostic_graph
update_uncertainty_diagnostic_status = uncertainty_callbacks.update_uncertainty_diagnostic_status

BATCH_DIMENSIONS = DENSE_BATCH_NDIM


@callback(
    Output("selection-output", "children"),
    Input("cytoscape-graph", "selectedNodeData"),
    Input("cytoscape-graph", "selectedEdgeData"),
    Input("scenario-selector", "value"),
)
def display_selected_elements(
    node_data: list[dict[str, Any]] | None,
    edge_data: list[dict[str, Any]] | None,
    scenario_index: int | None = None,
):
    """Show the attributes of selected network components."""
    if not node_data and not edge_data:
        return SELECTION_OUTPUT_HTML.children

    items_to_visualize: dict[str, list[int]] = {}
    for elements in (node_data, edge_data):
        for element in elements or []:
            for group, pgm_ids in element["associated_ids"].items():
                items_to_visualize.setdefault(group, []).extend(pgm_ids)

    grid: Grid = get_grid()
    panels: list[Any] = []
    for group, ids in items_to_visualize.items():
        data = getattr(grid, group).filter(id=list(set(ids)))
        panels.append(html.H5(group, style={"marginTop": "15px", "textAlign": "left"}))
        panels.append(
            attribute_table(
                data, group, scenario_rows(data, group, scenario_index, get_update_data(), get_output_data())
            )
        )
    return panels


def _create_voltage_comparison_figure(
    comparison: VoltageComparison,
    sensor_id: int,
    sigma_multiplier: float = 2.0,
) -> go.Figure:
    """Preserve the existing voltage presentation via the shared plotter."""
    return create_measurement_comparison_figure(
        cast(Any, comparison),
        ComparisonPlotOptions(
            title=f"sym_voltage_sensor - voltage comparison - id={sensor_id}",
            quantity="voltage",
            unit="V",
            sensor_id=sensor_id,
            comparison_type=ComponentType.sym_voltage_sensor.value,
        ),
        sigma_multiplier=sigma_multiplier,
    )


@callback(
    Output("selected-selection-cell", "data"),
    Input({"type": "attribute-plot", "group": ALL, "attribute": ALL, "pgm_id": ALL}, "n_clicks"),
    Input("cytoscape-graph", "selectedNodeData"),
    Input("cytoscape-graph", "selectedEdgeData"),
    Input("clear-retained-graphs", "n_clicks"),
    prevent_initial_call=True,
)
def store_selected_cell(_clicks, _node_data, _edge_data, _clear_clicks=None):
    """Capture existing inspector button clicks and clear temporary selection on network changes."""
    triggered_id = callback_context.triggered_id
    if triggered_id in ("cytoscape-graph", "clear-retained-graphs"):
        return None
    if not isinstance(triggered_id, dict) or triggered_id.get("type") != "attribute-plot":
        return no_update
    if not callback_context.triggered or not callback_context.triggered[0].get("value"):
        return no_update
    try:
        group = ComponentType(triggered_id["group"]).value
        component_id = int(triggered_id["pgm_id"])
        column = triggered_id["attribute"]
    except (KeyError, TypeError, ValueError):
        return no_update
    if not isinstance(column, str):
        return no_update
    return {"group": group, "id": component_id, "column": column}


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

    selection: GraphSelection = {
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
    Input("selected-selection-cell", "data"),
    Input("clear-retained-graphs", "n_clicks"),
    Input(
        {
            "type": "remove-retained-graph",
            "index": ALL,
        },
        "n_clicks",
    ),
    State("retained-graph-selections", "data"),
    prevent_initial_call=True,
)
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

    if triggered_id != "selected-selection-cell":
        return no_update

    return _add_retained_graph(
        selected_cell,
        retained,
    )


@callback(
    Output({"type": "attribute-filter-popup", "group": ALL, "attribute": ALL}, "style"),
    Input({"type": "attribute-filter-toggle", "group": ALL, "attribute": ALL}, "n_clicks"),
    State({"type": "attribute-filter-popup", "group": ALL, "attribute": ALL}, "id"),
    State({"type": "attribute-filter-popup", "group": ALL, "attribute": ALL}, "style"),
    prevent_initial_call=True,
)
def toggle_attribute_filter(_clicks, popup_ids, popup_styles):
    """Keep at most one attribute filter popup open across component groups."""
    clicked = callback_context.triggered_id
    if not isinstance(clicked, dict) or clicked.get("type") != "attribute-filter-toggle":
        raise PreventUpdate
    if not callback_context.triggered or not callback_context.triggered[0].get("value"):
        raise PreventUpdate

    target = next(
        (
            index
            for index, popup_id in enumerate(popup_ids)
            if popup_id["group"] == clicked["group"] and popup_id["attribute"] == clicked["attribute"]
        ),
        None,
    )
    if target is None:
        raise PreventUpdate

    should_open = (popup_styles[target] or {}).get("display") != "block"
    return [
        {**(style or FILTER_POPUP_STYLE), "display": "block" if should_open and index == target else "none"}
        for index, style in enumerate(popup_styles)
    ]


def _has_scenario_attribute_data(group: str, component_id: int, attribute: str) -> bool:
    """Check whether a component has usable batch data for an attribute."""
    try:
        comp_type = ComponentType(group)
        x_array, y_array = _get_y_data_for_cell_selection(comp_type, component_id, attribute)
    except (KeyError, TypeError, ValueError, IndexError):
        return False

    return x_array is not None and y_array is not None and len(x_array) > 0 and len(y_array) > 0


def _attribute_value_button(record, attribute, group, include_id):
    value = record.get(attribute)
    label = "—" if value is None else str(value)
    if include_id:
        label = f"ID {record['id']}: {label}"
    if value is None and not _has_scenario_attribute_data(group, int(record["id"]), attribute):
        return html.Span(label)
    return html.Button(
        label,
        id={
            "type": "attribute-plot",
            "group": group,
            "attribute": attribute,
            "pgm_id": int(record["id"]),
        },
        n_clicks=0,
        title="Plot this attribute when scenario data is available",
        style={
            "border": "none",
            "background": "none",
            "padding": "0",
            "color": "#0d6efd",
            "textAlign": "left",
            "cursor": "pointer",
            "overflowWrap": "anywhere",
        },
    )


def _attribute_value_cell(output_id, matching, include_id):
    buttons = [
        _attribute_value_button(record, output_id["attribute"], output_id["group"], include_id) for record in matching
    ]
    if not buttons:
        return "—"
    return html.Div(buttons, style={"display": "flex", "flexDirection": "column", "gap": "4px"})


@callback(
    Output({"type": "attribute-values", "group": MATCH, "attribute": ALL}, "children"),
    Input({"type": "attribute-filter-operator", "group": MATCH, "attribute": ALL}, "value"),
    Input({"type": "attribute-filter-value", "group": MATCH, "attribute": ALL}, "value"),
    State({"type": "attribute-filter-value", "group": MATCH, "attribute": ALL}, "id"),
    State({"type": "attribute-records", "group": MATCH}, "data"),
    State({"type": "attribute-values", "group": MATCH, "attribute": ALL}, "id"),
)
def update_attribute_values(operators, values, filter_ids, records, output_ids):
    """Apply all active attribute filters to the selected components."""
    records = records or []
    matching = filter_records(records, filter_ids, operators, values)
    include_id = len(records) > 1
    return [_attribute_value_cell(output_id, matching, include_id) for output_id in output_ids]


def _flow_reader(field):
    return get_symmetric_current_comparison if field.startswith("i") else get_symmetric_power_comparison


def _flow_comparison_graph(  # pylint: disable=too-many-return-statements
    sensor_id: int, measurement_attribute: str, sigma_multiplier: float | None
):
    """Build a comparison for the selected terminal."""
    output_data = get_output_data()
    if output_data is None:
        return None
    update_data = get_update_data()
    component = (
        ComponentType.sym_current_sensor if measurement_attribute.startswith("i") else ComponentType.sym_power_sensor
    )
    try:
        comparison = _flow_reader(measurement_attribute)(
            grid=get_grid(),
            update_data=update_data,
            output_data=output_data,
            sensor_id=sensor_id,
            measurement_attribute=measurement_attribute,
        )
    except (NotImplementedError, ValueError, AttributeError, KeyError):
        return None

    if comparison.sigma is not None and (
        not isinstance(sigma_multiplier, (int, float))
        or isinstance(sigma_multiplier, bool)
        or not np.isfinite(sigma_multiplier)
        or sigma_multiplier < 0
    ):
        return go.Figure(), {"display": "none"}, {"display": "block"}
    quantity = residuals.QUANTITIES[measurement_attribute].lower()
    unit = {"p_measured": "W", "q_measured": "var", "i_measured": "A", "i_angle_measured": "rad"}[measurement_attribute]
    figure = create_measurement_comparison_figure(
        comparison,
        ComparisonPlotOptions(
            title=f"{component.value} - {quantity} comparison - id={sensor_id}",
            quantity=quantity,
            unit=unit,
            sensor_id=sensor_id,
            comparison_type=component.value,
            measurement_attribute=measurement_attribute,
        ),
        sigma_multiplier=float(sigma_multiplier)
        if isinstance(sigma_multiplier, (int, float)) and np.isfinite(sigma_multiplier)
        else 2.0,
    )
    controls_style = {"display": "block"} if comparison.sigma is not None else {"display": "none"}
    return figure, {"display": "block"}, controls_style


@callback(
    Output("selection-graph", "figure"),
    Output("selection-graph", "style"),
    Output("sigma-multiplier-controls", "style"),
    Input("selected-selection-cell", "data"),
    Input("cytoscape-graph", "selectedNodeData"),
    Input("cytoscape-graph", "selectedEdgeData"),
    Input("retained-graph-selections", "data"),
    State("valid-sigma-multiplier", "data"),
    prevent_initial_call=True,
)
def render_active_selection(selected_cell, node_data, edge_data, retained_selections, sigma_multiplier):
    """Update the legacy selection only when the selection changes."""
    return cell_selection_graph(selected_cell, sigma_multiplier, node_data, edge_data, retained_selections)


def cell_selection_graph(selected_cell, sigma_multiplier, node_data=None, edge_data=None, retained_selections=None):
    """Render the legacy graph and keep controls available for retained comparisons."""
    hidden = {"display": "none"}
    retained_controls = (
        ({"display": "block"} if _has_retained_voltage_comparison(retained_selections) else hidden)
        if retained_selections is not None
        else None
    )

    if not isinstance(selected_cell, dict) or (
        (node_data is not None or edge_data is not None) and not node_data and not edge_data
    ):
        return go.Figure(), hidden, retained_controls or hidden
    try:
        comp_type = ComponentType(selected_cell["group"])
        component_id = int(selected_cell["id"])
        column = selected_cell["column"]
        if not isinstance(column, str):
            return go.Figure(), hidden, retained_controls or hidden
    except (KeyError, TypeError, ValueError):
        return go.Figure(), hidden, retained_controls or hidden
    result = None
    if comp_type == ComponentType.sym_voltage_sensor and column == "u_angle_measured":
        angle = create_angle_figure(get_grid(), get_update_data(), get_output_data(), component_id)
        if angle is not None:
            result = (angle, {"display": "block"}, hidden)
    elif comp_type == ComponentType.sym_voltage_sensor and column == "u_measured":
        result = _try_voltage_comparison(component_id, sigma_multiplier)
    elif (comp_type == ComponentType.sym_power_sensor and column in ("p_measured", "q_measured")) or (
        comp_type == ComponentType.sym_current_sensor and column in ("i_measured", "i_angle_measured")
    ):
        result = _flow_comparison_graph(component_id, column, sigma_multiplier)
    if result is None:
        result = _create_attribute_graph(comp_type, component_id, column)
    return (*result[:2], retained_controls if retained_controls is not None else result[2])


def _has_retained_voltage_comparison(retained_selections) -> bool:
    """Enable sigma controls for retained voltage or power comparisons with uncertainty."""
    if not isinstance(retained_selections, list):
        return False
    output_data = get_output_data()
    if output_data is None:
        return False
    update_data = get_update_data()
    for selection in retained_selections:
        if not isinstance(selection, dict):
            continue
        group, column, sensor_id = selection.get("group"), selection.get("column"), selection.get("id")
        if not isinstance(sensor_id, int) or isinstance(sensor_id, bool):
            continue
        try:
            if group == ComponentType.sym_voltage_sensor.value and column == "u_measured":
                if ComponentType.node not in output_data or not _is_supported_node_output(
                    output_data[ComponentType.node]
                ):
                    continue
                comparison = get_symmetric_voltage_comparison(get_grid(), update_data, output_data, sensor_id)
            elif retained_uncertainty_integration.measurement_key(selection):
                comparison = _flow_reader(column)(get_grid(), update_data, output_data, sensor_id, column)
            else:
                continue
        except (ValueError, TypeError, KeyError, AttributeError, NotImplementedError):
            continue
        if comparison.sigma is not None:
            return True
    return False


def _is_supported_node_output(node_output: object) -> bool:
    """Check whether node output supports dense-batch voltage comparison."""
    if not isinstance(node_output, np.ndarray):
        return False

    if node_output.ndim != BATCH_DIMENSIONS:
        return False

    names = node_output.dtype.names
    if names is None or not {"id", "u"}.issubset(names):
        return False

    fields = node_output.dtype.fields
    return fields is not None and fields["u"][0].subdtype is None


def _is_dense_batch_array(component_data: Any) -> bool:
    """Whether the component uses a supported dense batch representation."""
    return isinstance(component_data, np.ndarray) and component_data.ndim == DENSE_BATCH_NDIM


def _require_explicit_ids(component_data: np.ndarray) -> None:
    """Reject dense batch arrays with implicit component IDs."""
    if component_data.dtype.names is None or "id" not in component_data.dtype.names:
        raise NotImplementedError("Batch data without explicit component IDs are not implemented.")


def _voltage_comparison_graph(sensor_id: int, sigma_multiplier: float | None):
    """Render a supported dense voltage comparison, preserving unsupported-data behavior."""
    output_data = get_output_data()
    if output_data is None or ComponentType.node not in output_data:
        return None
    node_output = output_data[ComponentType.node]
    if (
        not _is_dense_batch_array(node_output)
        or node_output.dtype.fields is None
        or "u" not in node_output.dtype.fields
        or node_output.dtype.fields["u"][0].subdtype is not None
    ):
        return None
    _require_explicit_ids(node_output)

    update_data = get_update_data()
    if update_data is not None and ComponentType.sym_voltage_sensor in update_data:
        sensor_updates = update_data[ComponentType.sym_voltage_sensor]
        if not _is_dense_batch_array(sensor_updates):
            return None
        _require_explicit_ids(sensor_updates)

    hidden = {"display": "none"}
    visible = {"display": "block"}
    if (
        not isinstance(sigma_multiplier, (int, float))
        or isinstance(sigma_multiplier, bool)
        or not np.isfinite(sigma_multiplier)
        or sigma_multiplier < 0
    ):
        return go.Figure(), hidden, visible

    try:
        comparison = get_symmetric_voltage_comparison(
            grid=get_grid(),
            update_data=update_data,
            output_data=output_data,
            sensor_id=sensor_id,
        )
        figure = _create_voltage_comparison_figure(comparison, sensor_id, float(sigma_multiplier))
    except (ValueError, TypeError, KeyError, AttributeError):
        return go.Figure(), hidden, visible
    return figure, visible, visible


def _try_voltage_comparison(sensor_id: int, sigma_multiplier: float | None):
    """Compatibility entry point for integrated retained-graph rendering."""
    return _voltage_comparison_graph(sensor_id, sigma_multiplier)


def _create_attribute_graph(comp_type: ComponentType, component_id: int, column: str):
    """Render a standard attribute graph without requiring a current network selection."""
    hidden = {"display": "none"}
    x_array, y_array = _get_y_data_for_cell_selection(comp_type, component_id, column)
    if x_array is None or y_array is None:
        return go.Figure(), hidden, hidden
    fig = go.Figure()
    if not add_attribute_traces(fig, x_array, y_array, column):
        return fig, hidden, hidden
    fig.update_layout(
        title=f"{comp_type.value} - {column} - id={component_id}",
        xaxis_title="Scenario Index",
        yaxis_title=column,
        template="plotly_white",
        hovermode="x unified",
        showlegend=False,
    )
    return fig, {"display": "block"}, hidden


@callback(
    Output("retained-graphs-container", "children"),
    *residuals.toolbar_outputs(),
    *residuals.picker_outputs(),
    Output("rendered-residual-picks", "data"),
    Input("retained-graph-selections", "data"),
    Input("retained-uncertainty-hidden", "data"),
    *[Input(f"toggle-{q}", "n_clicks") for q in residuals.QUANTITIES],
    *[Input(f"pick-{q}", "value") for q in residuals.QUANTITIES],
    State("combined-quantities", "data"),
    State("rendered-residual-picks", "data"),
    State("valid-sigma-multiplier", "data"),
)
def update_residual_toolbar(retained, hidden, *args):
    """Respond to a button press without losing other selected quantities."""
    return residuals.update_comparison(update_residual_workspace, callback_context, retained, hidden, args)


def update_residual_workspace(retained, hidden, selected, *args):
    """Synchronize each picker with the retained measurements."""
    return render_retained_workspace(retained, hidden, selected, args[-1], args[:-1])


def render_retained_workspace(retained_selections, hidden_diagnostics, selected, sigma_multiplier, choices=None):
    """Keep the combination choices in sync with the visible diagnostics."""
    prepared = _prepare_cards(retained_selections, sigma_multiplier, hidden_diagnostics)
    groups = residuals.group_residuals(prepared, get_grid()) if len(prepared) > 1 else {}
    options, active = residuals.group_options(groups, selected)
    overlays, combined, controls = residuals.select_residuals(
        groups, active, choices or [None] * len(residuals.QUANTITIES)
    )
    cards = overlays + retained_uncertainty_integration.render_cards(prepared, combined)
    return (cards, options, active, *controls) if choices is not None else (cards, options, active)


def render_retained_graphs(retained_selections, sigma_multiplier, hidden_diagnostics=None):
    """Render the default separate view."""
    return retained_uncertainty_integration.render_cards(
        _prepare_cards(retained_selections, sigma_multiplier, hidden_diagnostics), set()
    )


def _prepare_cards(retained_selections, sigma_multiplier, hidden_diagnostics):
    if not retained_selections:
        return []
    cards = []
    for index, selection in enumerate(retained_selections):
        if not isinstance(selection, dict):
            continue
        if not isinstance(selection.get("group"), str) or not isinstance(selection.get("column"), str):
            continue
        component_id = selection.get("id")
        if not isinstance(component_id, int) or isinstance(component_id, bool):
            continue
        figure, style, _ = cell_selection_graph(selection, sigma_multiplier)
        diagnostic = retained_uncertainty_integration.render_diagnostic(figure, style, selection, hidden_diagnostics)
        cards.append(
            retained_uncertainty_integration.PreparedCard(
                index, selection, figure, style, diagnostic, retained_uncertainty_integration.measurement_key(selection)
            )
        )
    return cards


def _get_y_data_for_cell_selection(
    comp_type: ComponentType, pgm_id: int, attr: str
) -> tuple[np.ndarray | None, np.ndarray | None]:
    """Extract an attribute from supported dense update or output data."""
    if attr.startswith(OUTPUT_PREFIX):
        attr = attr.removeprefix(OUTPUT_PREFIX)
        datasets = ((get_output_data(), False),)
    else:
        datasets = ((get_update_data(), True), (get_output_data(), False))

    for dataset, is_update in datasets:
        if dataset is None or comp_type not in dataset:
            continue

        component_data = dataset[comp_type]
        if not _is_dense_batch_array(component_data):
            continue

        names = component_data.dtype.names
        if names is None or "id" not in names or attr not in names:
            continue

        return get_attr_data_from_dataset(dataset, comp_type, attr, pgm_id, grid=get_grid() if is_update else None)

    return None, None


@callback(
    Output("active-uncertainty-diagnostic-container", "style"),
    Input("selected-selection-cell", "data"),
    Input("retained-graph-selections", "data"),
)
def hide_duplicate_active_uncertainty(_selected_cell, _retained_selections):
    """Use F14 as the only visible graph workspace, including F15 diagnostics."""
    return {"display": "none"}


@callback(
    Output("valid-sigma-multiplier", "data"),
    Input("sigma-multiplier", "value"),
    prevent_initial_call=True,
)
def store_valid_sigma_multiplier(value):
    """Keep the last valid non-negative sigma multiplier."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value) or value < 0:
        raise PreventUpdate
    return float(value)


@callback(
    Output({"type": "retained-sigma-comparison", "key": MATCH}, "figure"),
    Input("valid-sigma-multiplier", "data"),
    State({"type": "retained-sigma-comparison", "key": MATCH}, "id"),
)
def update_retained_sigma_bands(multiplier, graph_id):
    """Patch only the two bounds and legend of a retained comparison."""
    multiplier = store_valid_sigma_multiplier(multiplier)
    try:
        group, sensor_id, column = graph_id["key"].split("|")
        selection = {"group": group, "id": int(sensor_id), "column": column}
        if retained_uncertainty_integration.measurement_key(selection) != graph_id["key"]:
            raise PreventUpdate
        output_data = get_output_data()
        if output_data is None:
            raise PreventUpdate
        comparison: VoltageComparison | MeasurementComparison
        if group == ComponentType.sym_voltage_sensor.value:
            comparison = get_symmetric_voltage_comparison(get_grid(), get_update_data(), output_data, int(sensor_id))
        else:
            comparison = _flow_reader(column)(get_grid(), get_update_data(), output_data, int(sensor_id), column)
        if comparison.sigma is None or not np.any(np.isfinite(comparison.sigma)):
            raise PreventUpdate
        lower, upper = get_measurement_sigma_bounds(comparison, multiplier)
    except (AttributeError, KeyError, TypeError, ValueError, NotImplementedError) as exc:
        raise PreventUpdate from exc
    return uncertainty_callbacks.create_sigma_band_patch(lower, upper, multiplier)
