# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Branch end indicators must follow electrical direction, including reversed node IDs."""

import pytest
from power_grid_model import ComponentType

from power_grid_model_ds._core.visualizer.callbacks.config import selected_terminal_readings
from power_grid_model_ds._core.visualizer.parsers import parse_branch_array
from power_grid_model_ds.arrays import LineArray, LinkArray, TransformerArray


@pytest.mark.parametrize(
    ("array", "kind"),
    [(LineArray, ComponentType.line), (LinkArray, ComponentType.link), (TransformerArray, ComponentType.transformer)],
)
@pytest.mark.parametrize(
    ("start", "end", "label"),
    [(1, 1, ""), (0, 1, "From node 51"), (1, 0, "To node 2"), (0, 0, "From node 51 and To node 2")],
)
def test_open_switch_position(array, kind, start, end, label):
    branch = array.zeros(1)
    branch.id = 101
    branch.from_node = 51
    branch.to_node = 2
    branch.from_status = start
    branch.to_status = end
    edge = parse_branch_array(branch, kind)["101"]
    assert selected_terminal_readings([], [edge]) == []
    rows = selected_terminal_readings([edge["data"]], [edge])
    if label:
        assert rows[0].children[1].children == "Open switch at " + label
    else:
        assert not rows
