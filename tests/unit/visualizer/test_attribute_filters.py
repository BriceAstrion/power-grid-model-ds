# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Component inspector filtering rules."""

from power_grid_model_ds._core.visualizer.attribute_filters import _matches, filter_records


def test_attribute_filter_comparisons():
    assert _matches(100.0, ">", "90")
    assert not _matches(100.0, "<", "90")
    assert _matches(100.0, "=", "100")
    assert _matches(100.0, "!=", "101")
    assert _matches([1.0, 2.0, 3.0], "contains", "2.0")
    assert not _matches([1.0, 2.0, 3.0], ">", "1")


def test_combined_filters_preserve_order_and_skip_missing_values():
    records = [
        {"id": 8, "name": "North", "output__u": 230},
        {"id": 3, "name": "North", "output__u": None},
        {"id": 5, "name": "South", "output__u": 240},
        {"id": 1, "name": "NORTH", "output__u": 231},
        {"id": 2, "name": "North", "output__u": 219},
        {"id": 6, "name": "North"},
    ]
    fields = [{"attribute": name} for name in ("name", "output__u", "id")]
    result = filter_records(records, fields, ["contains", ">", "="], [" north ", "220", " "])
    assert [row["id"] for row in result] == [8, 1]


def test_empty_filters_include_zero_and_missing_values():
    records = [{"id": 1, "p": 0}, {"id": 2, "p": None}]
    fields = [{"attribute": "p"}]
    assert filter_records(records, fields, ["="], [None]) == records
    assert filter_records(records, fields, ["="], [0]) == [records[0]]
