# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Filter component records without depending on Dash or the active grid."""

from typing import Any


def _matches(value: Any, operator: str, query: str) -> bool:
    """Compare one attribute value with a user-supplied filter."""
    if value is None:
        return False

    if operator == "contains":
        return query.casefold() in str(value).casefold()

    # Array-valued attributes support text equality but not numeric ordering.
    if isinstance(value, list):
        left, right = str(value), query
        return (left == right and operator == "=") or (left != right and operator == "!=")

    try:
        left_number, right_number = float(value), float(query)
    except (TypeError, ValueError):
        left_text, right_text = str(value), query
        return (left_text == right_text and operator == "=") or (left_text != right_text and operator == "!=")

    return {
        "=": left_number == right_number,
        "!=": left_number != right_number,
        ">": left_number > right_number,
        "<": left_number < right_number,
    }.get(operator, False)


def filter_records(records, filter_ids, operators, values):
    """Apply non-empty filters together, preserving the original row order."""
    active_filters = [
        (item_id["attribute"], operator, str(value).strip())
        for item_id, operator, value in zip(filter_ids, operators, values, strict=True)
        if value is not None and str(value).strip()
    ]
    return [
        record
        for record in records
        if all(_matches(record.get(attribute), operator, query) for attribute, operator, query in active_filters)
    ]
