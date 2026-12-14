"""
title: Fill missing calendar dates from a single local Git history walk.
"""

from __future__ import annotations

import os
import re
import subprocess

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from public import private

from doukimd.errors import BuildError
from doukimd.models import GitMetadataSettings, Page
from doukimd.runtime import typechecked


@private
@typechecked
def git(root: Path, *arguments: str) -> bytes:
    """
    title: Read local Git data without prompting or fetching missing objects.
    parameters:
      root: Directory containing the project configuration.
      arguments:
        description: Git command and fixed arguments.
        variadic: positional
    returns: Raw output with NUL-delimited paths preserved.
    """
    return subprocess.run(
        ['git', *arguments],
        cwd=root,
        env={
            **os.environ,
            'GIT_ALLOW_PROTOCOL': '',
            'GIT_NO_LAZY_FETCH': '1',
            'GIT_TERMINAL_PROMPT': '0',
        },
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout


@private
@typechecked
def revision_dates(
    root: Path, paths: set[str], creation: bool
) -> dict[str, dict[str, str]]:
    """
    title: Find modifications and optional additions for tracked paths.
    summary: A shallow boundary can look like a file addition. Treat incomplete
      history as unavailable instead of dating pages at checkout time.
    parameters:
      root: Project directory, possibly below the repository root.
      paths: Project-relative source names.
      creation: Include the addition of each current path.
    returns: UTC calendar dates for files with known history.
    """
    try:
        if (
            git(root, 'rev-parse', '--is-shallow-repository').strip()
            != b'false'
        ):
            return {}
        tracked = git(root, 'ls-files', '-z', '--', '.')
        pending = {os.fsdecode(key) for key in tracked.split(b'\0')} & paths
        if not pending:
            return {}
        history = git(
            root,
            'log',
            '--no-color',
            '--no-show-signature',
            '--relative',
            '--no-renames',
            '--no-ext-diff',
            '--no-textconv',
            '--format=%x00%ct',
            '--name-status',
            '-z',
            '--',
            '.',
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return {}
    except OSError as error:
        raise BuildError('git', str(error), root) from error

    dates: dict[str, dict[str, str]] = {}
    # Empty fields introduce commit timestamps. Each change is a status
    # and a literal filename, even when its name contains a newline.
    fields = (match[1] for match in re.finditer(rb'([^\0]*)\0', history))
    for status in fields:
        if not status:
            stamp = int(next(fields))
            continue
        path = os.fsdecode(next(fields))
        if path not in pending:
            continue
        status = status.strip()
        if status != b'D':
            day = (
                datetime.fromtimestamp(stamp, timezone.utc).date().isoformat()
            )
            values = dates.setdefault(path, {})
            values.setdefault('updated', day)
            if creation and status == b'A':
                values['date'] = day
        if not creation or status in {b'A', b'D'}:
            pending.remove(path)
        if not pending:
            break
    return dates


@private
@typechecked
def enrich_page_metadata(
    root: Path, pages: list[Page], settings: GitMetadataSettings
) -> list[Page]:
    """
    title: Enrich authored pages before catalog snapshots and rendering.
    parameters:
      root: Resolved project directory.
      pages: Discovered source pages.
      settings: Opt-in history policy.
    returns: Pages with explicit metadata taking precedence over Git.
    """
    if not settings.enabled:
        return pages
    sources = {
        page.route: page.settings.origin
        or page.source.relative_to(root).as_posix()
        for page in pages
        if page.source is not None
        and (
            'updated' not in page.settings.meta
            or (settings.creation and 'date' not in page.settings.meta)
        )
    }
    if not sources:
        return pages
    dates = revision_dates(root, set(sources.values()), settings.creation)
    enriched = []
    for page in pages:
        defaults = dates.get(sources.get(page.route, ''))
        if defaults:
            metadata = {**defaults, **page.settings.meta}
            page = replace(
                page,
                settings=page.settings.model_copy(update={'meta': metadata}),
            )
        enriched.append(page)
    return enriched
