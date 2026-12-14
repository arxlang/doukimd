"""
title: Select and order immutable catalog records for content listings.
"""

from __future__ import annotations

import math

from collections.abc import Mapping, Sequence
from datetime import date
from types import MappingProxyType

from public import private, public

from doukimd.errors import BuildError
from doukimd.models import CollectionSettings, PageRecord
from doukimd.routing import selects_source
from doukimd.runtime import typechecked


@private
@typechecked
def sort_value(name: str, field: str, page: PageRecord) -> str | int | float:
    """
    title: Check only the field used by this collection.
    parameters:
      name: Collection name for diagnostics.
      field: Validated sort field.
      page: Selected catalog entry.
    returns: Comparable text or a finite number.
    """
    label = f'collections.{name}: {page.source_key} {field}'
    key = field.removeprefix('meta.')
    if field == 'title':
        value: object = page.title
    elif key in page.meta:
        value = page.meta[key]
    else:
        raise BuildError('collections', f'{label} is missing')
    if key in {'date', 'updated'}:
        try:
            if (
                isinstance(value, str)
                and date.fromisoformat(value).isoformat() == value
            ):
                return value
        except ValueError:
            pass
        raise BuildError(
            'collections', f'{label} requires a quoted YYYY-MM-DD date'
        )
    if isinstance(value, str) and value.strip():
        return value
    if key in {'lang', 'description', 'image'}:
        raise BuildError('collections', f'{label} requires nonempty text')
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    raise BuildError(
        'collections', f'{label} requires nonempty text or a finite number'
    )


@public
@typechecked
def build_collections(
    settings: Mapping[str, CollectionSettings],
    pages: Sequence[PageRecord],
) -> Mapping[str, tuple[PageRecord, ...]]:
    """
    title: Build read-only collections from an existing page catalog.
    summary: Exclusions take precedence. Each collection retains its original
      records, ordered by ascending identity when primary values tie.
    parameters:
      settings: Named selections from the validated site configuration.
      pages: Planned records, including any generated API pages.
    returns: Read-only groups of authored records, including empty selections.
    raises:
      BuildError: A selected page lacks a valid, comparable sort value.
    """
    authored = sorted(
        (
            (page.source_key, page)
            for page in pages
            if page.source_key is not None
        ),
        key=lambda item: item[1].identity,
    )
    result: dict[str, tuple[PageRecord, ...]] = {}
    for name, selection in settings.items():
        members = [
            page
            for source, page in authored
            if selects_source(source, selection)
        ]
        order = selection.sort
        if order is not None:
            # Python's stable reverse sort preserves ascending identity ties.
            try:
                members.sort(
                    key=lambda page: sort_value(name, order.field, page),
                    reverse=order.descending,
                )
            except TypeError as error:
                raise BuildError(
                    'collections',
                    f'collections.{name}: cannot mix text and numbers '
                    f'for {order.field}',
                ) from error
        result[name] = tuple(members)
    return MappingProxyType(result)
