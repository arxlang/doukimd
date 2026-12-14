"""
title: Cross-phase build and template contracts.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from click.testing import CliRunner

from doukimd.build import (
    MANIFEST,
    build_site,
    check_site,
    compile_site,
    page_catalog,
)
from doukimd.cli import main
from doukimd.errors import BuildError
from doukimd.runtime import typechecked


@typechecked
def test_full_example_and_repeatability(example: Path) -> None:
    """
    title: Build APIs, templates, references, and stable repeat output.
    parameters:
      example:
        description: Copy of the complete example project.
    """
    path = example / 'doukimd.yaml'
    first = build_site(path)
    first_files = dict(first.files)
    second = build_site(path)
    assert first_files == second.files
    assert first.page_count == 5
    index = first.files['index.html'].decode()
    assert 'Python 3.10\u20133.14' in index
    assert 'Install the package for example' in index
    assert 'href="api/python/example.add.html"' in index
    assert 'First value.' in index
    assert 'helper' not in first.files['symbols.json'].decode()
    plain = first.files['plain.html'].decode()
    assert '{{ values }}' in plain
    assert 'not_a_real_symbol' in plain
    symbols = json.loads(first.files['symbols.json'])
    assert symbols['schema_version'] == 1
    line = symbols['symbols']['python:example.add']['line']
    source = (example / 'src/example.py').read_text().splitlines()
    assert source[line - 1].strip() == '@public'
    assert json.loads(first.files[MANIFEST])['generator'] == 'doukimd'
    assert dict(first.files) == compile_site(path).files
    entries = json.loads(first.files['search.json'])
    records = page_catalog(path)
    assert {record.output_path for record in records} == {
        route for route in first.files if route.endswith('.html')
    }
    assert {entry['url'].split('#')[0] for entry in entries} == {
        'index.html',
        'plain.html',
        'api/',
        'api/python/example.html',
        'api/python/example.add.html',
    }
    assert {record.public_path for record in records} == {
        '/' + entry['url'].split('#')[0] for entry in entries
    }


@typechecked
def test_check_does_not_write(project: Path) -> None:
    """
    title: Validate all output without creating the target directory.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    result = check_site(project / 'doukimd.yaml')
    assert result.page_count == 1
    assert result.files == {}
    assert not (project / 'build').exists()
    checked = CliRunner().invoke(
        main, ['check', '--config', str(project / 'doukimd.yaml')]
    )
    assert checked.exit_code == 0
    assert 'Checked 1 pages' in checked.output


