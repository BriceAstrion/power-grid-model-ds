# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Regression tests for optional feeder colours."""

import pytest

from power_grid_model_ds import Grid
from power_grid_model_ds._core.visualizer.callbacks.config import disable_feeder_control, update_appliances
from power_grid_model_ds._core.visualizer.electrical_quantity_styling import (
    apply_electrical_colors,
    clear_electrical_colors,
)
from power_grid_model_ds._core.visualizer.feeder_colors import FEEDER_CLASS, assign_feeders, feeder_legend
from power_grid_model_ds._core.visualizer.parsers import parse_element_data


def test_feeder_display():
    grid = Grid.from_txt("S1 2 5", "S1 3 6", "2 4 7")
    elements = parse_element_data(grid)
    assign_feeders(elements, grid, colors=False)
    assert feeder_legend(elements.values()) == ""
    assign_feeders(elements, grid, {5: "#AA2233"})
    assert elements["5"]["data"]["feeder_color"] == elements["7"]["data"]["feeder_color"] == "#AA2233"
    assert elements["6"]["data"]["feeder_color"] != "#AA2233"
    assert "feeder_color" not in elements["1"]["data"]
    heading, left, strip, right = feeder_legend(elements.values()).children
    assert heading.children == "Feeders (2)"
    assert [item.children[1] for item in strip.children] == ["5", "6"]
    assert left.children.className == "fas fa-chevron-left"
    assert right.children.className == "fas fa-chevron-right"
    for component in ("node", "line"):
        hot, _ = apply_electrical_colors(list(elements.values()), component, {1: 1.0, 2: 0.99, 5: 4.0, 6: 2.0})
        assert all(FEEDER_CLASS not in item["classes"] for item in hot)
        restored = clear_electrical_colors(hot)
        assert sum(FEEDER_CLASS in item["classes"] for item in restored) == 3
        assert clear_electrical_colors(restored) == restored


@pytest.mark.parametrize("color", ["blue", "#1122", "", "#12GG22"])
def test_bad_feeder_colour(color):
    with pytest.raises(ValueError, match="RRGGBB"):
        assign_feeders({}, Grid.from_txt("S1 2 5"), {5: color})


def test_automatic_colours_stop_at_open_switch():
    grid = Grid.from_txt("S1 2 5", "2 3 6,open", "3 4 7")
    elements = parse_element_data(grid)
    assign_feeders(elements, grid, colors=True)
    assert elements["5"]["data"]["feeder_id"] == 5
    assert "feeder_color" not in elements["6"]["data"]
    assert "feeder_color" not in elements["7"]["data"]


def test_toggle_preserves_palette():
    grid = Grid.from_txt("S1 2 5")
    elements = parse_element_data(grid)
    assert disable_feeder_control(elements)
    assign_feeders(elements, grid, colors=True)
    assert not disable_feeder_control(elements)
    for options in ({}, {"show_feeders": True}, {"show_feeders": False}, {"show_feeders": True}):
        displayed, legend, _ = update_appliances(
            show_appliances=False, component=None, quantity=None, parsed_elements=elements, **options
        )
        assert any(FEEDER_CLASS in item["classes"] for item in displayed) == bool(options.get("show_feeders"))
        assert (legend != "") == bool(options.get("show_feeders"))
        assert "feeder_color" in elements["5"]["data"]
