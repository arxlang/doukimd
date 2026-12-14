"""
title: Project menus, scoped APIs, authored layouts, and branding assets.
"""

from __future__ import annotations

import json
import re
import shutil

from pathlib import Path
from typing import cast

import pytest
import yaml

from doukimd.build import compile_site
from doukimd.errors import BuildError
from doukimd.routing import check_output_routes
from doukimd.runtime import typechecked


@typechecked
def configure(project: Path, settings: dict[str, object]) -> Path:
    """
    title: Extend a fixture configuration with literal settings.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      settings:
        description: Validated settings controlling the current operation.
    returns:
      description: Path to the updated fixture configuration.
    """
    path = project / 'doukimd.yaml'
    current = cast(dict[str, object], yaml.safe_load(path.read_text()))
    current.update(settings)
    path.write_text(yaml.safe_dump(current), encoding='utf-8')
    return path


@typechecked
def test_product_navigation_and_source_scope(example: Path) -> None:
    """
    title: Select product menus for authored and generated pages.
    parameters:
      example:
        description: Copy of the complete example project.
    """
    shutil.copytree(example / 'src', example / 'other-src')
    (example / 'docs/product').mkdir()
    (example / 'docs/product/index.md').write_text('# Overview\n\n## Start')
    (example / 'docs/index.md').write_text('# Home')
    config = configure(
        example,
        {
            'api': {
                'sources': [
                    {'name': 'first', 'root': 'src'},
                    {'name': 'second', 'root': 'other-src'},
                ]
            },
            'navigation': {
                'navbar': [
                    {'title': 'Product', 'path': 'product/index.md#start'},
                    {
                        'title': 'Tools',
                        'children': [
                            {
                                'title': 'Repository',
                                'url': 'https://example.com/repo',
                            },
                            {
                                'title': 'Contact',
                                'url': 'mailto:docs@example.com',
                            },
                        ],
                    },
                ],
                'default_sidebar': 'project',
                'sidebars': [
                    {
                        'id': 'project',
                        'title': 'Project',
                        'items': [
                            {'title': 'Home', 'path': 'index.md'},
                            {'title': 'All APIs', 'api': '*'},
                        ],
                    },
                    {
                        'id': 'product',
                        'title': 'Product',
                        'paths': ['product/', 'api/python/first/'],
                        'items': [
                            {
                                'title': 'Learn',
                                'children': [
                                    {
                                        'title': 'Introduction',
                                        'path': 'product/index.md',
                                    },
                                ],
                            },
                            {'title': 'Python API', 'api': 'first'},
                        ],
                    },
                ],
            },
        },
    )
    result = compile_site(config)
    html = result.files['api/python/first/example.add.html'].decode()
    sidebar = html.partition('<nav aria-label="Documentation">')[2]
    sidebar = sidebar.partition('</nav>')[0]
    assert 'Python API' in sidebar and 'Introduction' in sidebar
    assert 'second' not in sidebar and 'All APIs' not in sidebar
    assert 'href="example.add.html" aria-current="page"' in sidebar
    assert 'href="../../../product/index.html#start"' in html
    assert '<span class="nav-group"><span class="nav-label">Tools' in html
    assert 'href="https://example.com/repo"' in html
    home = result.files['index.html'].decode()
    assert 'All APIs' in home and 'first / example' in home
    assert 'second / example' in home
    # Explicit page choice overrides a matching product prefix.
    (example / 'docs/product/index.md').write_text(
        '---\nsidebar: project\n---\n# Overview\n\n## Start'
    )
    selected = compile_site(config).files['product/index.html'].decode()
    sidebar = selected.partition('<nav aria-label="Documentation">')[2]
    assert 'All APIs' in sidebar.partition('</nav>')[0]