@typechecked
def test_cli_error_and_version(project: Path) -> None:
    """
    title: Surface build diagnostics and command help without tracebacks.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    runner = CliRunner()
    assert runner.invoke(main, ['--help']).exit_code == 0
    assert runner.invoke(main, ['--version']).exit_code == 0
    assert runner.invoke(main, ['build', '--help']).exit_code == 0
    for command in ['build', 'check']:
        result = runner.invoke(
            main, [command, '--config', str(project / 'missing')]
        )
        assert result.exit_code == 1
        assert '[config]' in result.output
    result = runner.invoke(
        main, ['build', '--config', str(project / 'doukimd.yaml')]
    )
    assert result.exit_code == 0


@pytest.mark.parametrize(
    ('body', 'message'),
    [
        ('---\nunknown: true\n---\nHi', 'metadata'),
        ('---\ntitle: missing closing delimiter', 'Unterminated'),
        ('---\nrender: jinja\n---\n{{ page.meta.missing }}', 'template'),
        ('---\nrender: jinja\n---\n{% include "missing.md" %}', 'template'),
        ('---\nrender: jinja\n---\n{% broken %}', 'template'),
        ('::: api python:missing\n:::', 'Unknown API'),
        ('::: api python:missing', 'Unterminated API'),
        ('::: api python:missing\nunknown: 1\n:::', 'markdown'),
        ('::: api python:missing\nshow_source: "yes"\n:::', 'markdown'),
        ('See {@api python:missing}.', 'No generated API page'),
        ('[Missing](missing.md)', 'Unknown local target'),
        ('[Missing](index.ipynb)', 'Unknown local target'),
        ('[Unsafe](%2e%2e/private.md)', 'Unsafe local path'),
        ('[Missing](#missing)', 'Unknown heading anchor'),
        ('![Missing](assets/missing.png)', 'Unknown local target'),
    ],
)
@typechecked
def test_build_failures_preserve_previous_output(
    project: Path, body: str, message: str
) -> None:
    """
    title: Never replace the last successful site after invalid input.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      body:
        description: Page body before final HTML rendering.
      message:
        description: Diagnostic expected or reported for the failure.
    """
    config = project / 'doukimd.yaml'
    before = build_site(config)
    previous_html = before.files['index.html']
    (project / 'docs/index.md').write_text(body, encoding='utf-8')
    with pytest.raises(BuildError, match=message):
        build_site(config)
    assert (project / 'build/index.html').read_bytes() == previous_html


@typechecked
def test_metadata_templates_and_escaping(project: Path) -> None:
    """
    title: Separate metadata, Markdown composition, and HTML escaping.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    (project / 'doukimd.yaml').write_text(
        'site:\n  title: "<Docs>"\nproject:\n  name: test\n'
        'data:\n  info: data.yaml\n',
        encoding='utf-8',
    )
    (project / 'data.yaml').write_text(
        'value: "{{ should_not_run }}"\n', encoding='utf-8'
    )
    (project / 'includes').mkdir()
    (project / 'includes/snippet.md').write_text(
        'Included {{ project.name }}', encoding='utf-8'
    )
    (project / 'docs/index.md').write_text(
        '---\ntitle: "<Page>"\nrender: jinja\n'
        'meta:\n  label: "**literal**"\n---\n'
        '{{ page.meta.label | md_text }}\n\n'
        '{{ data.info.value }}\n\n'
        '{% include "snippet.md" %}\n\n'
        '{% raw %}{{ missing }}{% endraw %}\n',
        encoding='utf-8',
    )
    html = compile_site(project / 'doukimd.yaml').files['index.html'].decode()
    assert '&lt;Docs&gt;' in html
    assert '&lt;Page&gt;' in html
    assert '**literal**' in html
    assert '<strong>literal</strong>' not in html
    assert '{{ should_not_run }}' in html
    assert '{{ missing }}' in html
    assert 'Included test' in html


@typechecked
def test_links_anchors_assets_and_highlighting(project: Path) -> None:
    """
    title: Resolve forward page links and preserve literal fenced directives.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    (project / 'docs/assets').mkdir()
    (project / 'docs/assets/logo.txt').write_text('asset', encoding='utf-8')
    (project / 'docs/nested').mkdir()
    (project / 'docs/nested/other.md').write_text(
        '---\ntitle: Other\n---\n# Repeated\n\n# Repeated\n',
        encoding='utf-8',
    )
    (project / 'docs/index.md').write_text(
        '# Home\n\n[Forward](nested/other.md?x=1#repeated-1)\n'
        '[External](https://example.com/)\n[Root](/unknown)\n'
        '![Logo](assets/logo.txt)\n'
        '\n```unknown-language\nliteral <value>\n```\n'
        '\n```python\nvalue = 1\n```\n'
        '\n```markdown\n::: api python:missing\n:::\n```\n'
        '\n    ::: api python:missing\n    :::\n',
        encoding='utf-8',
    )
    result = compile_site(project / 'doukimd.yaml')
    html = result.files['index.html'].decode()
    assert 'nested/other.html?x=1#repeated-1' in html
    assert 'id="repeated-1"' in result.files['nested/other.html'].decode()
    assert result.files['assets/logo.txt'] == b'asset'
    assert 'literal &lt;value&gt;' in html
    assert 'highlight' in html


@typechecked
def test_custom_theme_and_strict_failure(project: Path) -> None:
    """
    title: Let themes change presentation without changing API identities.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        config.read_text() + 'theme:\n  directory: theme\n',
        encoding='utf-8',
    )
    (project / 'theme').mkdir()
    theme = project / 'theme/page.html'
    theme.write_text(
        '<article>{{ page.title }}{{ content | safe }}</article>',
        encoding='utf-8',
    )
    result = compile_site(config)
    assert result.files['index.html'].startswith(b'<article>Home')
    theme.write_text('{{ missing }}', encoding='utf-8')
    with pytest.raises(BuildError, match='theme'):
        compile_site(config)


