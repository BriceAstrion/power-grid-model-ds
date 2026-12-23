# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Regression tests for the generated radial examples."""

import numpy as np
import pytest

from power_grid_model_ds import Grid
from power_grid_model_ds.generators import RadialGridGenerator
from tests.integration.visualizer.radial_layout import _balance_source_gap, position_radial_grid


@pytest.mark.parametrize("size", [100, 192, 500])
def test_radial_example_spacing(size):
    generator = RadialGridGenerator(grid_class=Grid, nr_nodes=size, nr_sources=1, nr_nops=0)
    grid = generator.run(seed=20260522, create_10_3_kv_net=False)
    grid.set_feeder_ids()
    result = position_radial_grid(grid)
    np.testing.assert_array_equal(result.node.feeder_branch_id, grid.node.feeder_branch_id)
    points = dict(zip(result.node.id, zip(result.node.x, result.node.y, strict=True), strict=True))
    assert len(set(points.values())) == len(grid.node)
    rows = sorted(set(result.node.y), reverse=True)
    assert points[grid.source.node.item()][1] == rows[0]
    assert rows[0] - rows[1] <= 3 * (rows[1] - rows[-1]) / (len(rows) - 2) + 1e-8
    for parent in grid.node.id:
        children = grid.line.to_node[grid.line.from_node == parent]
        for child in children:
            assert points[parent][1] > points[child][1]
            if len(children) == 1:
                assert points[parent][0] == pytest.approx(points[child][0])


def test_excess_gap_is_distributed_without_changing_height():
    gaps = {1: 20.0, 2: 2.0, 3: 3.0}
    _balance_source_gap(gaps)
    assert gaps == {1: 15.0, 2: 4.5, 3: 5.5}


@pytest.mark.parametrize("gaps", [{}, {1: 10.0}, {1: 3.0, 2: 2.0}])
def test_shallow_or_balanced_layout_is_unchanged(gaps):
    original = gaps.copy()
    _balance_source_gap(gaps)
    assert gaps == original