@typechecked
def test_layout_branding_html_and_template_blocks(project: Path) -> None:
    """
    title: Render a landing page with local branding and reusable theme.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    (project / 'docs/images').mkdir()
    (project / 'docs/images/logo.svg').write_text('<svg></svg>')
    (project / 'docs/favicon.ico').write_bytes(b'icon')
    (project / 'docs/styles.css').write_text('.hero { display: grid; }')
    (project / 'docs/nested').mkdir()
    (project / 'docs/nested/page.md').write_text(
        '# Guide\n\n[Hero](../index.md#hero)\n\n## Learn'
    )
    (project / 'docs/index.md').write_text(
        '---\nlayout: landing\nhtml: true\nrender: jinja\n'
        'template: home.html\n---\n'
        '<section id="hero" class="hero">\n\n'
        '# {{ project.name }}\n\n'
        '<img src="images/logo.svg" alt="Logo" />\n'
        '<a href="nested/page.md?view=all#learn">Start &amp; learn</a>\n'
        '<!-- retained -->&#169;\n\n</section>\n'
    )
    (project / 'theme').mkdir()
    (project / 'theme/home.html').write_text(
        '{% extends "page.html" %}{% block head %}'
        '<meta name="custom" content="yes">{% endblock %}'
        '{% block footer %}<footer>Custom footer</footer>{% endblock %}'
    )
    config = configure(
        project,
        {
            'site': {
                'title': 'Test',
                'description': 'A <compiler>',
                'logo': 'images/logo.svg',
                'logo_alt': 'Test logo',
                'favicon': 'favicon.ico',
            },
            'assets': ['images/**', 'favicon.ico', 'styles.css'],
            'theme': {'directory': 'theme', 'stylesheets': ['styles.css']},
        },
    )
    result = compile_site(config)
    html = result.files['index.html'].decode()
    assert 'page-layout-landing' in html
    assert '<nav aria-label="Documentation">' not in html
    assert 'aria-label="On this page"' not in html
    assert '<div class="page-heading">' not in html
    assert '<section id="hero" class="hero">' in html
    assert '<h1 id="test">test</h1>' in html
    assert 'href="nested/page.html?view=all#learn"' in html
    assert 'Start &amp; learn' in html and '<!-- retained -->' in html
    assert '<meta name="custom" content="yes">' in html
    assert 'A &lt;compiler&gt;' in html
    assert '<footer>Custom footer</footer>' in html
    nested = result.files['nested/page.html'].decode()
    assert 'href="../styles.css"' in nested
    assert 'href="../favicon.ico"' in nested
    assert 'src="../images/logo.svg" alt="Test logo"' in nested
    assert result.files['images/logo.svg'] == b'<svg></svg>'
    # HTML opt-in is page-local and cannot leak from earlier parses.
    (project / 'docs/nested/page.md').write_text(
        '---\nlayout: full\nsidebar: false\ntoc: false\nshow_title: false\n'
        '---\n# Guide\n\n## Learn\n\n<div>Escaped</div>\n'
    )
    plain = compile_site(config).files['nested/page.html'].decode()
    assert '&lt;div&gt;Escaped&lt;/div&gt;' in plain
    assert 'layout--no-sidebar layout--no-toc' in plain
    assert '<div class="page-heading">' not in plain


@typechecked
def test_authored_html_does_not_enable_docstring_html(example: Path) -> None:
    """
    title: Keep docstring HTML escaped even inside an HTML-enabled page.
    parameters:
      example:
        description: Copy of the complete example project.
    """
    source = example / 'src/example.py'
    source.write_text(
        source.read_text().replace('Example API', '<div>Example API</div>')
    )
    (example / 'docs/index.md').write_text(
        '---\nhtml: true\n---\n::: api example\n:::\n'
    )
    result = compile_site(example / 'doukimd.yaml')
    assert (
        '&lt;div&gt;Example API&lt;/div&gt;'
        in result.files['index.html'].decode()
    )


@pytest.mark.parametrize(
    ('settings', 'message'),
    [
        ({'navbar': [{'title': 'Bad', 'url': 'https://['}]}, 'Invalid URL'),
        ({'navbar': [{'title': 'Bad', 'path': 'https://['}]}, 'Invalid page'),
        ({'navbar': [{'title': 'Bad', 'path': 'missing.md'}]}, 'Unknown page'),
        (
            {'navbar': [{'title': 'Bad', 'path': 'index.md#missing'}]},
            'Unknown heading',
        ),
        (
            {'navbar': [{'title': 'Bad', 'path': '../index.md'}]},
            'Invalid page',
        ),
        (
            {'navbar': [{'title': 'Bad', 'url': 'javascript:alert(1)'}]},
            'Invalid URL',
        ),
        ({'navbar': [{'title': 'Bad', 'api': '*'}]}, 'not generated'),
        (
            {
                'navbar': [
                    {'title': 'Bad', 'path': 'index.md', 'url': 'https://a.b'}
                ]
            },
            'one of',
        ),
        ({'navbar': [{'title': 'Empty'}]}, 'one of'),
        (
            {
                'navbar': [
                    {
                        'title': 'Bad',
                        'api': '*',
                        'children': [{'title': 'Home', 'path': 'index.md'}],
                    }
                ]
            },
            'own children',
        ),
        ({'default_sidebar': 'missing'}, 'Unknown default sidebar'),
        (
            {
                'sidebars': [
                    {'id': 'same', 'title': 'One', 'items': []},
                    {'id': 'same', 'title': 'Two', 'items': []},
                ]
            },
            'Duplicate sidebar',
        ),
        (
            {
                'sidebars': [
                    {
                        'id': 'bad',
                        'title': 'Bad',
                        'paths': ['../'],
                        'items': [],
                    },
                ]
            },
            'route prefix',
        ),
        (
            {
                'sidebars': [
                    {
                        'id': 'one',
                        'title': 'One',
                        'paths': ['index.html'],
                        'items': [],
                    },
                    {
                        'id': 'two',
                        'title': 'Two',
                        'paths': ['index.html'],
                        'items': [],
                    },
                ]
            },
            'Ambiguous sidebar',
        ),
    ],
)
@typechecked
def test_invalid_navigation(
    project: Path, settings: dict[str, object], message: str
) -> None:
    """
    title: Fail at configuration or route resolution for unusable menus.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      settings:
        description: Validated settings controlling the current operation.
      message:
        description: Diagnostic expected or reported for the failure.
    """
    config = configure(project, {'navigation': settings})
    with pytest.raises(BuildError, match=message):
        compile_site(config)


@pytest.mark.parametrize(
    ('text', 'message'),
    [
        ('---\nsidebar: missing\n---\n# Home', 'Unknown sidebar'),
        (
            '---\nhtml: true\n---\n<a href="missing.md">Bad</a>',
            'Unknown local target',
        ),
        (
            '---\nhtml: true\n---\n<a href="#missing">Bad</a>',
            'Unknown heading anchor',
        ),
        (
            '---\nhtml: true\n---\n<div id="same"></div>\n'
            '<span id="same"></span>',
            'Duplicate HTML id',
        ),
        (
            '---\ntemplate: ../escape.html\n---\n# Home',
            'relative project path',
        ),
        ('---\ntemplate: missing.html\n---\n# Home', 'missing.html'),
    ],
)
@typechecked
def test_invalid_presentation(project: Path, text: str, message: str) -> None:
    """
    title: Reject unknown menus, templates, HTML links, and duplicate anchors.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      text:
        description: Text content to process.
      message:
        description: Diagnostic expected or reported for the failure.
    """
    (project / 'docs/index.md').write_text(text)
    with pytest.raises(BuildError, match=message):
        compile_site(project / 'doukimd.yaml')


@pytest.mark.parametrize(
    ('settings', 'message'),
    [
        ({'assets': ['../outside/**']}, 'Invalid asset pattern'),
        ({'assets': ['missing.png']}, 'No assets match'),
        ({'assets': ['index.md']}, 'selects source'),
        ({'site': {'title': 'Test', 'logo': 'missing.svg'}}, 'not copied'),
        ({'theme': {'stylesheets': ['missing.css']}}, 'not copied'),
    ],
)
@typechecked
def test_invalid_branding(
    project: Path, settings: dict[str, object], message: str
) -> None:
    """
    title: Require branding assets to exist and be explicitly included.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      settings:
        description: Validated settings controlling the current operation.
      message:
        description: Diagnostic expected or reported for the failure.
    """
    config = configure(project, settings)
    with pytest.raises(BuildError, match=message):
        compile_site(config)


@pytest.mark.parametrize(
    'name',
    [
        'theme.css',
        'THEME.CSS',
        'search.json',
        'symbols.json',
        '.doukimd-manifest.json',
        'index.html',
        'INDEX.HTML',
    ],
)
@typechecked
def test_asset_output_collisions(project: Path, name: str) -> None:
    """
    title: Reject assets that would overwrite theme, metadata, or page outputs.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      name:
        description: Name used to identify the requested item.
    """
    (project / 'docs' / name).write_text('collision')
    config = configure(project, {'assets': [name]})
    with pytest.raises(BuildError, match='collides'):
        compile_site(config)


@typechecked
def test_source_scope_and_longest_sidebar_prefix(example: Path) -> None:
    """
    title: Choose the most specific menu and reject unavailable source names.
    parameters:
      example:
        description: Copy of the complete example project.
    """
    (example / 'docs/index.md').write_text('# Home')
    settings: dict[str, object] = {
        'sidebars': [
            {
                'id': 'api',
                'title': 'API',
                'paths': ['api/'],
                'items': [{'title': 'General API', 'api': '*'}],
            },
            {
                'id': 'python',
                'title': 'Python',
                'paths': ['api/python/'],
                'items': [{'title': 'Specific API', 'api': '*'}],
            },
        ]
    }
    config = configure(example, {'navigation': settings})
    html = compile_site(config).files['api/python/example.html'].decode()
    sidebar = html.partition('<nav aria-label="Documentation">')[2]
    assert 'Specific API' in sidebar.partition('</nav>')[0]
    assert '<p class="sidebar-caption">Python</p>' in html
    config = configure(
        example,
        {'navigation': {'navbar': [{'title': 'Missing', 'api': 'missing'}]}},
    )
    with pytest.raises(BuildError, match='No API pages for source'):
        compile_site(config)


@typechecked
def test_file_directory_and_asset_case_collisions(project: Path) -> None:
    """
    title: Reject conflicts that would fail or lose files during publication.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    with pytest.raises(BuildError, match='collides'):
        check_output_routes(['assets/logo.svg', 'assets/LOGO.svg'])
    config = configure(project, {'assets': ['index.html/**']})
    (project / 'docs/index.html').mkdir()
    (project / 'docs/index.html/child.txt').write_text('child')
    with pytest.raises(BuildError, match='collides'):
        compile_site(config)