@pytest.mark.parametrize(
    'output',
    ['.', 'docs', 'docs/nested', 'includes', '../outside', '/tmp/site'],
)
@typechecked
def test_output_cannot_overlap_inputs(project: Path, output: str) -> None:
    """
    title: Reject output destinations that could overwrite project sources.
    parameters:
      project:
        description: Project configuration or temporary project directory.
      output:
        description: Saved output representation or expected destination.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        config.read_text() + f'output_dir: {output}\n', encoding='utf-8'
    )
    with pytest.raises(BuildError):
        build_site(config)


@typechecked
def test_unmanaged_output_is_preserved(project: Path) -> None:
    """
    title: Refuse replacement of existing user-owned files.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    target = project / 'build'
    target.mkdir()
    (target / 'notes.txt').write_text('keep', encoding='utf-8')
    with pytest.raises(BuildError, match='unmanaged'):
        build_site(project / 'doukimd.yaml')
    assert (target / 'notes.txt').read_text() == 'keep'


@typechecked
def test_removed_pages_do_not_leave_stale_output(project: Path) -> None:
    """
    title: Replace the complete managed site after successful compilation.
    parameters:
      project:
        description: Project configuration or temporary project directory.
    """
    extra = project / 'docs/extra.md'
    extra.write_text('# Extra', encoding='utf-8')
    config = project / 'doukimd.yaml'
    build_site(config)
    extra.unlink()
    build_site(config)
    assert not (project / 'build/extra.html').exists()


@typechecked
def test_directory_site(project: Path) -> None:
    """
    title: Resolve nested source links before rebasing for directory output.
    parameters:
      project: Minimal site with an Open Science Labs style section.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        """site:
  title: Community
  base_url: https://example.org/labs/
project: {name: labs}
routing: {style: directory}
theme: {directory: theme}
navigation:
  navbar:
    - {title: Community, path: partnership/community/index.md}
    - {title: Home, path: index.md}
    - {title: Coordinator, path: partnership/community/coordinator.md}
  sidebars:
    - id: community
      title: Participation
      paths: [partnership/community/]
      items:
        - {title: Overview, path: partnership/community/}
