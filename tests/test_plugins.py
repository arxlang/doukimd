"""
title: Explicit plugin loading and validated context namespaces.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pytest

from doukimd.build import MANIFEST, check_site, compile_site
from doukimd.config import load_config
from doukimd.errors import BuildError
from doukimd.models import Config
from doukimd.plugins import (
    GeneratedArtifact,
    PluginContribution,
    PluginInput,
    hookimpl,
    plugin_context,
)
from doukimd.runtime import typechecked


@typechecked
def test_plugin_context(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    title: Expose validated plugin data only under its own namespace.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      monkeypatch:
        description: Fixture for restoring patched objects after the test.
    """

    class Provider:
        """
        title: Supply one context namespace.
        """

        @hookimpl
        @typechecked
        def doukimd_context(self, config: Config) -> dict[str, object]:
            """
            title: Return project-specific template data.
            parameters:
              config:
                description: Validated project settings or their configuration
                  file.
            returns:
              description: Plugin-specific template data.
            """
            return {'message': config.project.name}

    provider = Provider()
    entry = SimpleNamespace(name='example', load=lambda: provider)
    monkeypatch.setattr(
        'doukimd.plugins.entry_points', lambda **kwargs: [entry]
    )
    path = project / 'doukimd.yaml'
    path.write_text(
        path.read_text() + 'plugins: [example]\n', encoding='utf-8'
    )
    (project / 'docs/index.md').write_text(
        '---\nrender: jinja\n---\n{{ plugins.example.message }}',
        encoding='utf-8',
    )
    assert plugin_context(load_config(path)) == {
        'example': {'message': 'test'}
    }
    html = compile_site(path).files['index.html'].decode()
    assert '<p>test</p>' in html