@typechecked
def test_encoded_navigation_assets_and_html_anchors(project: Path) -> None:
    """
    title: Preserve URL semantics for filenames containing spaces and hashes.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    (project / 'docs/assets').mkdir()
    (project / 'docs/assets/logo #1.svg').write_text('<svg></svg>')
    (project / 'docs/Guide #1.md').write_text(
        '---\nhtml: true\n---\n<span id="learn"></span>\n\n## Learn'
    )
    (project / 'docs/index.md').write_text(
        '---\nhtml: true\n---\n'
        '[Guide](Guide%20%231.md#learn)\n\n'
        '<a href="Guide%20%231%2Emd#learn-1">HTML link</a>\n'
    )
    config = configure(
        project,
        {
            'site': {'title': 'Test', 'logo': 'assets/logo #1.svg'},
            'navigation': {
                'navbar': [{'title': 'Guide', 'path': 'Guide%20%231.md#learn'}]
            },
        },
    )
    result = compile_site(config)
    html = result.files['index.html'].decode()
    assert 'href="Guide%20%231.html#learn"' in html
    assert 'href="Guide%20%231.html#learn-1"' in html
    assert 'src="assets/logo%20%231.svg"' in html
    assert '<h2 id="learn-1">' in result.files['Guide #1.html'].decode()


@typechecked
def test_header_does_not_duplicate_active_sidebar_tree(example: Path) -> None:
    """
    title: Keep API declarations in the sidebar and active header menus closed.
    parameters:
      example:
        description: Copy of the complete example project.
    """
    config = configure(
        example,
        {
            'navigation': {
                'navbar': [
                    {'title': 'API Docs', 'api': '*'},
                    {
                        'title': 'Selected pages',
                        'children': [
                            {
                                'title': 'Addition',
                                'path': 'api/python/example.add.html',
                            },
                        ],
                    },
                ]
            }
        },
    )
    result = compile_site(config)
    html = result.files['api/python/example.add.html'].decode()
    header = html.partition('<nav class="site-navbar"')[2].partition('</nav>')[
        0
    ]
    sidebar = html.partition('<nav aria-label="Documentation">')[2]
    sidebar = sidebar.partition('</nav>')[0]
    assert 'href="../"' in header and 'API Docs</span>' in header
    assert 'api-kind--' not in header
    assert '<details open>' not in header
    assert '<summary><span class="nav-group">' in header
    assert 'href="example.add.html"' in header
    assert sidebar.count('api-kind--function') == 1
    assert 'class="sidebar-group"' not in sidebar
    assert (
        len(re.findall(r'<details class="api-module"[^>]* open>', sidebar))
        == 1
    )
    assert 'href="example.add.html" aria-current="page"' in sidebar
    index = result.files['api/index.html'].decode()
    header = index.partition('<nav class="site-navbar"')[2].partition(
        '</nav>'
    )[0]
    assert 'href="./" aria-current="page"' in header


@pytest.mark.parametrize('roots', [1, 2])
@typechecked
def test_header_scoped_api_uses_package_entry_points(
    example: Path, roots: int
) -> None:
    """
    title: Preserve named-source routing without recursive header API menus.
    parameters:
      example:
        description: Copy of the complete example project.
      roots:
        description: Top-level entries in the selected hierarchy.
    """
    if roots == 2:
        (example / 'src/extra.py').write_text('"""title: Extra API."""')
    config = configure(
        example,
        {
            'api': {'sources': [{'name': 'selected', 'root': 'src'}]},
            'navigation': {
                'navbar': [{'title': 'Python API', 'api': 'selected'}]
            },
        },
    )
    result = compile_site(config)
    html = result.files['api/python/selected/example.html'].decode()
    header = html.partition('<nav class="site-navbar"')[2].partition('</nav>')[
        0
    ]
    sidebar = html.partition('<nav aria-label="Documentation">')[2]
    sidebar = sidebar.partition('</nav>')[0]
    assert 'api-kind--function' not in header
    assert '<details open>' not in header
    assert 'api-kind--function' in sidebar
    if roots == 1:
        assert 'href="example.html" aria-current="page"' in header
        assert 'api-kind--module' not in header
    else:
        assert header.count('api-kind--module') == 2
        assert 'href="extra.html"' in header
        assert 'href="example.html" aria-current="page"' in header


@pytest.mark.parametrize('framework', ['bootstrap', 'none'])
@typechecked
def test_api_module_accordion_keeps_class_members_in_content(
    example: Path, framework: str
) -> None:
    """
    title: Keep one module group and flat class links on every member page.
    parameters:
      example:
        description: Copy of the complete example project.
      framework:
        description: Selected bundled CSS framework.
    """
    source = example / 'src/example.py'
    source.write_text(
        source.read_text() + '\nclass Widget:\n'
        '    """title: Widget."""\n'
        '    def create(self) -> None:\n'
        '        """title: Create a widget."""\n'
        '\nclass Other:\n'
        '    """title: Another widget."""\n'
        '    def create(self) -> None:\n'
        '        """title: Create another widget."""\n'
    )
    config = configure(example, {'theme': {'framework': framework}})
    result = compile_site(config)
    html = result.files['api/python/example.Widget.create.html'].decode()
    sidebar = html.partition('<nav aria-label="Documentation">')[2]
    sidebar = sidebar.partition('</nav>')[0]
    assert 'class="sidebar-group"' not in sidebar
    assert (
        len(re.findall(r'<details class="api-module"[^>]* open>', sidebar))
        == 1
    )
    assert 'api-section' not in sidebar and 'api-breadcrumbs' not in sidebar
    assert 'href="../"' in sidebar
    assert 'href="example.html"' in sidebar
    assert 'href="example.Widget.html"' in sidebar
    assert 'href="example.Other.html"' in sidebar
    assert 'href="example.Other.create.html"' not in sidebar
    assert 'href="example.add.html"' in sidebar
    assert 'href="example.Widget.create.html"' not in sidebar
    assert 'href="example.Widget.html" aria-current="location"' in sidebar
    assert 'api-kind--method' not in sidebar
    assert 'api-kind--class' in sidebar
    overview = result.files['api/python/example.Widget.html'].decode()
    assert 'href="example.Widget.html" aria-current="page">' in overview
    main = overview.partition('<main id="content">')[2].partition('</main>')[0]
    assert 'href="example.Widget.create.html"' in main
    module = result.files['api/python/example.html'].decode()
    module = module.partition('<nav aria-label="Documentation">')[2]
    module = module.partition('</nav>')[0]
    assert (
        len(re.findall(r'<details class="api-module"[^>]* open>', module)) == 1
    )
    assert (
        'href="example.html" aria-label="example module overview"'
        ' aria-current="page">Module overview</a>' in module
    )
    assert 'href="example.Widget.html"' in module
    assert 'href="example.Other.html"' in module
    assert 'href="example.Widget.create.html"' not in module
    assert 'api-kind--class' in module
    index = result.files['api/index.html'].decode()
    index = index.partition('<nav aria-label="Documentation">')[2]
    index = index.partition('</nav>')[0]
    assert (
        len(re.findall(r'<details class="api-module"[^>]* open>', index)) == 1
    )
    assert 'href="python/example.html"' in index
    assert 'python/example.Widget.html' in index


@typechecked
def test_nested_page_accordions_and_overview_links(project: Path) -> None:
    """
    title: Give nested page groups separate toggles and navigable overviews.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    (project / 'docs/deep.md').write_text('# Deep page')
    config = configure(
        project,
        {
            'navigation': {
                'default_sidebar': 'guide',
                'sidebars': [
                    {
                        'id': 'guide',
                        'title': 'Guide',
                        'items': [
                            {
                                'title': 'Learn & explore',
                                'path': 'index.md',
                                'children': [
                                    {
                                        'title': 'Concepts',
                                        'children': [
                                            {
                                                'title': 'A deep page',
                                                'path': 'deep.md',
                                            }
                                        ],
                                    }
                                ],
                            },
                            {
                                'title': 'Elsewhere',
                                'children': [
                                    {
                                        'title': 'Repository',
                                        'url': 'https://example.com',
                                    }
                                ],
                            },
                        ],
                    }
                ],
            }
        },
    )
    result = compile_site(config)
    sidebar = result.files['deep.html'].decode()
    sidebar = sidebar.partition('<nav aria-label="Documentation">')[2]
    sidebar = sidebar.partition('</nav>')[0]
    assert sidebar.count('<details class="sidebar-group" open>') == 2
    assert sidebar.count('<details class="sidebar-group">') == 1
    assert sidebar.count('class="sidebar-overview"') == 1
    assert 'href="index.html" aria-label="Learn &amp; explore overview"' in (
        sidebar
    )
    assert 'href="deep.html" aria-current="page"' in sidebar
    assert 'href="https://example.com"' in sidebar
    for summary in re.findall(
        r'<summary class="sidebar-group-title">(.*?)</summary>',
        sidebar,
        re.DOTALL,
    ):
        assert '<a ' not in summary