""",
        encoding='utf-8',
    )
    (project / 'theme').mkdir()
    (project / 'theme/page.html').write_text(
        '{{ page.url }}|{{ page.public_path }}|{{ page.canonical_url }}\n'
        '{{ content | safe }}\n{{ home_url }}\n'
        '{% for item in navbar %}{{ item.url }} {{ item.active }} '
        '{{ item.current }}\n{% endfor %}'
        '{{ sidebar_title }} {% for item in navigation %}'
        '{{ item.url }}{% endfor %}'
    )
    docs = project / 'docs'
    section = docs / 'partnership/community'
    section.mkdir(parents=True)
    (section / 'index.md').write_text(
        '---\nhtml: true\n---\n# Community\n\n## Scope\n\n'
        '<a id="covidhealth-safety-policy"></a>\n\n'
        '## COVID/Health & Safety Policy'
    )
    (docs / 'assets').mkdir()
    (docs / 'assets/note.txt').write_text('Example')
    (section / 'coordinator.md').write_text(
        '---\nrender: jinja\nhtml: true\n---\n# Coordinator\n\n'
        'Body {{ page.public_path }} {{ page.canonical_url }}\n\n'
        '[Overview](index.md?view=all#scope)\n'
        '[Policy](index.md#covidhealth-safety-policy)\n'
        '[Home](/labs/)\n[Scope](/partnership/community/#scope)\n'
        '[Data](../../assets/note.txt)\n'
        '<a href="/labs/partnership/community/#scope">HTML</a>\n'
        '[Guide](../../caf%C3%A9%20%231.md#intro)\n'
        '[Self](#coordinator)\n[Query](?page=2)\n',
        encoding='utf-8',
    )
    (docs / 'café #1.md').write_text('# Intro', encoding='utf-8')
    result = compile_site(config)
    records = page_catalog(config)
    assert {p.output_path for p in records} == {
        path for path in result.files if path.endswith('.html')
    }
    assert {p.public_path for p in records} == {
        '/',
        '/partnership/community/',
        '/partnership/community/coordinator/',
        '/caf%C3%A9%20%231/',
    }
    assert {p.canonical_url for p in records} == {
        'https://example.org/labs' + p.public_path for p in records
    }
    route = 'partnership/community/coordinator/'
    html = result.files[route + 'index.html'].decode()
    canonical = 'https://example.org/labs/' + route
    assert f'{route}index.html|/{route}|{canonical}' in html
    assert f'Body /{route} {canonical}' in html
    assert 'href="../?view=all#scope"' in html
    assert 'href="../#covidhealth-safety-policy"' in html
    assert html.count('href="../#scope"') == 2
    assert 'href="../../../"' in html
    assert 'href="../../../assets/note.txt"' in html
    assert 'href="../../../caf%C3%A9%20%231/#intro"' in html
    assert 'href="#coordinator"' in html and 'href="?page=2"' in html
    assert (
        '\n../../../\n../ True False\n../../../ False False\n./ True True'
        in html
    )
    assert 'Participation ../' in html
    urls = {item['url'] for item in json.loads(result.files['search.json'])}
    assert urls == {
        './',
        route,
        'partnership/community/',
        'partnership/community/#scope',
        'partnership/community/#covid-health-safety-policy',
        'caf%C3%A9%20%231/',
    }
    (section / 'index.md').write_text('[Bad](/labs/#missing)')
    with pytest.raises(BuildError, match='Unknown heading anchor'):
        compile_site(config)


@typechecked
def test_catalog_without_rendering(example: Path) -> None:
    """
    title: Expose immutable records before any plugin, Jinja or output work.
    parameters:
      example: Example with static API collection.
    """
    config = example / 'doukimd.yaml'
    config.write_text(config.read_text() + 'plugins: [absent]\n')
    (example / 'docs/index.md').write_text(
        '---\nrender: jinja\nmeta:\n  authors: [{name: Ada}]\n'
        'search: false\n---\n# Home\n{{ missing }}'
    )
    source = example / 'src/example.py'
    source.write_text(
        source.read_text() + '\nraise RuntimeError("imported")\n'
    )
    records = page_catalog(config)
    assert records == page_catalog(config)
    assert not (example / 'build').exists()
    assert {p.kind for p in records} == {'markdown', 'api-index', 'api'}
    page = next(p for p in records if p.source_key == 'index.md')
    assert page.identity == 'page:index.md'
    assert page.canonical_url is None
    assert page.meta['authors'] == ({'name': 'Ada'},)
    with pytest.raises(TypeError):
        page.meta['authors'][0]['name'] = 'Changed'
    with pytest.raises(FrozenInstanceError):
        page.title = 'Changed'
    with pytest.raises(BuildError, match='Plugin is not installed'):
        compile_site(config)


@typechecked
def test_source_selection_and_route_collisions(project: Path) -> None:
    """
    title: Exclude before loading and fail on ambiguous directory indexes.
    parameters:
      project: Temporary documentation tree.
    """
    docs = project / 'docs'
    config = project / 'doukimd.yaml'
    original = config.read_text()
    (docs / 'about').mkdir()
    (docs / 'about.md').write_text('# About')
    (docs / 'about/index.md').write_text('# Other')
    previous = dict(build_site(config).files)
    config.write_text(original + 'routing: {style: directory}\n')
    for operation in [page_catalog, build_site]:
        with pytest.raises(BuildError, match='Duplicate route'):
            operation(config)
    for name, data in previous.items():
        assert (project / 'build' / name).read_bytes() == data
    (docs / 'draft.md').write_text('---\ninvalid: true\n---\n')
    for folder in [docs, docs / 'about']:
        checkpoints = folder / '.ipynb_checkpoints'
        checkpoints.mkdir()
        (checkpoints / 'broken.ipynb').write_text('invalid')
    config.write_text(
        config.read_text()
        + """content:
  include: [index.md, "about/**", "**/*.ipynb"]
  exclude: ["**/.ipynb_checkpoints/**"]
