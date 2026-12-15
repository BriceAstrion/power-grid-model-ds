# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

from dash import Input, Output, State, callback, html
from dash.exceptions import PreventUpdate
from power_grid_model import ComponentType

from power_grid_model_ds._core.visualizer import server_state
from power_grid_model_ds._core.visualizer.electrical_quantity_legend import (
    QUANTITY_LABELS,
    build_electrical_legend,
    display_number,
    display_options,
    display_scale,
)
from power_grid_model_ds._core.visualizer.electrical_quantity_styling import (
    apply_electrical_colors,
    clear_electrical_colors,
    supports_signed_scale,
)
from power_grid_model_ds._core.visualizer.electrical_quantity_utils import (
    extract_scenario_values,
    get_scenario_count,
)
from power_grid_model_ds._core.visualizer.electrical_uncertainty import (
    DERIVED_QUANTITIES,
    extract_uncertainty_relative_values,
    get_available_electrical_quantities,
)
from power_grid_model_ds._core.visualizer.layout.cytoscape_styling import BRANCH_WIDTH, NODE_SIZE
from power_grid_model_ds._core.visualizer.layout.header_config import LayoutOptions
from power_grid_model_ds._core.visualizer.layout.layout_config import layout_with_config
from power_grid_model_ds._core.visualizer.parsing_utils import filter_out_appliances
from power_grid_model_ds._core.visualizer.styling_classification import StyleClass
from power_grid_model_ds._core.visualizer.typing import STYLESHEET


@callback(
    Output("stylesheet-store", "data", allow_duplicate=True),
    Output("cytoscape-graph", "stylesheet", allow_duplicate=True),
    Input("node-scale-input", "value"),
    Input("edge-scale-input", "value"),
    State("stylesheet-store", "data"),
    prevent_initial_call=True,
)
def scale_elements(
    node_scale: float,
    edge_scale: float,
    stylesheet: STYLESHEET,
) -> tuple[STYLESHEET, STYLESHEET]:
    """Callback to scale the elements of the graph."""
    if stylesheet is None:
        raise PreventUpdate

    new_stylesheet = stylesheet.copy()

    for selector, new_style in [
        (f".{StyleClass.BRANCH.value}", {"width": BRANCH_WIDTH * edge_scale}),
        (
            f".{StyleClass.NODE.value}",
            {
                "height": NODE_SIZE * node_scale,
                "width": NODE_SIZE * node_scale,
            },
        ),
        (
            f".{StyleClass.APPLIANCE_GHOST_NODE.value}",
            {
                "height": NODE_SIZE * node_scale * 0.25,
                "width": NODE_SIZE * node_scale * 0.25,
            },
        ),
        (
            f".{StyleClass.GENERATING_APPLIANCE.value}",
            {"width": BRANCH_WIDTH * edge_scale * 0.5},
        ),
        (
            f".{StyleClass.LOADING_APPLIANCE.value}",
            {"width": BRANCH_WIDTH * edge_scale * 0.5},
        ),
    ]:
        new_stylesheet.append(
            {
                "selector": selector,
                "style": new_style,
            }
        )

    return new_stylesheet, new_stylesheet


@callback(
    Output("cytoscape-graph", "layout"),
    Input("dropdown-update-layout", "value"),
    State("source-available-store", "data"),
    prevent_initial_call=True,
)
def update_layout(layout: str, source_available: bool):
    """Callback to update the layout of the graph."""
    if not layout:
        raise PreventUpdate

    layout_config = layout_with_config(
        LayoutOptions(layout),
        source_available,
    )
    layout_config.update({"animate": True})
    return layout_config


@callback(
    Output("cytoscape-graph", "stylesheet", allow_duplicate=True),
    Input("show-arrows", "value"),
    State("cytoscape-graph", "stylesheet"),
    prevent_initial_call=True,
)
def update_arrows(show_arrows, current_stylesheet):
    """Callback to update the arrow style of edges in the graph."""
    selectors = [rule["selector"] for rule in current_stylesheet]
    index = selectors.index(f".{StyleClass.BRANCH.value}")
    edge_style = current_stylesheet[index]["style"]

    edge_style["target-arrow-shape"] = "triangle" if show_arrows else "none"
    return current_stylesheet


@callback(
    Output("show-appliances-store", "data"),
    Input("show-appliances", "value"),
)
def update_appliance_visibility(show_appliances):
    """Store appliance visibility independently of electrical colouring."""
    return bool(show_appliances)


@callback(
    Output("electrical-quantity-dropdown", "options"),
    Output("electrical-quantity-dropdown", "value"),
    Output("electrical-quantity-dropdown", "disabled"),
    Input("electrical-component-dropdown", "value"),
    State("electrical-available-attributes", "data"),
)
def update_electrical_attributes(component, available_attributes):
    """Offer available scalar electrical quantities of the selected component."""
    attributes = (available_attributes or {}).get(component, [])
    options = [
        {
            "label": name,
            "title": QUANTITY_LABELS.get(name, (name, ""))[0],
            "value": name,
        }
        for name in attributes
    ]
    return options, None, not bool(options)


def _scenario_validation_message(value, count):
    """Return a warning for invalid user input, or None when valid."""
    if not count:
        return None
    if value is None or value == "":
        return f"Enter a whole-number scenario between 1 and {count}."
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return f"Enter a whole-number scenario between 1 and {count}."
    if not float(value).is_integer():
        return f"Scenario must be a whole number between 1 and {count}."
    if not 1 <= value <= count:
        return f"Scenario {int(value)} does not exist. Available scenarios: 1-{count}."
    return None