@pytest.mark.parametrize('current_source', ['first', 'second'])
@typechecked
def test_scoped_api_accordions_keep_package_switching(
    example: Path, current_source: str
) -> None:
    """
    title: Keep multi-root source choices local and ignore other source paths.
    parameters:
      example:
        description: Copy of the complete example project.
      current_source:
        description: Source scope of the page being processed.
    """
    (example / 'src/extra.py').write_text('"""title: Another package."""')
    shutil.copytree(example / 'src', example / 'other-src')
    (example / 'docs/index.md').write_text('# Home')
    config = configure(
        example,
        {
            'api': {
                'sources': [
                    {'name': 'first', 'root': 'src'},
                    {'name': 'second', 'root': 'other-src'},
                ]
            },
            'navigation': {
                'default_sidebar': 'selected',
                'sidebars': [
                    {
                        'id': 'selected',
                        'title': 'Selected API',
                        'items': [{'title': 'Python API', 'api': 'first'}],
                    }
                ],
            },
        },
    )
    result = compile_site(config)
    sidebar = result.files[
        f'api/python/{current_source}/example.add.html'
    ].decode()
    sidebar = sidebar.partition('<nav aria-label="Documentation">')[2]
    sidebar = sidebar.partition('</nav>')[0]
    assert 'second' not in sidebar
    assert 'first / example' in sidebar and 'first / extra' in sidebar
    assert (
        len(re.findall(r'<details class="api-module"[^>]* open>', sidebar))
        == 1
    )
    assert sidebar.count('class="api-module"') == 2
    if current_source == 'first':
        assert 'href="extra.html"' in sidebar
        assert 'href="example.add.html" aria-current="page"' in sidebar
        assert sidebar.count('aria-current="page"') == 1
    else:
        assert 'href="../first/example.html"' in sidebar
        assert 'href="../first/extra.html"' in sidebar
        assert 'aria-current="page"' not in sidebar


