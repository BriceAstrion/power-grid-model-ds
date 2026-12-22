# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Visual styles for the measurement agreement panel."""

# Presentation constants.
# Match the existing component inspector where appropriate.
BORDER_COLOR = "#dee2e6"
HEADER_BACKGROUND = "#f1f3f5"
TEXT_COLOR = "#212529"
SECONDARY_TEXT_COLOR = "#495057"
VALUE_COLOR = "#084298"

BODY_FONT_SIZE = "1rem"
SUPPORTING_FONT_SIZE = "0.875rem"
BODY_LINE_HEIGHT = "1.5"

PANEL_PADDING = "12px"
CELL_PADDING = "10px"
SUMMARY_CELL_PADDING = "10px 8px"

TABLE_BORDER = f"1px solid {BORDER_COLOR}"


# General typography.
SUPPORTING_TEXT_STYLE = {
    "fontSize": SUPPORTING_FONT_SIZE,
    "lineHeight": BODY_LINE_HEIGHT,
    "color": SECONDARY_TEXT_COLOR,
}


# Outer panel.
# Avoid an additional border around the whole F13 section.
PANEL_STYLE = {
    "padding": PANEL_PADDING,
    "marginBottom": "18px",
    "minWidth": 0,
    "width": "100%",
    "boxSizing": "border-box",
}

FOOTNOTE_STYLE = {
    **SUPPORTING_TEXT_STYLE,
    "marginTop": "16px",
    "marginBottom": "0",
}

DROPDOWN_STYLE = {
    "width": "100%",
    "minWidth": 0,
    "fontSize": BODY_FONT_SIZE,
    "color": TEXT_COLOR,
}


# Summary table.
# Present compact descriptive statistics for the selected scenario.
SUMMARY_CONTAINER_STYLE = {
    "width": "100%",
    "maxWidth": "100%",
    "overflowX": "auto",
    "marginTop": "12px",
    "boxSizing": "border-box",
}

SUMMARY_TABLE_STYLE = {
    "width": "100%",
    "minWidth": "0",
    "tableLayout": "auto",
    "borderCollapse": "collapse",
    "fontSize": SUPPORTING_FONT_SIZE,
    "lineHeight": BODY_LINE_HEIGHT,
    "color": TEXT_COLOR,
}

SUMMARY_HEADER_CELL_STYLE = {
    "padding": "6px 4px",
    "backgroundColor": HEADER_BACKGROUND,
    "borderBottom": TABLE_BORDER,
    "textAlign": "center",
    "fontWeight": "600",
    "fontSize": SUPPORTING_FONT_SIZE,
    "whiteSpace": "normal",
    "overflowWrap": "normal",
}

SUMMARY_CELL_STYLE = {
    "padding": "6px 4px",
    "borderBottom": TABLE_BORDER,
    "textAlign": "left",
    "overflowWrap": "normal",
}


# Measurement details.
DETAILS_CONTAINER_STYLE = {
    "width": "100%",
    "minWidth": 0,
    "marginTop": "12px",
}


DETAILS_TABLE_STYLE = {
    "width": "100%",
    "borderCollapse": "collapse",
    "tableLayout": "fixed",
    "fontSize": BODY_FONT_SIZE,
    "lineHeight": BODY_LINE_HEIGHT,
    "color": TEXT_COLOR,
    "border": TABLE_BORDER,
    "borderRadius": "8px",
    "overflowWrap": "anywhere",
}

DETAILS_HEADER_CELL_STYLE = {
    "width": "50%",
    "padding": CELL_PADDING,
    "backgroundColor": HEADER_BACKGROUND,
    "borderBottom": TABLE_BORDER,
    "textAlign": "left",
    "fontWeight": "600",
    "overflowWrap": "anywhere",
}

DETAILS_ATTRIBUTE_CELL_STYLE = {
    "width": "50%",
    "padding": CELL_PADDING,
    "borderRight": TABLE_BORDER,
    "borderBottom": TABLE_BORDER,
    "verticalAlign": "top",
    "overflowWrap": "anywhere",
}

DETAILS_VALUE_CELL_STYLE = {
    "width": "50%",
    "padding": CELL_PADDING,
    "borderBottom": TABLE_BORDER,
    "verticalAlign": "top",
    "overflowWrap": "anywhere",
    "color": VALUE_COLOR,
}

SUMMARY_VALUE_CELL_STYLE = {
    **SUMMARY_CELL_STYLE,
    "color": VALUE_COLOR,
    "fontWeight": "600",
    "fontSize": "0.875rem",
    "textAlign": "center",
    "fontVariantNumeric": "tabular-nums",
}
