"""
title: Verify original source history independently of the checkout.
"""

from __future__ import annotations

import os
import subprocess

from pathlib import Path

import pytest

from doukimd.build import compile_site, page_catalog
from doukimd.errors import BuildError
from doukimd.runtime import typechecked


@typechecked
def commit(root: Path, stamp: str) -> None:
    """
    title: Commit a fixture with a fixed author and committer time.
    parameters:
      root: Temporary repository.
      stamp: Explicit offset timestamp.
    """
    subprocess.run(['git', 'add', '.'], cwd=root, check=True)
    subprocess.run(
        [
            'git',
            '-c',
            'user.name=Test',
            '-c',
            'user.email=test@example.org',
            'commit',
            '--no-gpg-sign',
            '-m',
            'snapshot',
        ],
        cwd=root,
        check=True,
        env={
            **os.environ,
            'GIT_AUTHOR_DATE': stamp,
            'GIT_COMMITTER_DATE': stamp,
        },
    )


@typechecked
def test_original_history(
    project: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """
    title: Use a tracked original before sorting and preserve authored dates.
    parameters:
      project: Prepared pages and original input.
      tmp_path_factory: Independent directory for the shallow clone.
    """
    subprocess.run(['git', 'init'], cwd=project, check=True)
    config = project / 'doukimd.yaml'
    config.write_text("""site: {title: Reports, base_url: "https://example.org/labs"}
project: {name: reports}
git_metadata: {enabled: true, creation: true}
collections:
  papers:
    sort: {field: meta.updated, descending: true}
feeds:
  - {collection: papers, output: changes.xml, date_field: updated}
sitemap: {enabled: true}
""")
    original = project / 'raw [1].qmd'
    original.write_text('Version one')
    (project / 'docs/index.md').write_text(
        '---\nmeta: {updated: "2019-01-01"}\n---\n# Earlier'
    )
    commit(project, '2022-01-01T23:30:00-03:00')
    original.write_text('Version two')
    commit(project, '2024-06-30T13:00:00+00:00')
    page = project / 'docs/report.md'
    page.write_text(
        '---\norigin: "raw [1].qmd"\nrender: jinja\n---\n# Report\n'
        '{{ page.meta.updated }} {{ collections.papers[0].identity }}'
    )
    commit(project, '2025-01-01T12:00:00+00:00')
    first, report = page_catalog(config)
    assert first.meta == {'date': '2022-01-02', 'updated': '2019-01-01'}
    assert report.meta == {'date': '2022-01-02', 'updated': '2024-06-30'}
    assert report.origin == 'raw [1].qmd'
    assert report.identity == 'page:report.md'
    assert report.canonical_url == 'https://example.org/labs/report.html'
    files = compile_site(config).files
    assert b'2024-06-30 page:report.md' in files['report.html']
    assert b'<lastmod>2024-06-30</lastmod>' in files['sitemap.xml']
    assert b'30 Jun 2024' in files['changes.xml']
    assert all(str(project).encode() not in value for value in files.values())
    page.write_text(
        page.read_text().replace('render: jinja', 'meta: {date: "2010-05-06"}')
    )
    assert page_catalog(config)[1].meta['date'] == '2010-05-06'
    (project / 'docs/untracked.md').write_text('# New')
    assert not page_catalog(config)[2].meta
    clone = tmp_path_factory.mktemp('shallow')
    subprocess.run(
        ['git', 'clone', '--depth=1', project.as_uri(), str(clone)], check=True
    )
    assert not page_catalog(clone / 'doukimd.yaml')[1].meta


@typechecked
def test_history_unavailable(project: Path) -> None:
    """
    title: Avoid synthetic dates outside Git or without a tracked file.
    parameters:
      project: Temporary site without repository history.
    """
    config = project / 'doukimd.yaml'
    config.write_text(config.read_text() + 'git_metadata: {enabled: true}\n')
    assert not page_catalog(config)[0].meta
    subprocess.run(['git', 'init'], cwd=project, check=True)
    assert not page_catalog(config)[0].meta
    commit(project, '2023-04-01T00:00:00Z')
    assert page_catalog(config)[0].meta == {'updated': '2023-04-01'}


@pytest.mark.parametrize(
    'origin',
    [
        '../escape.md',
        '/source.qmd',
        'missing.ipynb',
        'docs',
        'build/report.md',
        r'C:\\source.md',
    ],
)
@typechecked
def test_invalid_origin(project: Path, origin: str) -> None:
    """
    title: Reject invalid provenance even without Git enrichment.
    parameters:
      project: Temporary site.
      origin: Invalid original source.
    """
    (project / 'build').mkdir()
    (project / 'build/report.md').write_text('temporary')
    (project / 'docs/index.md').write_text(
        f"---\norigin: '{origin}'\n---\n# Title"
    )
    with pytest.raises(BuildError, match='origin'):
        page_catalog(project / 'doukimd.yaml')