@typechecked
def test_separate_api_menus_have_independent_accordion_names(
    example: Path,
) -> None:
    """
    title: Scope native accordion grouping independently for nested API menus.
    parameters:
      example:
        description: Copy of the complete example project.
    """
    (example / 'src/extra.py').write_text('"""title: Extra module."""')
    config = configure(
        example,
        {
            'api': {'sources': [{'root': 'src'}]},
            'navigation': {
                'default_sidebar': 'reference',
                'sidebars': [
                    {
                        'id': 'reference',
                        'title': 'Reference',
                        'items': [
                            {'title': 'First API menu', 'api': '*'},
                            {
                                'title': 'Additional reference',
                                'children': [
                                    {'title': 'Second API menu', 'api': '*'}
                                ],
                            },
                        ],
                    }
                ],
            },
        },
    )
    html = compile_site(config).files['api/python/example.add.html'].decode()
    menus = re.findall(
        r'<section class="api-navigation"[^>]*>(.*?)</section>',
        html,
        re.DOTALL,
    )
    assert len(menus) == 2
    names: list[str] = []
    for menu in menus:
        groups = re.findall(
            r'<details class="api-module" name="([^"]+)"', menu
        )
        assert len(groups) == 2 and len(set(groups)) == 1
        assert (
            len(re.findall(r'<details class="api-module"[^>]* open>', menu))
            == 1
        )
        names.append(groups[0])
    assert names[0] != names[1]


