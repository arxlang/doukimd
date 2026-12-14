"""
title: Framework selection, local assets, and semantic API labels.
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import subprocess

from pathlib import Path
from typing import get_args

import pytest

from doukimd.api import collect_api
from doukimd.build import compile_site
from doukimd.config import load_config
from doukimd.errors import BuildError
from doukimd.models import ThemeSettings
from doukimd.runtime import typechecked
from doukimd.theme import palette_colors


@typechecked
def test_bundled_bootstrap_is_default_and_offline(example: Path) -> None:
    """
    title: Ship pinned local CSS with its license and nested-page URLs.
    parameters:
      example:
        description: Copy of the complete example project.
    """
    assert ThemeSettings().framework == 'bootstrap'
    result = compile_site(example / 'doukimd.yaml')
    css = result.files['_doukimd/bootstrap/bootstrap.min.css']
    integrity = base64.b64encode(hashlib.sha384(css).digest()).decode()
    assert integrity == (
        'sRIl4kxILFvY47J16cr9ZwB07vP4J8+LH7qKQnuqkuIAvNWLzeN8tE5YBujZqJLB'
    )
    assert b'MIT License' in result.files['_doukimd/bootstrap/LICENSE']
    html = result.files['api/python/example.add.html'].decode()
    assert 'href="../../_doukimd/bootstrap/bootstrap.min.css"' in html
    assert 'src="../../theme.js"' in html
    assert 'https://' not in html
    assert html.count('<h1') == 1
    assert '<pre class="highlight"><code>' in html
    assert '<code class="language-python"><div' not in html
    assert 'api-kind--function">function</span>' in html
    assert 'data-color-mode="auto"' in html
    assert b'[data-bs-theme="light"] .highlight' in result.files['theme.css']
    assert b'[data-bs-theme="dark"] .highlight' in result.files['theme.css']


@pytest.mark.parametrize('mode', ['light', 'dark', 'auto'])
@typechecked
def test_framework_none_and_color_defaults(project: Path, mode: str) -> None:
    """
    title: Preserve the bundled layout and controls without Bootstrap.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      mode:
        description: Selected rendering or appearance mode.
    """
    path = project / 'doukimd.yaml'
    path.write_text(
        path.read_text()
        + f'theme:\n  framework: none\n  color_mode: {mode}\n',
        encoding='utf-8',
    )
    result = compile_site(path)
    html = result.files['index.html'].decode()
    assert '_doukimd/bootstrap/bootstrap.min.css' not in result.files
    assert 'bootstrap.min.css' not in html
    assert 'Color mode' in html
    assert f'data-color-mode="{mode}"' in html
    expected = 'light' if mode == 'auto' else mode
    assert f'data-bs-theme="{expected}"' in html


@pytest.mark.parametrize(
    'setting',
    [
        'framework: unknown',
        'framework: false',
        'color_mode: blue',
        'color_mode: 1',
        'palette: unknown',
        'palette: 1',
    ],
)
@typechecked
def test_unknown_theme_options_fail(project: Path, setting: str) -> None:
    """
    title: Reject unsupported frontend frameworks and invalid color modes.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      setting:
        description: Configuration setting varied by the test.
    """
    path = project / 'doukimd.yaml'
    path.write_text(
        path.read_text() + f'theme:\n  {setting}\n', encoding='utf-8'
    )
    with pytest.raises(BuildError, match='config'):
        compile_site(path)


@typechecked
def test_class_methods_have_distinct_labels(example: Path) -> None:
    """
    title: Classify methods by their actual parent and retain summary links.
    parameters:
      example:
        description: Copy of the complete example project.
    """
    source = example / 'src/example.py'
    source.write_text(
        source.read_text() + '\nclass Widget:\n'
        '    """title: Widget."""\n'
        '    @staticmethod\n'
        '    def create() -> None:\n'
        '        """title: Create a widget."""\n',
        encoding='utf-8',
    )
    inventory = collect_api(example, load_config(example / 'doukimd.yaml'))
    assert inventory['python:example.Widget.create'].kind == 'method'
    result = compile_site(example / 'doukimd.yaml')
    html = result.files['api/python/example.Widget.create.html'].decode()
    assert 'api-kind--method">method</span>' in html
    assert (
        'api-kind--class">class</span>'
        in result.files['api/python/example.Widget.html'].decode()
    )
    assert (
        'api-kind--module">module</span>'
        in result.files['api/python/example.html'].decode()
    )
    assert (
        '<h2 id="methods">Methods</h2>'
        in result.files['api/python/example.Widget.html'].decode()
    )
    symbols = json.loads(result.files['symbols.json'])['symbols']
    assert symbols['python:example.Widget.create']['kind'] == 'method'


@typechecked
def test_frontend_preferences() -> None:
    """
    title: Exercise the shipped JavaScript with browser event contracts.
    """
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node is required only for frontend regression checks')
    directory = Path(__file__).parent
    subprocess.run(
        [
            node,
            str(directory / 'theme.cjs'),
            str(directory.parent / 'src/doukimd/themes/default/theme.js'),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )


@pytest.mark.parametrize(
    'palette', ['terracotta', 'ocean', 'forest', 'violet', 'slate']
)
@pytest.mark.parametrize('mode', ['light', 'dark'])
@typechecked
def test_palette_output(project: Path, palette: str, mode: str) -> None:
    """
    title: Ship every preset offline with configuration and reader choices.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      palette:
        description: Selected semantic color palette.
      mode:
        description: Selected rendering or appearance mode.
    """
    path = project / 'doukimd.yaml'
    path.write_text(
        path.read_text() + f'theme:\n  palette: {palette}\n'
        f'  color_mode: {mode}\n  framework: none\n',
        encoding='utf-8',
    )
    result = compile_site(path)
    html = result.files['index.html'].decode()
    assert f'data-palette="{palette}"' in html
    assert f'data-bs-theme="{mode}"' in html
    assert 'aria-label="Color palette"' in html
    for name in palette_colors():
        assert f'<option value="{name}">' in html
        assert f'[data-palette="{name}"]'.encode() in result.files['theme.css']
    assert b'MIT License' in result.files['_doukimd/radix/LICENSE']
    assert 'https://' not in html


@typechecked
def test_palette_contrast_and_configuration_match() -> None:
    """
    title: Keep all preset text readable across both color modes.
    """
    presets = palette_colors()
    assert set(presets) == set(
        get_args(ThemeSettings.model_fields['palette'].annotation)
    )
    assert ThemeSettings().palette == 'terracotta'
    for name, modes in presets.items():
        assert set(modes) == {'light', 'dark'}
        for mode, colors in modes.items():
            for foreground, background in [
                ('text', 'bg'),
                ('text', 'surface'),
                ('muted', 'bg'),
                ('muted', 'surface'),
                ('accent', 'bg'),
                ('accent', 'surface'),
                ('active', 'accent-soft'),
                ('text', 'code'),
            ]:
                first = relative_luminance(colors[foreground])
                second = relative_luminance(colors[background])
                contrast = (max(first, second) + 0.05) / (
                    min(first, second) + 0.05
                )
                assert contrast >= 4.5, (
                    name,
                    mode,
                    foreground,
                    background,
                    contrast,
                )


@typechecked
def relative_luminance(color: str) -> float:
    """
    title: Compute WCAG sRGB relative luminance for a bundled hex color.
    parameters:
      color:
        description: Hexadecimal color to inspect.
    returns:
      description: Relative luminance of the supplied sRGB color.
    """
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return sum(
        value * weight
        for value, weight in zip(linear, (0.2126, 0.7152, 0.0722))
    )


@pytest.mark.parametrize('search', [True, False])
@pytest.mark.parametrize('framework', ['bootstrap', 'none'])
@typechecked
def test_independent_theme_resources(
    project: Path, search: bool, framework: str
) -> None:
    """
    title: Keep search data and framework independent of default presentation.
    parameters:
      project: Temporary documentation project.
      search: Whether to build the index.
      framework: Selected framework.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        config.read_text()
        + 'theme:\n  directory: theme\n  bundled: false\n'
        + f'  framework: {framework}\n'
        f'search:\n  enabled: {str(search).lower()}\n'
    )
    (project / 'theme').mkdir()
    with pytest.raises(BuildError, match=r'page\.html'):
        compile_site(config)
    (project / 'theme/page.html').write_text(
        '{{ stylesheet }}|{{ theme_script }}|{{ search_script }}|'
        '{{ search_index_url }}|{{ framework_stylesheet }}|'
        '{{ content | safe }}'
    )
    (project / 'docs/index.md').write_text('# Code\n\n~~~python\nx = 1\n~~~')
    files = compile_site(config).files
    html = files['index.html'].decode()
    assert html.startswith('None|None|None|')
    assert ('search.json' in files) == ('search.json' in html) == search
    bootstrap = '_doukimd/bootstrap/bootstrap.min.css'
    assert (
        (bootstrap in files)
        == (bootstrap in html)
        == (framework == 'bootstrap')
    )
    assert '<pre class="highlight"><code><span' in html
    assert (
        not {'theme.css', 'theme.js', 'search.js', '_doukimd/radix/LICENSE'}
        & files.keys()
    )


@typechecked
def test_ordered_scripts(project: Path) -> None:
    """
    title: Rebase ordered scripts from both asset roots in the default layout.
    parameters:
      project: Temporary documentation project.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        config.read_text()
        + 'theme:\n  directory: theme\n  assets: [last.js]\n'
        '  scripts: [assets/z first.js, last.js]\n'
    )
    (project / 'theme').mkdir()
    (project / 'theme/last.js').write_text('last()')
    (project / 'docs/assets').mkdir()
    (project / 'docs/assets/z first.js').write_text('first()')
    (project / 'docs/sub').mkdir()
    (project / 'docs/sub/item.md').write_text('# Item')
    html = compile_site(config).files['sub/item.html'].decode()
    assert html.index('src="../assets/z%20first.js" defer') < html.index(
        'src="../last.js" defer'
    )
    config.write_text(
        config.read_text().replace(', last.js]', ', missing.js]')
    )
    with pytest.raises(BuildError, match='not copied'):
        compile_site(config)
