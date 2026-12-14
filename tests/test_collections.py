"""
title: Validate metadata only where it is needed for ordering.
"""

from __future__ import annotations

import shutil
import subprocess

from pathlib import Path

import pytest

from doukimd.build import check_site
from doukimd.errors import BuildError
from doukimd.runtime import typechecked


@pytest.mark.parametrize(
    ('field', 'metadata', 'reason'),
    [
        ('meta.date', '{}', 'missing'),
        ('meta.date', '{date: "2025-02-29"}', 'YYYY-MM-DD'),
        ('meta.updated', '{updated: "20240131"}', 'YYYY-MM-DD'),
        ('meta.date', '{date: 20240229}', 'YYYY-MM-DD'),
        ('meta.lang', '{lang: 3}', 'nonempty text'),
        ('meta.rank', '{rank: false}', 'finite number'),
        ('meta.rank', '{rank: .nan}', 'finite number'),
        ('meta.rank', '{rank: .inf}', 'finite number'),
        ('meta.rank', '{rank: null}', 'finite number'),
        ('meta.rank', '{rank: {value: 1}}', 'finite number'),
        ('meta.rank', '{rank: [1]}', 'finite number'),
        ('meta.rank', '{rank: " "}', 'nonempty text'),
        ('meta.rank', '{rank: "2"}', 'cannot mix'),
    ],
)
@typechecked
def test_collection_sort_error(
    project: Path, field: str, metadata: str, reason: str
) -> None:
    """
    title: Reject unusable ordering keys before templates or plugins run.
    parameters:
      project: Temporary project.
      field: Configured sort key.
      metadata: Invalid field or value inconsistent with a second page.
      reason: Expected diagnostic detail.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        config.read_text()
        + f'collections:\n  lessons:\n    sort:\n      field: {field}\n'
        + 'plugins: [absent]\n'
    )
    (project / 'docs/index.md').write_text(
        f'---\nmeta: {metadata}\n---\n# Lesson'
    )
    (project / 'docs/other.md').write_text('---\nmeta: {rank: 1}\n---')
    with pytest.raises(BuildError) as caught:
        check_site(config)
    error = caught.value
    assert error.phase == 'collections'
    assert 'collections.lessons' in error.message
    assert field in error.message and reason in error.message
    if reason != 'cannot mix':
        assert 'index.md' in error.message


@typechecked
def test_listing_controls() -> None:
    """
    title: Exercise the runnable example's browser controls without npm.
    """
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node is required for frontend checks')
    tests = Path(__file__).parent
    subprocess.run(
        [
            node,
            str(tests / 'collections.cjs'),
            str(tests.parent / 'examples/collections/theme/listing.js'),
        ],
        check=True,
        timeout=15,
    )
