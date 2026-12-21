# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Tests for electrical quantity labels and units."""

import pytest

from power_grid_model_ds._core.visualizer.callbacks.config import selected_terminal_readings, update_units
from power_grid_model_ds._core.visualizer.electrical_quantity_legend import (
    build_electrical_legend,
)


@pytest.mark.parametrize(
    ("quantity", "component", "expected_title"),
    [
        ("u_pu", "node", "Voltage magnitude (p.u.)"),
        ("u", "node", "Voltage magnitude (V)"),
        ("u_angle", "node", "Voltage angle (rad)"),
        ("p", "sym_load", "Active power (W)"),
        ("q", "sym_load", "Reactive power (var)"),
        ("i", "source", "Current magnitude (A)"),
        ("s", "source", "Apparent power (VA)"),
        ("pf", "source", "Power factor"),
        ("loading", "line", "Relative loading"),
        ("p_from", "line", "Active power - from side (W)"),
        ("q_to", "line", "Reactive power - to side (var)"),
        ("i_from", "transformer", "Current magnitude - from side (A)"),
        ("s_to", "transformer", "Apparent power - to side (VA)"),
        (
            "p_1",
            "three_winding_transformer",
            "Active power - winding 1 (W)",
        ),
        (
            "loading_2",
            "three_winding_transformer",
            "Loading - winding 2",
        ),
        ("u_residual_over_sigma", "sym_voltage_sensor", "Voltage magnitude discrepancy / sigma"),
        ("p_residual_over_sigma", "sym_power_sensor", "Active power discrepancy / sigma"),
        ("q_residual_over_sigma", "sym_power_sensor", "Reactive power discrepancy / sigma"),
        ("u_residual", "sym_voltage_sensor", "Voltage magnitude residual (V)"),
        ("u_angle_residual", "sym_voltage_sensor", "Voltage angle residual (rad)"),
        ("p_residual", "sym_power_sensor", "Active power residual (W)"),
        ("q_residual", "sym_power_sensor", "Reactive power residual (var)"),
        ("i_residual", "sym_current_sensor", "Current magnitude residual (A)"),
        ("i_angle_residual", "sym_current_sensor", "Current angle residual (rad)"),
    ],
)
def test_electrical_quantity_title(quantity, component, expected_title):
    """Known attributes display their electrical meaning and unit."""
    legend = build_electrical_legend(
        scenario_index=2,
        summary={
            "minimum": 0.1,
            "maximum": 0.9,
            "missing_count": 0,
        },
        quantity=quantity,
        component_group=component,
    )

    assert legend.children[0].children == f"{expected_title} · Scenario 3"


def test_unknown_attribute_preserves_generic_support():
    """Unknown output fields remain supported without an invented unit."""
    legend = build_electrical_legend(
        scenario_index=0,
        summary={
            "minimum": 1.0,
            "maximum": 2.0,
            "missing_count": 0,
        },
        quantity="future_attribute",
        component_group="node",
    )

    assert legend.children[0].children == "future_attribute · Scenario 1"


def test_loading_values_are_not_converted_to_percentages():
    """Loading retains the original PGM ratio."""
    legend = build_electrical_legend(
        scenario_index=0,
        summary={
            "minimum": 0.2,
            "maximum": 0.8,
            "missing_count": 0,
        },
        quantity="loading",
        component_group="line",
    )

    statistics = legend.children[1].children

    assert statistics[0].children[1].children == "0.8000"
    assert statistics[1].children[1].children == "0.2000"


@pytest.mark.parametrize(
    ("quantity", "unit", "value", "expected"),
    [
        ("p_from", "MW", 1586794.939827, "1.587"),
        ("p_residual", "kW", -1500, "-1.5"),
        ("q_to", "kvar", 850, "0.85"),
        ("s", "MVA", 1200000, "1.2"),
        ("u", "kV", 10500, "10.5"),
        ("i_from", "kA", 500, "0.5"),
        ("loading", "%", 0.8, "80"),
        ("u_angle", "°", 3.141592653589793, "180"),
        ("p_residual_over_sigma", "MW", 2.5, "2.5"),
    ],
)
def test_display_conversion(quantity, unit, value, expected):
    summary = {"minimum": value, "maximum": value, "missing_count": 0}
    legend = build_electrical_legend(0, summary=summary, quantity=quantity, display_unit=unit)
    assert legend.children[1].children[0].children[1].children == expected
    assert summary["minimum"] == value


