# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Optional branch colours based on the grid's existing feeder assignments."""

import re
from collections.abc import Mapping
from colorsys import hls_to_rgb
from numbers import Integral

from dash import html

from power_grid_model_ds import Grid
from power_grid_model_ds._core.model.constants import EMPTY_ID

FeederColors = bool | Mapping[int, str]
_PALETTE = ("#69D8FF", "#FFA96C", "#65E4AC", "#E1ABFF", "#FF8FA7", "#F8E77D")
FEEDER_CLASS = "feeder-coloured"


def _automatic(index: int) -> str:
    if index < len(_PALETTE):
        return _PALETTE[index]
    rgb = hls_to_rgb((index * 0.381966) % 1, 0.72, 0.86)
    return "#" + "".join(f"{round(channel * 255):02X}" for channel in rgb)


def assign_feeders(elements, grid: Grid, colors: FeederColors) -> None:
    """Annotate fresh display elements only. Never infer feeder membership across a switch."""
    if colors is False:
        return
    if not isinstance(colors, (bool, Mapping)):
        raise TypeError("Use True, False or a feeder ID to colour mapping")
    overrides = {} if isinstance(colors, bool) else colors
    for key, value in overrides.items():
        if isinstance(key, bool) or not isinstance(key, Integral) or int(key) == int(EMPTY_ID):
            raise ValueError("Feeder IDs must be integer identifiers")
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("Expected a #RRGGBB colour for each feeder")
    assigned = {
        str(branch): int(feeder)
        for array in grid.branch_arrays
        for branch, feeder in zip(array.id, array.feeder_branch_id, strict=True)
        if int(feeder) != int(EMPTY_ID)
    }
    ids = sorted(set(assigned.values()))
    palette = {key: overrides.get(key, _automatic(index)) for index, key in enumerate(ids)}
    for branch, feeder in assigned.items():
        if branch in elements:
            item = elements[branch]
            item["data"].update(feeder_id=feeder, feeder_color=palette[feeder])


def feeder_legend(elements):
    """Show one labelled sample per assigned feeder while the heatmap is off."""
    entries = {
        item["data"]["feeder_id"]: item["data"]["feeder_color"]
        for item in elements
        if "feeder_color" in item.get("data", {})
    }
    if not entries:
        return ""

    def arrow(direction, label):
        return html.Button(
            html.I(className=f"fas fa-chevron-{direction}", **{"aria-hidden": "true"}),
            type="button",
            className=f"feeder-nav feeder-{direction}",
            title=label,
            **{"aria-label": label},
        )

    return html.Div(
        [
            html.Strong(f"Feeders ({len(entries)})"),
            arrow("left", "Previous feeders"),
            html.Div(
                [
                    html.Button(
                        [html.Span(style={"backgroundColor": color}), str(key)],
                        type="button",
                        title=f"Zoom to feeder {key}",
                        **{"data-feeder": str(key), "aria-label": f"Zoom to feeder {key}"},
                    )
                    for key, color in sorted(entries.items())
                ],
                className="feeder-strip",
            ),
            arrow("right", "Next feeders"),
        ],
        className="feeder-key",
    )