@pytest.mark.parametrize('mode', ['missing', 'empty', 'invalid', 'unknown'])
@typechecked
def test_plugin_failures(
    project: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """
    title: Reject unavailable plugins and invalid extension results.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      monkeypatch:
        description: Fixture for restoring patched objects after the test.
      mode:
        description: Selected rendering or appearance mode.
    """

    class InvalidProvider:
        """
        title: Return a value outside the JSON data contract.
        """

        @hookimpl
        @typechecked
        def doukimd_context(self, config: Config) -> dict[str, object]:
            """
            title: Supply deliberately unsupported data.
            parameters:
              config:
                description: Validated project settings or their configuration
                  file.
            returns:
              description: Plugin-specific template data.
            """
            return {'path': Path('not-json')}

    class UnknownHook:
        """
        title: Expose a hook the host does not support.
        """

        @hookimpl
        @typechecked
        def doukimd_unknown(self) -> None:
            """
            title: Exercise plugin specification validation.
            """

    provider = (
        InvalidProvider()
        if mode == 'invalid'
        else UnknownHook()
        if mode == 'unknown'
        else object()
    )
    entry = SimpleNamespace(name='example', load=lambda: provider)
    monkeypatch.setattr(
        'doukimd.plugins.entry_points',
        lambda **kwargs: [] if mode == 'missing' else [entry],
    )
    path = project / 'doukimd.yaml'
    path.write_text(
        path.read_text() + 'plugins: [example]\n', encoding='utf-8'
    )
    with pytest.raises(BuildError, match='plugins'):
        compile_site(path)


@typechecked
def test_provider_order_and_isolation(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    title: Isolate settings and immutable inputs across both plugin contracts.
    parameters:
      project: Temporary site.
      monkeypatch: Restore entry point discovery.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        config.read_text()
        + """plugins: [legacy, current]
data: {report: report.yaml}
collections: {articles: {}}
"""
    )
    (project / 'report.yaml').write_text('rows: [{count: 2}]')
    (project / 'docs/index.md').write_text(
        '---\nrender: jinja\n---\n# Home\n\n'
        '{{ plugins.legacy.data | tojson }} '
        '{{ plugins.current.data | tojson }}\n\n'
        '[Report]({{ asset_url("downloads/a #1.bin") }})'
    )
    calls: list[str] = []
    shared = [1]

    @hookimpl
    @typechecked
    def doukimd_context(config: Config) -> dict[str, object]:
        """
        title: Exercise a legacy plugin with its own mutable settings copy.
        parameters:
          config: Isolated settings.
        returns: Namespaced result.
        """
        calls.append('legacy')
        config.plugins.clear()
        config.collections.clear()
        return {'data': shared}

    @hookimpl
    @typechecked
    def doukimd_contribute(input: PluginInput) -> PluginContribution:
        """
        title: Inspect the shared immutable catalog after a legacy plugin.
        parameters:
          input: Planned site inputs.
        returns: Independent namespace and generated file.
        """
        calls.append('current')
        shared.append(2)
        assert input.root == project.resolve()
        assert 'articles' in input.config.collections
        assert input.config.plugins == ['legacy', 'current']
        assert input.catalog[0] is input.collections['articles'][0]
        with pytest.raises(TypeError):
            input.collections['articles'] = ()
        with pytest.raises(TypeError):
            input.data['report']['rows'][0]['count'] = 3
        with pytest.raises(FrozenInstanceError):
            input.root = project.parent
        artifact = GeneratedArtifact('downloads/a #1.bin', b'\x00\xff')
        result = PluginContribution({'data': shared}, (artifact,))
        shared.clear()
        with pytest.raises(TypeError):
            result.context['data'][0] = 5
        return result

    legacy = SimpleNamespace(doukimd_context=doukimd_context)
    current = SimpleNamespace(doukimd_contribute=doukimd_contribute)
    entries = [
        SimpleNamespace(name='current', load=lambda: current),
        SimpleNamespace(name='disabled', load=lambda: pytest.fail('loaded')),
        SimpleNamespace(name='legacy', load=lambda: legacy),
    ]
    monkeypatch.setattr('doukimd.plugins.entry_points', lambda **kw: entries)
    result = compile_site(config)
    assert calls == ['legacy', 'current']
    assert b'[1] [1, 2]' in result.files['index.html']
    assert b'href="downloads/a%20%231.bin"' in result.files['index.html']
    assert result.files['downloads/a #1.bin'] == b'\x00\xff'


@pytest.mark.parametrize(
    'mode',
    [
        'ambiguous',
        'both',
        'wrong-result',
        'not-json',
        'not-finite',
        'not-bytes',
        'mutable',
        'not-artifact',
        'crash',
    ],
)
@typechecked
def test_invalid_contribution(
    project: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """
    title: Reject ambiguous providers and malformed plugin return values.
    parameters:
      project: Temporary site.
      monkeypatch: Restore entry point discovery.
      mode: Invalid provider contract.
    """

    @hookimpl
    @typechecked
    def doukimd_contribute(input: PluginInput) -> object:
        """
        title: Exercise invalid results at the extension boundary.
        parameters:
          input: Planned site inputs.
        returns: Deliberately invalid contribution.
        """
        if mode == 'wrong-result':
            return {'context': {}}
        if mode == 'not-json':
            return PluginContribution({'root': input.root})
        if mode == 'not-finite':
            return PluginContribution({'values': [float('nan')]})
        if mode in {'not-bytes', 'mutable'}:
            content = 'text' if mode == 'not-bytes' else bytearray(b'x')
            return PluginContribution({}, (GeneratedArtifact('x', content),))
        if mode == 'not-artifact':
            return PluginContribution({}, (GeneratedArtifact('x', b''), {}))
        if mode == 'crash':
            raise RuntimeError('snapshot unavailable')
        pytest.fail('ambiguous provider ran')

    provider = SimpleNamespace(doukimd_contribute=doukimd_contribute)
    if mode == 'both':
        provider.doukimd_context = hookimpl(lambda config: {})
    entry = SimpleNamespace(name='example', load=lambda: provider)
    entries = [entry, entry] if mode == 'ambiguous' else [entry]
    monkeypatch.setattr('doukimd.plugins.entry_points', lambda **kw: entries)
    config = project / 'doukimd.yaml'
    config.write_text(config.read_text() + 'plugins: [example]\n')
    if mode == 'wrong-result':
        with pytest.raises(BuildError, match='requires a planned site'):
            plugin_context(load_config(config))
    with pytest.raises(BuildError, match=r'\[plugins\].*example'):
        check_site(config)


@pytest.mark.parametrize(
    'path',
    [
        '',
        '/absolute',
        '../escape',
        'a/../b',
        './x',
        'x//y',
        'dir/',
        r'a\b',
        'C:/out',
        'a\x00b',
        'a/v:1',
        'aux.txt',
        'conout$',
        'file\udc80',
        'name.',
        'x?/y',
    ],
)
@typechecked
def test_unsafe_artifacts(path: str) -> None:
    """
    title: Reject nonportable paths before touching the filesystem.
    parameters:
      path: Invalid logical file path.
    """
    with pytest.raises(ValueError, match='Unsafe artifact path'):
        GeneratedArtifact(path, b'content')


@pytest.mark.parametrize(
    'target',
    [
        'index.html',
        'api/python/example.add.html',
        'assets/logo.svg',
        'style.css',
        'theme.js',
        '_doukimd/bootstrap',
        'search.json',
        'symbols.json',
        MANIFEST,
        'reports/data.json',
        'FEED.xml',
        'sitemap.xml',
        'REPORTS/data.JSON',
        'reports',
        'reports/data.json/x',
    ],
)
@typechecked
def test_artifact_collisions(
    example: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    """
    title: Check plugin destinations against every existing output owner.
    parameters:
      example: Project with generated API pages.
      monkeypatch: Restore entry point discovery.
      target: Destination conflicting with an existing output.
    """
    config = example / 'doukimd.yaml'
    config.write_text(
        config.read_text().replace(
            'site:', 'site:\n  base_url: https://example.org'
        )
        + 'plugins: [first, second]\n'
        'collections: {pages: {}}\n'
        'feeds: [{collection: pages, output: feed.xml}]\n'
        'sitemap: {enabled: true}\n'
        'theme: {directory: theme, assets: [style.css]}\n'
    )
    (example / 'theme').mkdir()
    (example / 'theme/style.css').write_text('body {}')
    (example / 'docs/assets').mkdir()
    (example / 'docs/assets/logo.svg').write_text('<svg/>')

    @typechecked
    def provider(path: str) -> SimpleNamespace:
        """
        title: Return a provider for a single artifact.
        parameters:
          path: Destination for this provider.
        returns: Registered provider object.
        """

        @hookimpl
        @typechecked
        def doukimd_contribute(input: PluginInput) -> PluginContribution:
            """
            title: Return a file without writing it directly.
            parameters:
              input: Planned site inputs.
            returns: One managed artifact.
            """
            return PluginContribution({}, (GeneratedArtifact(path, b''),))

        return SimpleNamespace(doukimd_contribute=doukimd_contribute)

    entries = [
        SimpleNamespace(
            name='first', load=lambda: provider('reports/data.json')
        ),
        SimpleNamespace(name='second', load=lambda: provider(target)),
    ]
    monkeypatch.setattr('doukimd.plugins.entry_points', lambda **kw: entries)
    with pytest.raises(BuildError, match='collides'):
        check_site(config)