def test_voltage_summary_and_absolute_ticks():
    summary = {"minimum": 1, "maximum": 5, "missing_count": 0}
    legend = build_electrical_legend(0, summary=summary, quantity="u_residual", display_unit="kV")
    stats = legend.children[1].children
    assert [item.children[0].children for item in stats] == ["Maximum", "Minimum", "Missing values"]
    ticks = legend.children[2].children[1].children
    assert [tick.children for tick in ticks] == ["0.001", "0.002", "0.003", "0.004", "0.005"]


@pytest.mark.parametrize(("mode", "low"), [("absolute", 0.85), ("signed", -1.5)])
def test_pointer_scale_uses_unrounded_display_bounds(mode, low):
    summary = {"minimum": 850, "maximum": 1500} if mode == "absolute" else {"minimum": -1500, "maximum": 850}
    legend = build_electrical_legend(0, summary=summary, quantity="p_residual", display_unit="kW", mode=mode)
    bar = legend.children[2].children[0].to_plotly_json()["props"]
    assert float(bar["data-low"]) == low
    assert float(bar["data-high"]) == 1.5
    assert bar["data-unit"] == "kW"


@pytest.mark.parametrize(
    ("quantity", "native"),
    [
        ("p_residual", "W"),
        ("q_residual", "var"),
        ("s", "VA"),
        ("u", "V"),
        ("i", "A"),
        ("u_pu", "p.u."),
        ("loading", "ratio"),
        ("u_angle", "rad"),
    ],
)
def test_default_unit_is_native(quantity, native):
    options, default, disabled = update_units(quantity)
    assert not disabled
    assert default == native
    assert "Auto" not in [item["value"] for item in options]


def test_selected_branch_shows_only_instrumented_ends():
    edge = {"id": "8", "target": "6", "to_color": "#DC2626", "to_reading": {"sensor": 16, "display": "-36,373 W"}}
    assert not selected_terminal_readings([], [{"data": edge}])
    (row,) = selected_terminal_readings([{"id": "8"}], [{"data": edge}])
    branch, label, terminal = row.children
    assert label.children == "Signed readings"
    assert branch.children == "Branch 8"
    assert [item.children for item in terminal.children[1:]] == ["To node 6", "Sensor 16", "-36,373 W"]


def test_narrow_range_keeps_five_distinct_marks_in_megawatts():
    summary = {"minimum": 1000, "maximum": 1010, "missing_count": 0}
    legend = build_electrical_legend(0, summary=summary, quantity="p_residual", display_unit="MW")
    ticks = legend.children[2].children[1].children
    assert [float(tick.children) for tick in ticks] == [0.001, 0.0010025, 0.001005, 0.0010075, 0.00101]


def test_visible_magnitudes_round_large_ticks_only():
    summary = {"minimum": 0.06, "maximum": 36703.408}
    legend = build_electrical_legend(191, summary=summary, quantity="p_residual")
    bar, labels, note = legend.children[2].children
    assert [label.children for label in labels.children] == ["0.06", "9,176", "18,352", "27,528", "36,703"]
    assert "visible magnitudes" in note.children
    props = bar.to_plotly_json()["props"]
    assert props["data-whole-threshold"] == "1000"
    assert float(props["data-high"]) == summary["maximum"]


def test_signed_scale_explains_symmetric_bounds():
    summary = {"minimum": -15222, "maximum": 257070}
    legend = build_electrical_legend(191, summary=summary, quantity="p_residual", mode="signed")
    _, labels, note = legend.children[2].children
    assert [label.children for label in labels.children] == ["-257,070", "-128,535", "0", "128,535", "257,070"]
    assert "largest visible magnitude" in note.children
    assert "-15,222" in str(legend.children[1])
