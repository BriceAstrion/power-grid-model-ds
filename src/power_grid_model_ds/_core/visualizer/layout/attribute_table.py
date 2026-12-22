# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Build the component inspector table and its filter controls."""

from typing import Any
from urllib.parse import quote

from dash import dcc, html

from power_grid_model_ds._core.visualizer.attribute_records import OUTPUT_PREFIX, base_rows
from power_grid_model_ds.arrays import IdArray

# AG Grid-style narrowing horizontal bars, used only in the attribute inspector.
_FILTER_ICON = "data:image/svg+xml," + quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
    'fill="none" stroke="#444" stroke-width="2.2" stroke-linecap="square">'
    '<path d="M3 6H21 M7 12H17 M10 18H14"/></svg>'
)
_BORDER_STYLE = "1px solid #dee2e6"
_OPERATORS = [
    {"label": "Equals (=)", "value": "="},
    {"label": "Not equal (!=)", "value": "!="},
    {"label": "Greater than (>)", "value": ">"},
    {"label": "Less than (<)", "value": "<"},
    {"label": "Contains", "value": "contains"},
]


FILTER_POPUP_STYLE = {
    "display": "none",
    "position": "absolute",
    "right": "0",
    "top": "100%",
    "zIndex": 20,
    "padding": "10px",
    "backgroundColor": "white",
    "border": _BORDER_STYLE,
    "boxShadow": "0 2px 8px #0002",
}


def _attribute_row(attribute: str, group: str) -> html.Div:
    """Build one attribute row with a filter popup controlled by Dash."""
    return html.Div(
        [
            html.Div(
                [
                    html.Span(
                        f"Output: {attribute.removeprefix(OUTPUT_PREFIX)}"
                        if attribute.startswith(OUTPUT_PREFIX)
                        else attribute,
                        style={"overflowWrap": "anywhere"},
                    ),
                    html.Div(
                        [
                            html.Button(
                                html.Img(src=_FILTER_ICON, alt="", style={"width": "16px", "height": "16px"}),
                                id={"type": "attribute-filter-toggle", "group": group, "attribute": attribute},
                                n_clicks=0,
                                type="button",
                                title=f"Filter {attribute}",
                                **{"aria-label": f"Filter {attribute}"},  # type: ignore[arg-type]
                                style={
                                    "display": "flex",
                                    "alignItems": "center",
                                    "justifyContent": "center",
                                    "cursor": "pointer",
                                    "width": "22px",
                                    "height": "24px",
                                    "border": "none",
                                    "background": "transparent",
                                    "padding": "0",
                                },
                            ),
                            html.Div(
                                [
                                    dcc.Dropdown(
                                        id={
                                            "type": "attribute-filter-operator",
                                            "group": group,
                                            "attribute": attribute,
                                        },
                                        options=_OPERATORS,
                                        value="=",
                                        clearable=False,
                                        style={"minWidth": "145px"},
                                    ),
                                    dcc.Input(
                                        id={
                                            "type": "attribute-filter-value",
                                            "group": group,
                                            "attribute": attribute,
                                        },
                                        type="text",
                                        placeholder="Filter value",
                                        debounce=True,
                                        style={"width": "145px", "marginTop": "6px"},
                                    ),
                                ],
                                id={"type": "attribute-filter-popup", "group": group, "attribute": attribute},
                                style=FILTER_POPUP_STYLE.copy(),
                            ),
                        ],
                        style={"position": "relative"},
                    ),
                ],
                style={
                    "display": "flex",
                    "justifyContent": "space-between",
                    "alignItems": "center",
                    "gap": "8px",
                    "minWidth": "0",
                    "padding": "10px",
                    "borderRight": _BORDER_STYLE,
                },
            ),
            html.Div(
                id={"type": "attribute-values", "group": group, "attribute": attribute},
                style={"minWidth": "0", "padding": "10px", "overflowWrap": "anywhere"},
            ),
        ],
        style={
            "display": "grid",
            "gridTemplateColumns": "minmax(0, 1fr) minmax(0, 1fr)",
            "borderBottom": _BORDER_STYLE,
            "alignItems": "stretch",
        },
    )


def attribute_table(array_data: IdArray, group: str, records: list[dict[str, Any]] | None = None) -> html.Div:
    """Preserve the integrated inspector and expose scenario-effective attributes."""
    if records is None:
        records = base_rows(array_data)
    attributes = list(array_data.columns)
    attributes.extend(sorted({key for record in records for key in record if key.startswith(OUTPUT_PREFIX)}))
    attribute_rows = [_attribute_row(attribute, group) for attribute in attributes]
    return html.Div(
        [
            dcc.Store(id={"type": "attribute-records", "group": group}, data=records),
            html.Div(
                [html.Strong("Attribute"), html.Strong("Value")],
                style={
                    "display": "grid",
                    "gridTemplateColumns": "1fr 1fr",
                    "padding": "10px",
                    "backgroundColor": "#f8f9fa",
                    "borderBottom": _BORDER_STYLE,
                },
            ),
            *attribute_rows,
        ],
        id={"type": "selection-inspector", "group": group},
        style={"border": _BORDER_STYLE, "borderRadius": "8px", "marginBottom": "16px"},
    )