"""
    )
    assert [p.source_key for p in page_catalog(config)] == [
        'about/index.md',
        'index.md',
    ]
    assert build_site(config).page_count == 2


@pytest.mark.parametrize('body', [True, False])
@pytest.mark.parametrize(
    ('expression', 'message'),
    [
        ('page_url("missing.md")', 'Unknown page'),
        ('page_url("index.md", fragment="absent")', 'Unknown heading anchor'),
        ('page_url("index.md", absolute=true)', 'require site.base_url'),
        (
            'asset_url("assets/data.json", absolute=true)',
            'require site.base_url',
        ),
        ('asset_url("../outside")', 'not copied'),
        ('asset_url("missing.css")', 'not copied'),
        ('page_url(1)', 'int'),
        ('asset_url("assets/data.json", true)', 'positional'),
    ],
)
@typechecked
def test_template_link_failure(
    project: Path, body: bool, expression: str, message: str
) -> None:
    """
    title: Report invalid helper calls even outside link attributes.
    parameters:
      project: Temporary documentation project.
      body: Whether the expression appears in Markdown or the HTML shell.
      expression: Invalid Jinja call.
      message: Expected error detail.
    """
    config = project / 'doukimd.yaml'
    config.write_text(config.read_text() + 'theme: {directory: theme}\n')
    (project / 'theme').mkdir()
    (project / 'docs/assets').mkdir()
    (project / 'docs/assets/data.json').write_text('{}')
    call = '{{ ' + expression + ' }}'
    source = project / 'docs/index.md'
    source.write_text(
        '---\nrender: jinja\n---\n' + (call if body else '# Home')
    )
    (project / 'theme/page.html').write_text(
        '{{ content | safe }}' if body else call
    )
    with pytest.raises(BuildError, match=message) as caught:
        compile_site(config)
    assert caught.value.source == source


@typechecked
def test_helper_identities_and_forward_fragments(example: Path) -> None:
    """
    title: Link generated API pages and validate absolute forward references.
    parameters:
      example: Documentation project with static API pages.
    """
    config = example / 'doukimd.yaml'
    config.write_text(
        config.read_text().replace(
            'site:\n', 'site:\n  base_url: https://example.org\n'
        )
    )
    (example / 'docs/index.md').write_text(
        '---\nrender: jinja\n---\n# Start\n'
        '[Overview]({{ page_url("api:index") }})\n'
        '[Add]({{ page_url("python:example.add") }})\n'
        '{{ page_url("z #1.md", fragment="one/two", absolute=true) }}'
    )
    target = example / 'docs/z #1.md'
    target.write_text(
        '---\nhtml: true\n---\n# End\n\n<div id="one/two"></div>'
    )
    html = compile_site(config).files['index.html'].decode()
    assert 'href="api/"' in html
    assert 'href="api/python/example.add.html"' in html
    assert 'https://example.org/z%20%231.html#one%2Ftwo' in html
    target.write_text('# End')
    with pytest.raises(BuildError, match='Unknown heading anchor'):
        compile_site(config)


@typechecked
def test_output_and_source_asset_names(project: Path) -> None:
    """
    title: Keep literal source links distinct from helper links on one page.
    parameters:
      project: Temporary documentation project.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        config.read_text() + 'routing: {style: directory}\n'
        'assets: [a.svg, about/a.svg]\n'
    )
    docs = project / 'docs'
    (docs / 'about').mkdir()
    (docs / 'a.svg').write_text('root')
    (docs / 'about/a.svg').write_text('nested')
    (docs / 'about.md').write_text(
        '---\nrender: jinja\n---\n# About\n\n[Root](a.svg)\n'
        '[Nested]({{ asset_url("about/a.svg") }})'
    )
    html = compile_site(config).files['about/index.html'].decode()
    assert 'href="../a.svg">Root' in html
    assert 'href="a.svg">Nested' in html


@typechecked
def test_collection_example() -> None:
    """
    title: Use one notebook in a date-ordered blog and numbered tutorials.
    """
    root = Path(__file__).parents[1] / 'examples/collections'
    result = compile_site(root / 'doukimd.yaml')
    assert result.page_count == 6
    rss = ET.fromstring(result.files['feed.xml'])
    assert [item.text for item in rss.findall('channel/item/guid')] == [
        f'https://example.org/club/blog/{slug}/'
        for slug in ('moon', 'observing', 'stars')
    ]
    assert len(ET.fromstring(result.files['sitemap.xml'])) == 6
    home = result.files['index.html'].decode()
    recent = home.split('id="recent-articles"')[1].split('</ul>')[0]
    assert recent.index('blog/moon/') < recent.index('blog/observing/')
    assert 'blog/stars/' not in recent
    lessons = home.split('id="observing-tutorials"')[1].split('</ol>')[0]
    assert lessons.index('tutorials/log/') < lessons.index('blog/observing/')
    notebook = result.files['blog/observing/index.html'].decode()
    assert 'href="../../tutorials/log/">First lesson' in notebook
    listing = result.files['blog/index.html'].decode()
    posts = listing.split('<article data-post')[1:]
    assert len(posts) == 3
    assert (
        'href="moon/"' in posts[0] and 'src="../images/moon.svg"' in posts[0]
    )
    assert 'href="observing/"' in posts[1] and 'Mira Chen, Sam Lee' in posts[1]
    assert 'Compare star counts' in posts[1] and 'Observing, Data' in posts[1]
    assert 'href="stars/"' in posts[2]
    assert 'src="../listing.js"' in listing
    assert (
        result.files['listing.js'] == (root / 'theme/listing.js').read_bytes()
    )


