<!--
SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
SPDX-License-Identifier: MPL-2.0
-->

# Finding the code behind a change

Start at [the package](src/power_grid_model_ds). Its public modules expose the API. The implementations live in `_core`.
For a grid operation, follow `_core/model/grids/base.py` to the relevant grid helper. Component storage lives in
`model/arrays` and `model/containers`. Network traversal lives in `model/graphs`. Check [model tests](tests/unit/model)
before changing how a feeder or component is identified.

## Visualiser

[visualizer.py](src/power_grid_model_ds/visualizer.py) exposes `visualize` and `save_html`.
The paths below are relative to [the visualiser implementation](src/power_grid_model_ds/_core/visualizer).
Start with `app.py` to find where a control is mounted. Search its Dash ID in `callbacks/` to find the handler.

| Change | Where to start | Tests in [tests/unit/visualizer](tests/unit/visualizer) |
| --- | --- | --- |
| Date and time options | `scenario_calendar.py` supplies both navigation controls. Keep the original scenario indices and time zone offsets. | `test_timestamp_calendar.py`, `test_scenario_navigation.py` |
| Values at one scenario | `scenario_selection.py` handles component IDs and updates. `timestamp_selection.py` enforces the dense array contract for timestamp inspection. | `test_scenario_selection.py`, `test_timestamp_selection.py` |
| Selected component table | `attribute_records.py` builds rows. `attribute_filters.py` narrows them. `layout/attribute_table.py` builds the table. | `test_attribute_filters.py`, `test_callbacks.py` |
| Plot a table value | `callbacks/element_selection.py` selects the data. `attribute_plot.py` builds scalar and multi-series traces. | `test_f05_table_graph_presentation.py` |
| Measured and estimated values | `sensor_targets.py` maps terminals to fields. `measurement_comparison.py` aligns the series and validates sigma. `comparison_plot.py` draws them. | `test_generic_measurement_comparison.py`, `test_sigma_multiplier.py` |
| Keep or remove a graph | `graph_selections.py` defines selection identity. `callbacks/retained_uncertainty_integration.py` renders retained cards. `residual_groups.py` groups residuals. | `test_retained_graph_callbacks.py`, `test_residual_groups.py` |
| Feeder statistics | `feeder_agreement_adapter.py` reads grid data. `feeder_agreement.py` computes statistics. `feeder_agreement_selection.py` handles sorting and pagination. | `test_feeder_agreement_adapter.py`, `test_feeder_agreement.py` |
| Agreement panel | `layout/feeder_agreement.py` composes the panel. `layout/agreement_tables.py` owns the shared table markup. `layout/agreement_styles.py` holds the styles. | `test_feeder_agreement_layout.py` |
| Feeder colours and heatmaps | `callbacks/config.py` coordinates display modes. Check `feeder_colors.py`, `electrical_quantity_styling.py` and `electrical_quantity_legend.py` for the display rules. | `test_feeder_colors.py`, `test_electrical_quantity_styling.py` |
| Network layout and resizing | `node_coordinates.py` handles supplied positions. `callbacks/workspace.py` controls the panels. Check `assets/` for browser behaviour. | Check the network with both panels open, each panel collapsed and fullscreen. |

## Tracing a wrong power reading

1. Reproduce the issue with a branch ID, terminal, quantity and scenario. Heatmap scenario 1 corresponds to Network state index 0.
2. Check the sensor mapping in `sensor_targets.py`. A branch can have sensors at both ends.
3. Check that the selected scenario contains the expected component ID. Row order can change between scenarios.
4. Compare the raw reading with the converted display value. Change units in the presentation layer.
5. Add a regression test at the first step where the result differs. For a callback change, also test the rendered output.

## Local checks

Run from the repository root with Python 3.12 and uv.

```sh
uv sync --locked --no-default-groups --group dev --extra visualizer
uv run --no-sync python -m pytest -q tests/unit/visualizer -k "scenario or timestamp"
uv run --no-sync ruff check src tests
uv run --no-sync ruff format --check src tests
uv run --no-sync mypy src tests
uv run --no-sync python -m pytest -q tests
```

For a UI change, list the local demonstrations with
`uv run --no-sync python -m tests.integration.integrated_visualizer_manual --list`.
Check both an empty selection and an active scenario. Keep new calculation rules independent of Dash so they can be tested with small arrays.
