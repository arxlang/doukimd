"""
title: Validate configuration at the earliest boundary.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pydantic import ValidationError
from typeguard import TypeCheckError

from doukimd.config import load_config, load_data, project_path, read_yaml
from doukimd.errors import BuildError
from doukimd.models import Config, Page, PageSettings
from doukimd.runtime import typechecked


@pytest.mark.parametrize(
    'text',
    [
        'a: 1\na: 2',
        'nested:\n  a: 1\n  a: 2',
        '[1, 2]',
        'null',
        '42',
        '? [a, b]\n: c',
        'date: 2026-01-01',
        'date: 2026-02-30',
        'a: !!python/object:evil {}',
        'a: [',
    ],
)
@typechecked
def test_invalid_yaml(text: str, tmp_path: Path) -> None:
    """
    title: Reject malformed and ambiguous metadata.
    parameters:
      text:
        description: Text content to process.
      tmp_path:
        description: Temporary directory provided by pytest.
    """
    with pytest.raises(BuildError, match='metadata'):
        read_yaml(text, tmp_path / 'input.yaml')


@pytest.mark.parametrize(
    'extra',
    [
        'unknown: true',
        'schema_version: 2',
        'docs_dir: 5',
        'api:\n  sources:\n    - language: arx\n      modules: [demo]',
        'api:\n  generate_pages: "false"',
        'plugins: [test, test]',
        'routing: {style: path}',
        'sitemap: {enabled: true}',
        'collections: {news: {}}\nfeeds: [{collection: news, output: x}]',
        'git_metadata: {creation: true}',
        'collections: {"": {}}',
        'collections: {posts: {include: ["../outside/**"]}}',
        'collections: {posts: {exclude: ["/drafts/**"]}}',
        'collections: {posts: {sort: {field: body}}}',
        'collections: {posts: {include: [], sort: {field: meta.tags}}}',
        'collections: {posts: {sort: {field: meta.}}}',
        'collections: {posts: {sort: {field: title, descending: "true"}}}',
        'content: {include: ["../*.md"]}',
        'content: {exclude: ["/hidden/**"]}',
        r"content: {exclude: ['dir\file.md']}",
        'site: {title: X, base_url: "ftp://example.org"}',
        'site: {title: X, base_url: "https://example.org:bad"}',
        'site: {title: X, base_url: "https://example.org/%2e%2e"}',
        'site: {title: X, base_url: "https://example.org/docs?q"}',
        'site: {title: X, base_url: "https://user@example.org"}',
        'site:\n  title: ""',
        'project:\n  name: ""',
    ],
)
@typechecked
def test_invalid_config(project: Path, extra: str) -> None:
    """
    title: Fail closed on unsupported configuration.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      extra:
        description: Additional fixture settings or generated output files.
    """
    config = project / 'doukimd.yaml'
    # Replace sections for tests of nested validation.
    base = 'site:\n  title: Test\nproject:\n  name: test\n'
    if extra.startswith('site:'):
        base = 'project:\n  name: test\n'
    if extra.startswith('project:'):
        base = 'site:\n  title: Test\n'
    config.write_text(base + extra + '\n', encoding='utf-8')
    with pytest.raises(BuildError):
        load_config(config)


@typechecked
def test_missing_config_and_data(project: Path) -> None:
    """
    title: Report missing input files as structured failures.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    with pytest.raises(BuildError, match='config'):
        load_config(project / 'missing.yaml')
    config = Config(
        site={'title': 'Docs'},
        project={'name': 'test'},
        data={'missing': 'missing.yaml'},
    )
    with pytest.raises(BuildError, match='metadata'):
        load_data(project, config)


@pytest.mark.parametrize('value', ['../escape', '/tmp/escape'])
@typechecked
def test_paths_are_relative(tmp_path: Path, value: str) -> None:
    """
    title: Reject absolute paths and parent traversal.
    parameters:
      tmp_path:
        description: Temporary directory provided by pytest.
      value:
        description: Input value to validate or render.
    """
    with pytest.raises(BuildError, match='relative project path'):
        project_path(tmp_path, value)


@typechecked
def test_symlink_escape(tmp_path: Path) -> None:
    """
    title: Reject symlinks escaping a configured root.
    parameters:
      tmp_path:
        description: Temporary directory provided by pytest.
    """
    root = tmp_path / 'root'
    root.mkdir()
    link = root / 'outside'
    try:
        link.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip('Symlink creation is unavailable')
    with pytest.raises(BuildError, match='escapes project'):
        project_path(root, 'outside/file')


@typechecked
def test_runtime_checks_all_collection_items() -> None:
    """
    title: Check arguments beyond the first collection item at runtime.
    """
    from doukimd.content import plan_pages

    config = Config(site={'title': 'Docs'}, project={'name': 'test'})
    good = Page('index.html', 'Home', '', PageSettings())
    with pytest.raises(TypeCheckError):
        plan_pages([good, 'invalid'], {}, config)  # type: ignore[list-item]
    with pytest.raises(TypeCheckError):
        read_yaml(42, Path('test.yaml'))  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        Page('index.html', 42, '', PageSettings())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    'feed',
    [
        'collection: missing, output: rss.xml',
        'output: ../escape.xml',
        'output: con.txt',
        'output: feed.xml, limit: 0',
        'output: feed.xml, format: json',
        'output: feed.xml, timezone: Invalid/Location',
        'output: feed.xml, time: "25:00"',
        'output: feed.xml, date_field: title',
    ],
)
@typechecked
def test_invalid_feed(project: Path, feed: str) -> None:
    """
    title: Validate feed declarations even for empty collections.
    parameters:
      project: Temporary project.
      feed: Invalid output declaration.
    """
    config = project / 'doukimd.yaml'
    prefix = '' if feed.startswith('collection:') else 'collection: news, '
    config.write_text(
        'site: {title: Test, base_url: "https://example.org"}\n'
        'project: {name: Test}\ncollections: {news: {include: []}}\n'
        f'feeds: [{{{prefix}{feed}}}]\n'
    )
    with pytest.raises(BuildError, match='config'):
        load_config(config)
