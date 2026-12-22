# SPDX-FileCopyrightText: Contributors to the Power Grid Model project <powergridmodel@lfenergy.org>
#
# SPDX-License-Identifier: MPL-2.0

"""Shared accessible table markup for summary and measurement details."""

from collections.abc import Sequence
from dataclasses import dataclass

from dash import html

from power_grid_model_ds._core.visualizer.layout import agreement_styles as styles


@dataclass(frozen=True)
class AgreementTable:
    """Keep the table and cell styles together for each presentation."""

    table: dict
    header: dict
    label: dict
    value: dict

    def render(
        self, headers: list[str], rows: Sequence[Sequence[str | html.Button | html.Span]], **kwargs
    ) -> html.Table:
        """Build a new table without sharing mutable styles across components."""
        columns = [html.Th(title, scope="col", style=self.header.copy()) for title in headers]
        body = [
            html.Tr(
                [html.Td(cell, style=(self.value if index else self.label).copy()) for index, cell in enumerate(row)]
            )
            for row in rows
        ]
        return html.Table([html.Thead(html.Tr(columns)), html.Tbody(body)], style=self.table.copy(), **kwargs)


SUMMARY_TABLE = AgreementTable(
    styles.SUMMARY_TABLE_STYLE,
    styles.SUMMARY_HEADER_CELL_STYLE,
    styles.SUMMARY_CELL_STYLE,
    styles.SUMMARY_VALUE_CELL_STYLE,
)
DETAILS_TABLE = AgreementTable(
    styles.DETAILS_TABLE_STYLE,
    styles.DETAILS_HEADER_CELL_STYLE,
    styles.DETAILS_ATTRIBUTE_CELL_STYLE,
    styles.DETAILS_VALUE_CELL_STYLE,
)
