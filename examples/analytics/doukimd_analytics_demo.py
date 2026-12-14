"""
title: Render a dashboard and public download from one offline snapshot.
"""

from __future__ import annotations

import json

from collections.abc import Mapping

from doukimd.plugins import (
    GeneratedArtifact,
    PluginContribution,
    PluginInput,
    hookimpl,
)
from doukimd.runtime import typechecked


@hookimpl
@typechecked
def doukimd_contribute(input: PluginInput) -> PluginContribution:
    """
    title: Validate aggregate counts against the planned tracked pages.
    parameters:
      input: Read-only snapshot and planned page records.
    returns: Dashboard context and a JSON download of those same figures.
    """
    snapshot = input.data['snapshot']
    if not isinstance(snapshot, Mapping) or set(snapshot) != {'views'}:
        raise ValueError('Expected a views snapshot')
    views = snapshot['views']
    tracked = input.collections['tracked']
    if not isinstance(views, Mapping) or set(views) != {
        page.source_key for page in tracked
    }:
        raise ValueError('Snapshot must match the tracked pages')
    pages = []
    total = 0
    for page in tracked:
        count = views[page.source_key]
        if type(count) is not int or count < 0:
            raise ValueError(f'Invalid view count for {page.source_key}')
        total += count
        pages.append(
            {'identity': page.identity, 'title': page.title, 'views': count}
        )
    report = {'total': total, 'pages': pages}
    content = json.dumps(report, sort_keys=True).encode('utf-8')
    return PluginContribution(
        context=report,
        artifacts=(GeneratedArtifact('analytics/data.json', content),),
    )