@typechecked
def test_community_theme(project: Path) -> None:
    """
    title: Render an independent homepage and nested team from shared layouts.
    parameters:
      project: Temporary documentation project.
    """
    theme = project / 'theme'
    for name in [
        'css/base.css',
        'js/site.js',
        'js/menu.js',
        'fonts/head.woff2',
        'images/café #1.svg',
        'data/list.json',
        '.well-known/funding-manifest-urls',
    ]:
        path = theme / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
    (theme / 'js/.private').write_text('secret')
    (theme / 'page.html').write_text(
        '{% for url in extra_stylesheets %}<link href="{{ url }}">{% endfor %}'
        '{% include "menu.html" %}'
        '{% block main %}{{ content | safe }}{% endblock %}'
        '{% for url in extra_scripts %}<script src="{{ url }}"></script>'
        '{% endfor %}'
    )
    (theme / 'menu.html').write_text(
        '{% for link in navbar %}<a href="{{ link.url }}">{{ link.title }}</a>'
        '{% endfor %}{{ sidebar_title }}'
        '{% for item in navigation %}<a href="{{ item.url }}">'
        '{{ item.title }}</a>{% endfor %}'
    )
    (theme / 'cards.j2').write_text(
        '{% macro card(person) %}<img src="{{ asset_url(person.photo) }}">'
        '<strong>{{ person.name }}</strong>{% endmacro %}'
    )
    (theme / 'home.html').write_text(
        '{% extends "page.html" %}{% block main %}'
        '{% for partner in page.meta.partners %}'
        '<a href="{{ page_url(partner.page, fragment="members") }}">'
        '{{ partner.name }}</a>{% endfor %}{{ super() }}{% endblock %}'
    )
    (theme / 'team.html').write_text(
        '{% extends "page.html" %}'
        '{% from "cards.j2" import card with context %}'
        '{% block main %}<section data-doukimd-search>'
        '{% for team in page.meta.teams %}'
        '<h2>{{ team.title }}</h2>{% for member in team.members %}'
        '{{ card(member) }}{% endfor %}{% endfor %}</section>'
        '{{ page_url("page:index.md", absolute=true) }}'
        '{{ super() }}{% endblock %}'
    )
    docs = project / 'docs'
    (docs / 'index.md').write_text(
        '---\nrender: jinja\ntemplate: home.html\nlayout: landing\n'
        'meta:\n  partners: [{name: Labs, page: about/team.md}]\n---\n'
        '# Home\n\n[Meet us]({{ page_url("about/team.md", '
        'fragment="members", absolute=true) }})'
    )
    (docs / 'about').mkdir()
    (docs / 'about/team.md').write_text(
        '---\ntemplate: team.html\nrender: jinja\nhtml: true\nmeta:\n'
        '  teams:\n    - title: Maintainers\n      members:\n'
        '        - {name: "Ada & Co", photo: "images/café #1.svg"}\n'
        '---\n# Members\n\n![Photo]({{ asset_url("images/café #1.svg") }})\n'
        '<a href="{{ asset_url("data/list.json") }}">Data</a>\n\n'
        '{{ asset_url("fonts/head.woff2", absolute=true) }}\n',
        encoding='utf-8',
    )
    config = configure(
        project,
        {
            'site': {'title': 'Labs', 'base_url': 'https://example.org/labs/'},
            'routing': {'style': 'directory'},
            'theme': {
                'directory': 'theme',
                'bundled': False,
                'framework': 'none',
                'assets': [
                    'css/**',
                    'js/**',
                    'fonts',
                    'images/*',
                    'data/*.json',
                    '.well-known/funding-manifest-urls',
                ],
                'stylesheets': ['css/base.css'],
                'scripts': ['js/site.js', 'js/menu.js'],
            },
            'navigation': {
                'navbar': [{'title': 'Community', 'path': 'about/team.md'}],
                'sidebars': [
                    {
                        'title': 'People',
                        'id': 'people',
                        'paths': ['about/'],
                        'items': [{'title': 'Start', 'path': 'index.md'}],
                    }
                ],
            },
        },
    )
    files = compile_site(config).files
    home = files['index.html'].decode()
    team = files['about/team/index.html'].decode()
    assert '<a href="about/team/#members">Labs</a>' in home
    assert 'href="https://example.org/labs/about/team/#members"' in home
    assert '<a href="about/team/">Community</a>' in home
    assert 'People<a href="../../">Start</a>' in team
    records = json.loads(files['search.json'])
    hits = [r['url'] for r in records if 'Ada & Co' in r['text']]
    assert hits == ['about/team/']
    assert '<h2>Maintainers</h2>' in team
    assert '<strong>Ada &amp; Co</strong>' in team
    assert team.count('src="../../images/caf%C3%A9%20%231.svg"') == 2
    assert 'href="../../data/list.json"' in team
    assert 'https://example.org/labs/fonts/head.woff2' in team
    assert 'https://example.org/labs/<h1' in team
    assert 'href="../../css/base.css"' in team
    assert team.index('../../js/site.js') < team.index('../../js/menu.js')
    assert set(files) == {
        'index.html',
        'about/team/index.html',
        'css/base.css',
        'js/site.js',
        'js/menu.js',
        'fonts/head.woff2',
        'images/café #1.svg',
        'data/list.json',
        '.well-known/funding-manifest-urls',
        'symbols.json',
        'search.json',
        '.doukimd-manifest.json',
    }