@typechecked
def test_self_listing_is_literal(project: Path) -> None:
    """
    title: Allow self-membership without recursively evaluating page content.
    parameters:
      project: Temporary documentation project.
    """
    config = project / 'doukimd.yaml'
    config.write_text(
        config.read_text() + 'collections: {pages: {}, empty: {include: []}}\n'
    )
    page = project / 'docs/index.md'
    page.write_text(
        '---\nrender: jinja\nmeta:\n  description: "{{ missing }}"\n'
        '  authors: [{name: Ada}]\n  date: legacy\n---\n# Home\n'
        '{% for item in collections.pages %}'
        '[{{ item.title }}]({{ page_url(item.identity) }}) '
        '{{ item.meta.description }} {{ item.meta.authors[0].name }} '
        '{{ item.body is defined }} {{ item.content is defined }}'
        '{% endfor %} {{ collections.empty | length }}'
    )
    html = compile_site(config).files['index.html'].decode()
    assert 'href="index.html">Home</a> {{ missing }} Ada False False 0' in html


@typechecked
def test_dashboard_snapshot(
    analytics: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    title: Resolve document and theme links from one snapshot per build.
    parameters:
      analytics: Offline dashboard project.
      monkeypatch: Restore snapshot reads.
    """
    config = analytics / 'doukimd.yaml'
    reads = []
    read = Path.read_text

    @typechecked
    def observe(path: Path, encoding: str) -> str:
        """
        title: Count reads of the configured source.
        parameters:
          path: Requested input.
          encoding: Source encoding.
        returns: Unmodified file contents.
        """
        if path.name == 'snapshot.json':
            reads.append(path)
        return read(path, encoding=encoding)

    monkeypatch.setattr(Path, 'read_text', observe)
    assert len(page_catalog(config)) == 2
    assert not reads
    assert check_site(config).files == {}
    assert len(reads) == 1
    assert not (analytics / 'build').exists()
    result = compile_site(config)
    assert len(reads) == 2
    assert result.page_count == 2
    report = json.loads(result.files['analytics/data.json'])
    assert (
        report['total'] == sum(row['views'] for row in report['pages']) == 31
    )
    html = result.files['analytics/index.html'].decode()
    assert f'Total views: {report["total"]}' in html
    for row in report['pages']:
        assert f'{row["title"]}</a> · {row["views"]}' in html
    assert 'href="data.json" download' in html
    assert 'href="data.json">Download JSON' in html
    assert b'href="analytics/data.json">Download' in result.files['index.html']


@typechecked
def test_scientific_article(project: Path) -> None:
    """
    title: Render scientific Markdown and link to the final heading IDs.
    parameters:
      project: Temporary documentation project.
    """
    docs = project / 'docs'
    config = project / 'doukimd.yaml'
    config.write_text(config.read_text() + 'assets: [plot.svg, data.csv]\n')
    (docs / 'plot.svg').write_text('<svg/>')
    (docs / 'data.csv').write_bytes(b'value\n42\n')
    (docs / 'index.md').write_text(
        '# Study\n\n## Medición\n\nUse `mean`.[^note]\n\n'
        '- [x] Collect\n  - Repeat\n- [ ] Compare\n\n'
        '| Value |\n| --- |\n| 42 |\n\n'
        '```python\nmean = 42\n```\n\n'
        '## Medición\n\n![Plot](plot.svg) [Data](data.csv)\n\n'
        '[^note]: Lab notes\n',
        encoding='utf-8',
    )
    assert b'heading-permalink' not in compile_site(config).files['index.html']
    config.write_text(
        config.read_text() + 'theme: {heading_permalinks: true}\n'
    )
    files = compile_site(config).files
    html = files['index.html'].decode()
    assert '<code>mean</code>' in html and '<pre class="highlight">' in html
    assert '<table>' in html and 'id="fn1"' in html
    assert html.count('type="checkbox"') == 2 and 'checked="checked"' in html
    assert '<ul>\n<li>Repeat</li>' in html
    assert 'src="plot.svg"' in html and 'href="data.csv"' in html
    assert files['data.csv'] == b'value\n42\n'
    section = json.loads(files['search.json'])[-1]
    assert section['title'] == 'Study · Medición'
    assert section['url'] == 'index.html#medici%C3%B3n-1'
    assert 'class="heading-permalink" href="#medici%C3%B3n-1"' in html
    assert '#' not in section['text']
