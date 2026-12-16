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
    wrapped_angle_difference,
)


@dataclass(frozen=True)
class ComparisonPlotOptions:
    """Presentation settings for a measurement comparison."""

    title: str
    quantity: str
    unit: str
    sensor_id: int | None = None
    comparison_type: str | None = None
    measurement_attribute: str | None = None
    angular: bool = False


def create_measurement_comparison_figure(
    comparison: VoltageComparison | MeasurementComparison,
    options: ComparisonPlotOptions,
    sigma_multiplier: float = 3.0,
) -> go.Figure:
    """Plot measured and calculated values with optional sigma bands."""
    if not np.isfinite(sigma_multiplier) or sigma_multiplier < 0:
        raise ValueError("Sigma multiplier must be finite and non-negative")

    sigma = comparison.sigma
    has_sigma = sigma is not None and np.any(np.isfinite(sigma))

    fig = go.Figure()

    if sigma is not None and has_sigma:
        finite_sigma = np.where(np.isfinite(sigma), sigma, np.nan)
        lower = comparison.measured - sigma_multiplier * finite_sigma
        upper = comparison.measured + sigma_multiplier * finite_sigma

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

    measured_trace = {
        "x": comparison.scenario_indices,
        "y": comparison.measured,
        "mode": "markers" if options.angular else "lines",
        "name": f"Measured {options.quantity}",
        "line": {"width": 2, "color": "royalblue"},
    }
    if options.angular:
        measured_trace["customdata"] = wrapped_angle_difference(comparison.measured, comparison.estimated)
        measured_trace["hovertemplate"] = (
            "Scenario %{x}<br>Measured %{y:.5f} rad"
            "<br>Wrapped measured - estimated %{customdata:.5f} rad<extra>%{fullData.name}</extra>"
        )

    fig.add_trace(go.Scatter(**measured_trace))
    fig.add_trace(
        go.Scatter(
            x=comparison.scenario_indices,
            y=comparison.estimated,
            mode="markers" if options.angular else "lines",
            name=f"Calculated {options.quantity}",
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
        meta = {
            "comparison_type": options.comparison_type,
            "sensor_id": options.sensor_id,
        }

        if options.measurement_attribute is not None:
            meta["measurement_attribute"] = options.measurement_attribute

        if sigma is not None and has_sigma:
            # Preserve aligned source data for the uncertainty diagnostic.
            meta["scenario_indices"] = comparison.scenario_indices.tolist()
            meta["measured"] = comparison.measured.tolist()
            meta["estimated"] = comparison.estimated.tolist()
            meta["sigma"] = sigma.tolist()

        # Preserve the reason the uncertainty diagnostic cannot be shown.
        # The numerical diagnostic is still calculated only when usable sigma exists.
        if sigma is None:
            meta["uncertainty_diagnostic_status"] = "sigma_missing"
        elif not has_sigma:
            meta["uncertainty_diagnostic_status"] = "sigma_nonfinite"

        layout["meta"] = meta

    fig.update_layout(**layout)
    return fig
