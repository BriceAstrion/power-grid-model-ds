# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Tests for voltage-comparison uncertainty guidance
assert multiplier feedback."""

import math

import pytest

from power_grid_model_ds._core.visualizer.callbacks.element_selection import (
    update_sigma_multiplier_visibility,
    validate_sigma_multiplier,
)
from power_grid_model_ds._core.visualizer.layout.selection_output import SELECTION_GRAPH_HTML


def test_guidance_layout_without_timer():
    controls = next(
        child for child in SELECTION_GRAPH_HTML.children if getattr(child, "id", None) == "sigma-multiplier-control"
    )
    assert controls.style["display"] == "none"
    header, field = controls.children
    label, feedback = header.children
    assert label.html_for == field.id == "sigma-multiplier-input"
    assert field.min == 0
    assert field.value == 3
    guidance, error = feedback.children
    assert "do not establish result validity" in guidance.children[1].children
    assert error.role == "alert"
    assert error.style["display"] == "none"
    assert all(getattr(child, "id", None) != "sigma-guidance-timer" for child in SELECTION_GRAPH_HTML.children)


@pytest.mark.parametrize("value", [0, 0.5, 1, 2, 3, 10])
def test_valid_multiplier_shows_note(value):
    invalid, message, error, note = validate_sigma_multiplier(value)
    assert not invalid
    assert not message
    assert error["display"] == "none"
    assert note["display"] == "flex"


@pytest.mark.parametrize("value", [None, True, "abc", -1, math.inf, -math.inf, math.nan])
def test_invalid_multiplier_shows_error(value):
    invalid, message, error, note = validate_sigma_multiplier(value)
    assert invalid
    assert "finite number" in message
    assert error["display"] == "flex"
    assert note["display"] == "none"


@pytest.mark.parametrize("style", [{"display": "block"}, {"display": "none"}])
def test_ordinary_graph_hides_guidance(style):
    assert update_sigma_multiplier_visibility({"data": []}, style) == {"display": "none"}