@typechecked
def test_social_metadata(project: Path) -> None:
    """
    title: Resolve the same escaped metadata for bundled and custom themes.
    parameters:
      project: Temporary project with a deployment prefix.
    """
    config = configure(
        project,
        {
            'site': {
                'title': 'Home',
                'description': 'Default',
                'lang': 'pt',
                'base_url': 'https://example.org/base',
                'image': 'https://static.example.org/social.jpg',
            },
            'collections': {'all': {}},
            'feeds': [{'collection': 'all', 'output': 'docs.xml'}],
        },
    )
    docs = project / 'docs'
    (docs / 'assets').mkdir()
    (docs / 'assets/card #1.jpg').write_bytes(b'image')
    (docs / 'index.md').write_text(
        '---\nmeta: {date: "2024-01-03"}\n---\n# Home'
    )
    (docs / 'news.md').write_text("""---
title: "R&D"
meta:
  date: "2024-01-05"
  updated: "2024-04-12"
  description: 'Reports <today>'
  lang: en-GB
  image: "assets/card #1.jpg"
---
# News
""")
    files = compile_site(config).files
    home = files['index.html'].decode()
    assert '<html lang="pt"' in home
    assert 'name="description" content="Default"' in home
    assert 'content="https://static.example.org/social.jpg"' in home
    news = files['news.html'].decode()
    image = 'https://example.org/base/assets/card%20%231.jpg'
    assert '<html lang="en-GB"' in news
    assert 'property="og:title" content="R&amp;D"' in news
    assert 'name="description" content="Reports &lt;today&gt;"' in news
    assert 'property="og:description" content="Reports &lt;today&gt;"' in news
    assert 'property="article:modified_time" content="2024-04-12"' in news
    assert f'property="og:image" content="{image}"' in news
    (project / 'theme').mkdir()
    (project / 'theme/page.html').write_text(
        '{{ page.lang }} {{ page.title }} {{ page.description }} '
        '{{ page.image_url }} {{ page.canonical_url }} {{ page.updated }} '
        '{{ feeds[0].href }}'
    )
    configure(
        project,
        {
            'theme': {
                'directory': 'theme',
                'framework': 'none',
                'bundled': False,
            }
        },
    )
    assert compile_site(config).files['news.html'].decode() == (
        f'en-GB R&amp;D Reports &lt;today&gt; {image} '
        'https://example.org/base/news.html 2024-04-12 '
        'https://example.org/base/docs.xml'
    )