@callback(
    Output("electrical-scenario-warning", "style"),
    Output("electrical-scenario-warning-text", "children"),
    Input("electrical-scenario-input", "value"),
    State("electrical-scenario-count", "data"),
)
def update_scenario_warning(value, scenario_count):
    """Show a floating warning only when a nonempty scenario is invalid."""
    if value is None or value == "":
        return {"display": "none"}, ""
    message = _scenario_validation_message(value, scenario_count)
    return ({"display": "none"} if message is None else {"display": "block"}), message or ""


@callback(
    Output("electrical-unit", "options"),
    Output("electrical-unit", "value"),
    Output("electrical-unit", "disabled"),
    Input("electrical-quantity-dropdown", "value"),
)
def update_units(quantity):
    """Reset incompatible units when the attribute changes."""
    options = list(display_options(quantity))
    if not options:
        return (["Unitless"], "Unitless", True) if quantity else ([], None, True)
    return [{"label": "Ratio" if unit == "ratio" else unit, "value": unit} for unit in options], options[0], False


@callback(Output("residual-controls", "hidden"), Input("electrical-quantity-dropdown", "value"))
def residual_controls(quantity):
    """Show the scale choice for power and residuals."""
    return not supports_signed_scale(quantity)


def _scenario_values(output_data, component, quantity, scenario_number):
    """Read the selected output or derive its uncertainty-relative value."""
    component_type = ComponentType(component)
    scenario_index = int(scenario_number) - 1
    residual = DERIVED_QUANTITIES.get((component_type, quantity))
    if residual is None:
        values = extract_scenario_values(output_data, component_type, quantity, scenario_index)
    else:
        values = extract_uncertainty_relative_values(
            server_state.get_grid(),
            server_state.get_update_data(),
            output_data,
            (component_type, residual),
            scenario_index,
        )
    return values


def _format_terminal_values(colored_elements, quantity, display_unit):
    """Use the same unit for selected terminals and the legend."""
    unit, factor = display_scale(quantity, display_unit)
    for element in colored_elements:
        for side in ("from", "to"):
            reading = element["data"].get(f"{side}_reading")
            if reading:
                number = display_number(reading.get("electrical_value"), factor)
                reading["display"] = f"{number} {unit}".strip() if number != "N/A" else "Unavailable"


@callback(
    output=[Output("cytoscape-graph", "elements"), Output("electrical-quantity-legend", "children")],
    inputs={
        "show_appliances": Input("show-appliances-store", "data"),
        "component": Input("electrical-component-dropdown", "value"),
        "quantity": Input("electrical-quantity-dropdown", "value"),
        "scenario_number": Input("electrical-scenario-input", "value"),
        "mode": Input("residual-mode", "value"),
        "display_unit": Input("electrical-unit", "value"),
        "parsed_elements": State("parsed-elements-store", "data"),
    },
)
def update_appliances(  # pylint: disable=too-many-arguments  # noqa: PLR0913
    show_appliances, component, quantity, scenario_number, parsed_elements, *, display_unit=None, mode="absolute"
):
    """Colour a selected component's electrical quantity for a one-based scenario."""
    if parsed_elements is None:
        raise PreventUpdate

    elements = list(parsed_elements.values()) if show_appliances else filter_out_appliances(parsed_elements.values())
    if not component or not quantity:
        return clear_electrical_colors(elements), ""
    if scenario_number is None:
        return clear_electrical_colors(elements), "Select a scenario to display electrical values."

    output_data = server_state.get_output_data()
    if quantity not in get_available_electrical_quantities(output_data).get(component, []):
        return clear_electrical_colors(elements), "The selected attribute is unavailable."

    scenario_count = get_scenario_count(output_data)
    if _scenario_validation_message(scenario_number, scenario_count) is not None:
        return clear_electrical_colors(elements), f"Enter a scenario between 1 and {scenario_count}."

    values = _scenario_values(output_data, component, quantity, scenario_number)
    colored_elements, summary = apply_electrical_colors(elements, component, values, quantity, mode=mode)
    _format_terminal_values(colored_elements, quantity, display_unit)
    return colored_elements, build_electrical_legend(
        mode=mode,
        display_unit=display_unit,
        scenario_index=int(scenario_number) - 1,
        summary=summary,
        quantity=quantity,
        component_group=component,
    )


@callback(
    Output("terminal-readings", "children"),
    Input("cytoscape-graph", "selectedEdgeData"),
    Input("cytoscape-graph", "elements"),
)
def selected_terminal_readings(selected, elements):
    """Read fresh results when a selected edge survives a scenario change."""
    selected_ids = {edge["id"] for edge in selected or []}
    rows = []
    for element in elements or []:
        data = element["data"]
        if data.get("id") not in selected_ids:
            continue
        ends = [
            _terminal_detail(data, side, node)
            for side, node in (("from", "source"), ("to", "target"))
            if data.get(f"{side}_reading")
        ]
        if ends:
            rows.append(
                html.Div(
                    [
                        html.Strong(f"Branch {data['id']}"),
                        html.Span("Signed readings", className="terminal-sensor"),
                        *ends,
                    ],
                    className="branch-readings",
                )
            )
    return rows


def _terminal_detail(data, side, node):
    """Match the swatch to the same branch end shown in the network."""
    reading = data[f"{side}_reading"]
    return html.Div(
        [
            html.Span(className="terminal-swatch", style={"backgroundColor": data[f"{side}_color"]}),
            html.Span(f"{side.title()} node {data[node]}"),
            html.Span(f"Sensor {reading['sensor']}", className="terminal-sensor"),
            html.Strong(reading["display"]),
        ],
        className="terminal-detail",
    )
