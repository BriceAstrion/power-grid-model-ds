# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Calendar choices preserve local dates, UTC offsets and original scenario indices."""

from datetime import date


def available_dates(timestamps: tuple[str, ...]) -> list[str]:
    """Return distinct observation dates in chronological order."""
    return sorted({timestamp[:10] for timestamp in timestamps})


def disabled_dates(dates: list[str]) -> list[str]:
    """Return dates without observations within the available range."""
    if not dates:
        return []

    first = date.fromisoformat(dates[0])
    last = date.fromisoformat(dates[-1])
    available = set(dates)

    return [
        current.isoformat()
        for ordinal in range(first.toordinal(), last.toordinal() + 1)
        if (current := date.fromordinal(ordinal)).isoformat() not in available
    ]


def time_options(
    timestamps: tuple[str, ...],
    selected_date: str,
) -> list[dict[str, str | int]]:
    """Map available times to their original scenario indices."""
    return [
        {
            "label": timestamp[11:],
            "value": index,
        }
        for index, timestamp in enumerate(timestamps)
        if timestamp[:10] == selected_date
    ]
