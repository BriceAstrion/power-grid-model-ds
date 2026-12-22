# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Plot scalar and multi-series component attributes."""

import numpy as np
import plotly.graph_objects as go

SCALAR_ARRAY_DIMENSIONS = 2
PHASE_COLORS = ("red", "green", "blue")


def add_attribute_traces(
    fig: go.Figure,
    x_array: np.ndarray,
    y_array: np.ndarray,
    column_id: str,
) -> bool:
    """Add scalar or multi-series traces without assuming exactly three phases."""
    x_values = np.asarray(x_array)
    y_values = np.asarray(y_array)

    if x_values.ndim != 1 or x_values.size == 0:
        return False

    if y_values.ndim == 1:
        if y_values.size != x_values.size:
            return False

        fig.add_trace(
            go.Scatter(
                x=x_values,
                y=y_values,
                mode="lines",
                line={"width": 2},
            )
        )
        return True

    if y_values.ndim != SCALAR_ARRAY_DIMENSIONS or y_values.shape[0] != x_values.size or y_values.shape[1] == 0:
        return False

    for index in range(y_values.shape[1]):
        color = PHASE_COLORS[index % len(PHASE_COLORS)]
        fig.add_trace(
            go.Scatter(
                x=x_values,
                y=y_values[:, index],
                mode="lines",
                line={"width": 2, "color": color},
                name=f"{column_id}_phase_{index}",
            )
        )

    return True
