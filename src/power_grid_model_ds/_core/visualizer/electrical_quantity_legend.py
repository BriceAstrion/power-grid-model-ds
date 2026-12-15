# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Build the electrical quantity legend displayed above the graph."""

from math import degrees

from dash import html

from power_grid_model_ds._core.visualizer.electrical_quantity_styling import (
    SENSOR_GROUPS,
    colour_scale,
    supports_signed_scale,
)

# Electrical quantity labels and units follow the PGM output schema.
# https://power-grid-model.readthedocs.io/en/stable/user_manual/components.html
QUANTITY_LABELS = {
    # Node quantities
    "u_pu": ("Voltage magnitude", "p.u."),
    "u": ("Voltage magnitude", "V"),
    "u_angle": ("Voltage angle", "rad"),
    # Power and current quantities
    "p": ("Active power", "W"),
    "q": ("Reactive power", "var"),
    "i": ("Current magnitude", "A"),
    "s": ("Apparent power", "VA"),
    "pf": ("Power factor", ""),
    # Branch quantities
    "loading": ("Relative loading", ""),
    "p_from": ("Active power - from side", "W"),
    "q_from": ("Reactive power - from side", "var"),
    "i_from": ("Current magnitude - from side", "A"),
    "s_from": ("Apparent power - from side", "VA"),
    "p_to": ("Active power - to side", "W"),
    "q_to": ("Reactive power - to side", "var"),
    "i_to": ("Current magnitude - to side", "A"),
    "s_to": ("Apparent power - to side", "VA"),
    # Three-winding transformer quantities
    "loading_1": ("Loading - winding 1", ""),
    "loading_2": ("Loading - winding 2", ""),
    "loading_3": ("Loading - winding 3", ""),
    "p_1": ("Active power - winding 1", "W"),
    "q_1": ("Reactive power - winding 1", "var"),
    "i_1": ("Current magnitude - winding 1", "A"),
    "s_1": ("Apparent power - winding 1", "VA"),
    "p_2": ("Active power - winding 2", "W"),
    "q_2": ("Reactive power - winding 2", "var"),
    "i_2": ("Current magnitude - winding 2", "A"),
    "s_2": ("Apparent power - winding 2", "VA"),
    "p_3": ("Active power - winding 3", "W"),
    "q_3": ("Reactive power - winding 3", "var"),
    "i_3": ("Current magnitude - winding 3", "A"),
    "s_3": ("Apparent power - winding 3", "VA"),
    # Derived uncertainty-relative discrepancies
    "u_residual_over_sigma": ("Voltage magnitude discrepancy / sigma", ""),
    "p_residual_over_sigma": ("Active power discrepancy / sigma", ""),
    "q_residual_over_sigma": ("Reactive power discrepancy / sigma", ""),
    # State-estimation sensor residuals
    "u_residual": ("Voltage magnitude residual", "V"),
    "u_angle_residual": ("Voltage angle residual", "rad"),
    "p_residual": ("Active power residual", "W"),
    "q_residual": ("Reactive power residual", "var"),
    "i_residual": ("Current magnitude residual", "A"),
    "i_angle_residual": ("Current angle residual", "rad"),
}


# Factors convert PGM output to display values. Colour mapping uses the raw data.
POWER_PREFIXES = {"": 1.0, "k": 1e-3, "M": 1e-6}
UNIT_FACTORS = {
    unit: {prefix + unit: factor for prefix, factor in POWER_PREFIXES.items()} for unit in ("W", "var", "VA", "V")
}
UNIT_FACTORS.update(
    {
        "A": {"A": 1.0, "kA": 1e-3},
        "rad": {"rad": 1.0, "°": degrees(1.0)},
        "p.u.": {"p.u.": 1.0, "%": 100.0},
        "ratio": {"ratio": 1.0, "%": 100.0},
    }
)


def display_options(quantity: str) -> dict[str, float]:
    """Only offer units compatible with the selected scalar output."""
    unit = QUANTITY_LABELS.get(quantity, ("", ""))[1]
    if quantity in {"loading", "loading_1", "loading_2", "loading_3"}:
        unit = "ratio"
    return UNIT_FACTORS.get(unit, {})


def display_scale(quantity, requested):
    """Choose one scale for all visible values, including negative residuals."""
    options = display_options(quantity)
    if requested in options:
        return requested, options[requested]
    native = QUANTITY_LABELS.get(quantity, ("", ""))[1]
    return native, 1.0


SMALL_VALUE = 0.01
LARGE_VALUE = 1_000


def display_number(value, factor):
    """Keep small residuals visible even when the display unit is large."""
    if value is None:
        return "N/A"
    scaled = value * factor
    if 0 < abs(scaled) < SMALL_VALUE:
        return f"{scaled:.3g}"
    if abs(scaled) >= LARGE_VALUE:
        return f"{scaled:,.0f}"
    return f"{scaled:,.3f}".rstrip("0").rstrip(".")


def _rgb_to_hex(color: tuple[int, int, int]) -> str:
    """Convert an RGB tuple to a CSS hexadecimal colour."""
    return f"#{color[0]:02X}{color[1]:02X}{color[2]:02X}"


def _tick_labels(lower, upper, factor):
    """Increase precision only when neighbouring marks would look identical."""
    ticks = [lower, *(lower + (upper - lower) * step / 4 for step in (1, 2, 3)), upper]
    labels = [display_number(tick, factor) for tick in ticks]
    if lower == upper or len(set(labels)) == len(ticks):
        return labels, 0
    for digits in range(5, 18):
        labels = [f"{tick * factor:,.{digits}g}" for tick in ticks]
        if len(set(labels)) == len(ticks):
            return labels, digits
    return labels, 17


