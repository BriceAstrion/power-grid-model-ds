# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Reusable measured-versus-calculated comparison figures."""

from dataclasses import dataclass

import numpy as np
import plotly.graph_objects as go

from power_grid_model_ds._core.visualizer.measurement_comparison import (
    MeasurementComparison,
    VoltageComparison,
    get_measurement_sigma_bounds,
    get_symmetric_voltage_angle_comparison,
    wrapped_angle_difference,
)


@dataclass(frozen=True)
class ComparisonPlotOptions:
    """Presentation settings and optional identification for a comparison."""

    title: str
    quantity: str
    unit: str
    sensor_id: int | None = None
    comparison_type: str | None = None
    measurement_attribute: str | None = None
    angular: bool = False


def _resolve_comparison_plot_options(
    options: ComparisonPlotOptions | None,
    title: str | None,
    quantity: str | None,
    unit: str | None,
) -> ComparisonPlotOptions:
    """Resolve and validate the two supported options APIs."""
    if options is None:
        if title is None or quantity is None or unit is None:
            raise TypeError("Provide ComparisonPlotOptions or title, quantity and unit")
        return ComparisonPlotOptions(title=title, quantity=quantity, unit=unit)

    if title is not None or quantity is not None or unit is not None:
        raise TypeError("Do not combine ComparisonPlotOptions with title, quantity or unit")
    return options


def _add_sigma_band(
    fig: go.Figure,
    comparison: VoltageComparison | MeasurementComparison,
    sigma_multiplier: float,
) -> None:
    """Add measurement-centred sigma traces to a figure."""
    lower, upper = get_measurement_sigma_bounds(comparison, sigma_multiplier)
    fig.add_trace(
        go.Scatter(
            x=comparison.scenario_indices,
            y=lower,
            mode="lines",
            line={"width": 0},
            showlegend=False,
            hoverinfo="skip",
            name="Lower sigma bound",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=comparison.scenario_indices,
            y=upper,
            mode="lines",
            line={"width": 0},
            fill="tonexty",
            fillcolor="rgba(100, 149, 237, 0.20)",
            name=f"Measurement +/- {sigma_multiplier:g} sigma",
            hoverinfo="skip",
        )
    )


def _create_measured_trace(
    comparison: VoltageComparison | MeasurementComparison,
    options: ComparisonPlotOptions,
) -> go.Scatter:
    """Create the measured trace, including angular hover details when needed."""
    trace = {
        "x": comparison.scenario_indices,
        "y": comparison.measured,
        "mode": "markers" if options.angular else "lines",
        "name": f"Measured {options.quantity}",
        "line": {"width": 2, "color": "royalblue"},
    }
    if options.angular:
        trace["customdata"] = wrapped_angle_difference(comparison.measured, comparison.estimated)
        trace["hovertemplate"] = (
            "Scenario %{x}<br>Measured %{y:.5f} rad"
            "<br>Wrapped measured - estimated %{customdata:.5f} rad<extra>%{fullData.name}</extra>"
        )
    return go.Scatter(**trace)


def _create_comparison_meta(
    comparison: VoltageComparison | MeasurementComparison,
    options: ComparisonPlotOptions,
    sigma,
    has_sigma: bool,
) -> dict:
    """Create optional uncertainty diagnostic metadata for the layout."""
    meta = {
        "comparison_type": options.comparison_type,
        "sensor_id": options.sensor_id,
    }
    if options.measurement_attribute is not None:
        meta["measurement_attribute"] = options.measurement_attribute
    if has_sigma:
        # Retain scenario-aligned inputs for the uncertainty diagnostic without changing sigma-band calculations.
        meta["scenario_indices"] = np.asarray(comparison.scenario_indices).tolist()
        meta["measured"] = np.asarray(comparison.measured).tolist()
        meta["estimated"] = np.asarray(comparison.estimated).tolist()
        meta["sigma"] = np.asarray(sigma).tolist()
    if sigma is None:
        meta["uncertainty_diagnostic_status"] = "sigma_missing"
    elif not has_sigma:
        meta["uncertainty_diagnostic_status"] = "sigma_nonfinite"
    return meta


def create_measurement_comparison_figure(  # noqa: PLR0913  # pylint: disable=too-many-arguments
    comparison: VoltageComparison | MeasurementComparison,
    options: ComparisonPlotOptions | None = None,
    sigma_multiplier: float = 3.0,
    *,
    title: str | None = None,
    quantity: str | None = None,
    unit: str | None = None,
    estimated_label: str = "Calculated",
) -> go.Figure:
    """Plot measured and calculated series, optionally with measurement-centred sigma bands.

    Supports both the existing keyword-based API and ComparisonPlotOptions.
    """
    if not np.isfinite(sigma_multiplier) or sigma_multiplier < 0:
        raise ValueError("Sigma multiplier must be finite and non-negative")

    options = _resolve_comparison_plot_options(options, title, quantity, unit)
    sigma = comparison.sigma
    has_sigma = sigma is not None and bool(np.any(np.isfinite(sigma)))
    fig = go.Figure()

    if has_sigma:
        _add_sigma_band(fig, comparison, sigma_multiplier)

    fig.add_trace(_create_measured_trace(comparison, options))
    fig.add_trace(
        go.Scatter(
            x=comparison.scenario_indices,
            y=comparison.estimated,
            mode="markers" if options.angular else "lines",
            name=f"{estimated_label} {options.quantity}",
            line={"width": 2, "color": "darkorange", "dash": "dash"},
        )
    )

    layout = {
        "title": options.title,
        "xaxis_title": "Scenario Index",
        "yaxis_title": (
            f"{options.quantity.capitalize()} ({options.unit})" if options.unit else options.quantity.capitalize()
        ),
        "template": "plotly_white",
        "hovermode": "x unified",
        "showlegend": True,
    }

    if options.sensor_id is not None and options.comparison_type is not None:
        layout["meta"] = _create_comparison_meta(comparison, options, sigma, has_sigma)

    fig.update_layout(**layout)
    return fig


def create_angle_figure(grid, updates, output, sensor_id: int) -> go.Figure | None:
    """Compare voltage angles without using voltage magnitude uncertainty."""
    comparison = get_symmetric_voltage_angle_comparison(grid, updates, output, sensor_id)
    if comparison is None:
        return None
    return create_measurement_comparison_figure(
        comparison,
        ComparisonPlotOptions(
            title=f"sym_voltage_sensor - voltage angle comparison - id={sensor_id}",
            quantity="voltage angle",
            unit="rad",
            sensor_id=sensor_id,
            comparison_type="sym_voltage_sensor",
            measurement_attribute="u_angle_measured",
            angular=True,
        ),
    )