def _legend_values(quantity, display_unit, summary):
    """Avoid identical rounded labels for distinct scale endpoints."""
    minimum = summary.get("minimum")
    maximum = summary.get("maximum")

    unit, factor = display_scale(quantity, display_unit)
    low = display_number(minimum, factor)
    high = display_number(maximum, factor)
    if display_unit is None and quantity == "loading":
        low, high = (f"{value:.4f}" if value is not None else "N/A" for value in (minimum, maximum))
    if minimum is not None and maximum is not None and minimum != maximum:
        ticks, precision = _tick_labels(minimum, maximum, factor)
        if precision:
            low, high = ticks[0], ticks[-1]
    return unit, low, high


def _scale_bar(quantity, display_unit, summary, mode):
    """Label the scale separately when zero extends beyond the observed values."""
    lower, upper, stops = colour_scale(quantity, summary["minimum"], summary["maximum"], mode)
    unit, factor = display_scale(quantity, display_unit)
    if lower == upper:
        return html.Span(f"One distinct value on this scale ({display_number(lower, factor)} {unit}).")
    ticks, precision = _tick_labels(lower, upper, factor)
    colours = ", ".join(_rgb_to_hex(stop) for stop in stops)
    children = [
        html.Div(
            className="electrical-scale-bar",
            role="img",
            tabIndex=0,
            **{
                "aria-label": f"Colour scale from {ticks[0]} to {ticks[-1]} {unit}. Use arrow keys.",
                "data-low": str(lower * factor),
                "data-high": str(upper * factor),
                "data-unit": unit,
                "data-precision": str(precision),
                "data-whole-threshold": str(LARGE_VALUE),
            },
            style={"background": f"linear-gradient(to right, {colours})"},
        )
    ]
    children.append(html.Div([html.Span(tick) for tick in ticks], className="electrical-scale-endpoints"))
    note = "Scale based on visible results in this scenario."
    if supports_signed_scale(quantity):
        if mode == "signed":
            note = "Scale centred on zero using the largest visible magnitude. Red indicates negative, green positive."
        else:
            width = display_number(upper - lower, factor)
            note = f"Range width {width} {unit} · Scale based on visible magnitudes in this scenario."
    children.append(html.Div(note, className="scale-range-note"))
    return html.Div(children, className="heatmap-scale")


def _scale_guidance(quantity, component_group, mode):
    notes = []
    if mode == "signed" and supports_signed_scale(quantity):
        notes.append("Negative values run from orange to red. White marks zero and green marks positive values.")
    else:
        notes.append("Purple marks the minimum and red the maximum. A small difference can span the full scale.")
    if quantity.endswith("_residual"):
        notes.append("Residuals compare measured and calculated values. They do not measure branch loading or losses.")
    if component_group.endswith("power_sensor"):
        notes.append(
            "With one measured end, both strokes show its colour. With two, look from From to To. "
            "The left stroke shows From and the right shows To. "
            "Select the branch to see signed readings."
        )
    if component_group in SENSOR_GROUPS:
        notes.append("At each location the largest absolute available result is shown. Ties use the lowest sensor ID.")
    notes.append("Grey indicates missing results. Colours alone do not establish whether a value is acceptable.")
    return html.Details(
        [
            html.Summary([html.I(className="fas fa-chevron-right"), "How to read the scale"]),
            html.P(" ".join(notes), className="electrical-legend-note"),
        ]
    )


def build_electrical_legend(  # pylint: disable=too-many-arguments  # noqa: PLR0913
    scenario_index: int,
    minimum: float | None = None,
    maximum: float | None = None,
    missing_count: int = 0,
    *,
    summary: dict[str, float | int | None] | None = None,
    quantity: str = "u_pu",
    component_group: str = "node",
    display_unit: str | None = None,
    mode: str = "absolute",
) -> html.Div:
    """Create a labelled legend for the selected electrical quantity."""
    if summary is None:
        summary = {"minimum": minimum, "maximum": maximum, "missing_count": missing_count}
    missing_count = int(summary.get("missing_count") or 0)
    quantity_label = QUANTITY_LABELS.get(quantity, (quantity, ""))[0]
    unit, low, high = _legend_values(quantity, display_unit, summary)
    unit_suffix = f" ({unit})" if unit else ""

    content = [
        html.H3(
            f"{quantity_label}{unit_suffix} · Scenario {scenario_index + 1}",
            className="electrical-legend-title",
        ),
        _statistics(low, high, missing_count),
    ]

    if low != "N/A" and high != "N/A":
        content.append(_scale_bar(quantity, display_unit, summary, mode))
    else:
        content.append(html.Span("No values available for this selection."))
    content.append(_scale_guidance(quantity, component_group, mode))

    return html.Div(
        content,
        className="electrical-legend-content",
    )


def _statistics(low, high, missing_count):
    return html.Div(
        [
            html.Div(
                [
                    html.Span(label, className="electrical-stat-label"),
                    html.Strong(value, className="electrical-stat-value"),
                ],
                className="electrical-stat",
            )
            for label, value in (("Maximum", high), ("Minimum", low), ("Missing values", str(missing_count)))
        ],
        className="electrical-legend-statistics",
    )
