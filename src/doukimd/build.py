"""
title: Compile, validate, and safely publish a static documentation site.
"""

from __future__ import annotations

import json
import posixpath
import shutil

from collections.abc import Callable, Container
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from types import MappingProxyType
from typing import Literal
from urllib.parse import quote, unquote, urlsplit

from jinja2 import (
    BaseLoader,
    ChoiceLoader,
    Environment,
    PackageLoader,
    StrictUndefined,
    TemplateError,
)
from markdown_it.token import Token
from public import private, public
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound
from typeguard import TypeCheckError

from doukimd.api import collect_api
from doukimd.assets import asset_url, copy_assets
from doukimd.collections import build_collections
from doukimd.config import (
    freeze_metadata,
    load_config,
    load_data,
    project_path,
)
from doukimd.content import (
    ProjectLoader,
    discover_pages,
    expand_page,
    page_context,
    plan_pages,
)
from doukimd.errors import BuildError
from doukimd.git_metadata import enrich_page_metadata
from doukimd.html import process_html
from doukimd.indexes import ApiIndex, SiteIndex
from doukimd.markdown import (
    assign_anchors,
    markdown_parser,
    parse_document,
    resolve_references,
)
from doukimd.models import Config, Page, PageRecord, SiteBuild
from doukimd.navigation import sidebar_for_page
from doukimd.navigation_plan import NavigationPlan
from doukimd.notebook_rendering import render_notebook
from doukimd.output import PublishedFiles
from doukimd.plugins import (
    CollectedContributions,
    PluginInput,
    collect_plugin_contributions,
)
from doukimd.publishing import (
    feed_links,
    generate_feeds,
    generate_sitemap,
    page_metadata,
)
from doukimd.routing import (
    canonical_url,
    check_output_routes,
    local_path,
    relative_public_url,
)
from doukimd.runtime import typechecked
from doukimd.search import (
    SearchRecord,
    extract_template_search_text,
    html_text,
    search_records,
)
from doukimd.template_urls import TemplateURLs
from doukimd.theme import NavigationFragments, palette_colors, theme_assets

MANIFEST = '.doukimd-manifest.json'


@private
@typechecked
def output_path(root: Path, config: Config) -> Path:
    """
    title: Reject output paths that overlap any project input.
    parameters:
      root:
        description: Project root used to resolve relative paths.
      config:
        description: Validated project settings or their configuration file.
    returns:
      description: Resolved output directory confined to the project.
    """
    output = project_path(root, config.output_dir)
    protected = [
        root,
        project_path(root, config.docs_dir),
        project_path(root, config.includes_dir),
    ]
    protected.extend(
        project_path(root, source.root) for source in config.api.sources
    )
    protected.extend(
        project_path(root, value) for value in config.data.values()
    )
    if config.theme.directory is not None:
        protected.append(project_path(root, config.theme.directory))
    for source in protected:
        if source == root:
            overlap = output == root
        else:
            overlap = output.is_relative_to(source) or source.is_relative_to(
                output
            )
        if overlap:
            raise BuildError('config', 'Output overlaps project input', output)
    if output.exists() and not output.is_dir():
        raise BuildError('output', 'Output is not a directory', output)
    if output.is_dir() and any(output.iterdir()):
        manifest = output / MANIFEST
        try:
            data = json.loads(manifest.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError) as error:
            raise BuildError(
                'output', 'Refusing to replace an unmanaged directory', output
            ) from error
        if (
            not isinstance(data, dict)
            or data.get('generator') != 'doukimd'
            or data.get('schema_version') != 1
        ):
            raise BuildError('output', 'Invalid output manifest', manifest)
    return output


@private
@typechecked
def highlight_code(code: str, language: str, attrs: str) -> str:
    """
    title: Highlight code with a plain-text fallback for unknown languages.
    parameters:
      code:
        description: Source code to highlight.
      language:
        description: Source language used for highlighting or collection.
      attrs:
        description: Attributes attached to the generated element.
    returns:
      description: Highlighted code or escaped plain text.
    """
    del attrs
    try:
        lexer = get_lexer_by_name(language) if language else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    content = highlight(code, lexer, HtmlFormatter(nowrap=True))
    return f'<pre class="highlight"><code>{content}</code></pre>'


@private
@typechecked
def validate_links(
    tokens: list[Token],
    page: Page,
    pages: SiteIndex,
    assets: Container[str],
    base_url: str,
    body_assets: dict[str, str],
) -> None:
    """
    title: Rewrite Markdown links and validate local files and anchors.
    parameters:
      tokens:
        description: Parsed document tokens in rendering order.
      page:
        description: Page being compiled or used to resolve links.
      pages:
        description: Pages with their planned output routes.
      assets:
        description: Asset destinations and bytes included in the build.
      base_url: Configured deployment base or empty string.
      body_assets: Output URLs from body helpers on directory routes.
    """
    prefix = unquote(urlsplit(base_url).path).rstrip('/')

    @typechecked
    def resolve(value: str) -> str:
        """
        title: Validate and rewrite one Markdown or authored HTML URL.
        parameters:
          value:
            description: Input value to validate or render.
        returns:
          description: Validated link rewritten for the current output page.
        """
        try:
            target = urlsplit(value)
            if target.scheme or target.netloc:
                return value
            if target.path in body_assets:
                return target._replace(path=body_assets[target.path]).geturl()
            path = unquote(target.path, errors='strict')
            rooted = target.path.startswith('/')
            if rooted:
                if prefix and (
                    path == prefix or path.startswith(prefix + '/')
                ):
                    path = path[len(prefix) :]
                path = path.removeprefix('/')
            destination = pages.resolve_page_target(
                path, origin=None if rooted else page
            )
            if destination is not None:
                encoded = relative_public_url(page.entry, destination.entry)
                if not target.path:
                    encoded = ''
            else:
                source = page.entry.source_key or page.route
                asset = local_path(path, '' if rooted else source)
                if asset not in assets:
                    # Preserve links to unrelated services at the host root.
                    if rooted:
                        return value
                    raise BuildError(
                        'references', f'Unknown local target: {value}'
                    )
                encoded = quote(
                    posixpath.relpath(
                        asset, posixpath.dirname(page.route) or '.'
                    )
                )
        except ValueError as error:
            raise BuildError(
                'references', f'Invalid URL: {value}', page.source
            ) from error
        except BuildError as error:
            raise BuildError(
                'references', error.message, page.source
            ) from error
        if (
            destination is not None
            and target.fragment
            and unquote(target.fragment) not in destination.anchors
        ):
            raise BuildError(
                'references',
                f'Unknown heading anchor: {value}',
                page.source,
            )
        return (
            encoded
            + (f'?{target.query}' if target.query else '')
            + (f'#{target.fragment}' if target.fragment else '')
        )

    for token in tokens:
        for child in token.children or []:
            attribute = (
                'src'
                if child.type == 'image'
                else 'href'
                if child.type == 'link_open'
                else None
            )
            if attribute is None:
                continue
            value = child.attrGet(attribute)
            if value is None:
                continue
            if not isinstance(value, str):
                raise BuildError('references', 'Link target must be text')
            child.attrSet(attribute, resolve(value))
    process_html(tokens, page, resolve)


@private
@typechecked
@dataclass(frozen=True)
class SitePlan:
    """
    title: Per-call planning state shared by catalog and rendering.
    attributes:
      root: Absolute project directory.
      config: Validated site settings.
      api: Statically collected symbol inventory.
      site: Planned pages before anchor assignment.
    """

    root: Path
    config: Config
    api: ApiIndex
    site: SiteIndex


@private
@typechecked
def plan_site(config_path: Path) -> SitePlan:
    """
    title: Plan pages without loading plugins, templates or output.
    parameters:
      config_path: Path to the project configuration file.
    returns: Fresh page and symbol indexes for this invocation.
    """
    config_path = config_path.resolve()
    root = config_path.parent
    config = load_config(config_path)
    inventory = collect_api(root, config)
    pages = enrich_page_metadata(
        root, discover_pages(root, config), config.git_metadata
    )
    source_names = {source.name for source in config.api.sources}
    for page in pages:
        if (
            page.settings.api_source is not None
            and page.settings.api_source not in source_names
        ):
            raise BuildError(
                'api',
                f'Unknown API source: {page.settings.api_source}',
                page.source,
            )
    routes = plan_pages(pages, inventory, config)
    api = ApiIndex(inventory, routes)
    site = SiteIndex(pages)
    if not pages:
        raise BuildError('planning', 'The site has no pages')
    check_output_routes(list(site.by_route))
    return SitePlan(root, config, api, site)


@private
@typechecked
def page_record(page: Page, base_url: str) -> PageRecord:
    """
    title: Detach one page from mutable build state.
    parameters:
      page: Planned internal page.
      base_url: Validated deployment base.
    returns: Public catalog entry.
    """
    entry = page.entry
    kind: Literal['markdown', 'notebook', 'api-index', 'api']
    if entry.source_key is None:
        kind = 'api' if page.symbol else 'api-index'
    else:
        kind = 'notebook' if page.notebook is not None else 'markdown'
    return PageRecord(
        entry.identity,
        entry.source_key,
        kind,
        page.title,
        entry.output_path,
        entry.public_path,
        canonical_url(base_url, entry),
        MappingProxyType(
            {k: freeze_metadata(v) for k, v in page.settings.meta.items()}
        ),
        page.symbol,
        page.settings.origin,
    )


@public
@typechecked
def page_catalog(config_path: Path) -> tuple[PageRecord, ...]:
    """
    title: Inspect planned pages without rendering or publishing the site.
    summary: Static discovery validates sources and page routes. Asset, link,
      template and plugin checks belong to a complete build.
    parameters:
      config_path: Path to the project configuration file.
    returns: Immutable snapshots in deterministic build order.
    raises:
      BuildError: Invalid configuration, source, declaration or page route.
    """
    return catalog_records(plan_site(config_path))


@private
@typechecked
def catalog_records(plan: SitePlan) -> tuple[PageRecord, ...]:
    """
    title: Snapshot an existing plan without repeating discovery.
    parameters:
      plan: Validated page and API indexes.
    returns: Immutable records shared by all collection memberships.
    """
    return tuple(
        page_record(page, plan.config.site.base_url)
        for page in plan.site.pages
    )


@private
@typechecked
def render_site(plan: SitePlan, emit: Callable[[str, bytes], None]) -> int:
    """
    title: Validate a complete site and emit each artifact as it is rendered.
    parameters:
      plan: Shared site and API routing plan.
      emit: Sink that writes, retains, or discards one artifact.
    returns: Number of successfully rendered pages.
    """
    root, config, api, site = plan.root, plan.config, plan.api, plan.site
    inventory, routes, pages = api.symbols, api.routes, site.pages
    catalog = (
        catalog_records(plan)
        if config.collections or config.plugins or config.sitemap.enabled
        else ()
    )
    collections = build_collections(config.collections, catalog)
    site_data = load_data(root, config)
    contributions = (
        collect_plugin_contributions(
            PluginInput(config, root, catalog, collections, site_data)
        )
        if config.plugins
        else CollectedContributions({}, ())
    )
    sitemap = generate_sitemap(config.sitemap, catalog)
    artifacts = list(contributions.artifacts)
    if sitemap is not None:
        artifacts.append(sitemap)
    loaders: list[BaseLoader] = []
    if config.theme.bundled:
        loaders.append(PackageLoader('doukimd', 'themes/default'))
    if config.theme.directory is not None:
        custom = project_path(root, config.theme.directory)
        if not custom.is_dir():
            raise BuildError('theme', 'Theme directory is missing', custom)
        loaders.insert(0, ProjectLoader(custom))
    environment = Environment(
        loader=ChoiceLoader(loaders),
        undefined=StrictUndefined,
        autoescape=True,
    )
    environment.globals['navigation_fragment'] = NavigationFragments().render
    copied = copy_assets(root, config)
    by_route = site.by_route
    bundled = theme_assets(config.theme)
    if not config.search.enabled:
        bundled.pop('search.js', None)
    output_routes = [
        *copied,
        *(item.path for item in artifacts),
        *(feed.output for feed in config.feeds),
        *bundled,
        *by_route,
        *(['search.json'] if config.search.enabled else []),
        'symbols.json',
    ]
    check_output_routes([*output_routes, MANIFEST])
    # Merge only after validation so a duplicate cannot hide an earlier file.
    copied.update((item.path, item.content) for item in artifacts)
    # Feed bytes depend on excerpts, but links need their paths now.
    assets = set(copied) | {feed.output for feed in config.feeds}
    context: dict[str, object] = {
        'site': config.site.model_dump(),
        'feeds': feed_links(config.feeds, config.site),
        'collections': collections,
        'project': config.project.model_dump(),
        'theme': config.theme.model_dump(),
        'palettes': list(palette_colors()) if config.theme.bundled else [],
        'data': site_data,
        'api': {
            name: {
                'name': item.name,
                'kind': item.kind,
                'signature': item.signature,
                'documentation': item.documentation,
                'source': item.source,
                'line': item.line,
                'source_name': item.source_name,
                'canonical': item.canonical,
                'generated': item.generated,
                'variants': [
                    {
                        'signature': variant.signature,
                        'documentation': variant.documentation,
                        'line': variant.line,
                    }
                    for variant in item.variants
                ],
            }
            for name, item in inventory.items()
        },
        'plugins': contributions.context,
        'build': {'format': 'html'},
        'search': config.search.model_dump(),
    }
    parser = markdown_parser()
    parser.options['highlight'] = highlight_code
    documents: dict[str, tuple[list[Token], TemplateURLs]] = {}
    for page in pages:
        urls = TemplateURLs(page, site, assets, config.site.base_url)
        page_data = {
            **context,
            'page_url': urls.page_url,
            'asset_url': urls.body_asset_url,
        }
        parser.options['html'] = page.settings.html
        if page.notebook is not None:
            tokens = render_notebook(
                page, root, config, page_data, parser, api
            )
        else:
            text = expand_page(page, root, config, page_data)
            tokens = parse_document(parser, text, page, api)
        process_html(tokens, page)
        assign_anchors(
            tokens, page, permalinks=config.theme.heading_permalinks
        )
        documents[page.route] = tokens, urls
    for page in pages:
        tokens, urls = documents[page.route]
        urls.validate_fragments()
        resolve_references(tokens, page, api, api)
        validate_links(
            tokens,
            page,
            site,
            assets,
            config.site.base_url,
            urls.body_assets,
        )
    navigation = NavigationPlan(site, api, config)
    for route, data in (*copied.items(), *bundled.items()):
        emit(route, data)
    excerpts = {
        record.identity: ''
        for feed in config.feeds
        for record in collections[feed.collection][: feed.limit]
        if 'description' not in record.meta
    }
    search: list[SearchRecord] = []
    for page in pages:
        tokens, urls = documents.pop(page.route)
        content = parser.renderer.render(tokens, parser.options, {})
        if page.entry.identity in excerpts:
            # Markdown can escape the marker when raw HTML is disabled.
            marker = '<!-- more -->'
            visible = html_text(content.partition(marker)[0])
            text = visible.partition(marker)[0].rstrip()
            excerpts[page.entry.identity] = (
                text if len(text) <= 160 else text[:157] + '...'
            )
        relative = posixpath.dirname(page.route) or '.'
        nav = navigation.navigation(page)
        navbar = navigation.header(page)
        sidebar = sidebar_for_page(config, page)
        toc = [
            {
                'title': ''.join(
                    child.content
                    for child in tokens[index + 1].children or []
                    if child.type in {'text', 'code_inline'}
                ),
                'url': '#' + str(token.attrGet('id')),
                'level': token.tag,
            }
            for index, token in enumerate(tokens)
            if token.type == 'heading_open' and token.tag in {'h2', 'h3'}
        ]
        try:
            project_path(root, page.settings.template)
            html = environment.get_template(page.settings.template).render(
                **context,
                page_url=urls.page_url,
                asset_url=urls.asset_url,
                page={
                    **page_context(page, config),
                    **page_metadata(page, config.site, urls),
                    'kind': (
                        inventory[page.symbol].kind if page.symbol else None
                    ),
                    'identifier': page.symbol,
                },
                content=content,
                navigation=nav,
                navbar=navbar,
                sidebar_title=(
                    sidebar.title
                    if sidebar
                    else f'Explore {config.project.name}'
                ),
                table_of_contents=(
                    toc
                    if page.settings.toc and page.settings.layout != 'landing'
                    else []
                ),
                logo_url=asset_url(config.site.logo, page.route, assets),
                favicon_url=asset_url(config.site.favicon, page.route, assets),
                extra_stylesheets=[
                    asset_url(value, page.route, assets)
                    for value in config.theme.stylesheets
                ],
                extra_scripts=[
                    asset_url(value, page.route, assets)
                    for value in config.theme.scripts
                ],
                stylesheet=posixpath.relpath('theme.css', relative)
                if config.theme.bundled
                else None,
                theme_script=posixpath.relpath('theme.js', relative)
                if config.theme.bundled
                else None,
                search_script=posixpath.relpath('search.js', relative)
                if 'search.js' in bundled
                else None,
                search_index_url=posixpath.relpath('search.json', relative)
                if config.search.enabled
                else None,
                framework_stylesheet=(
                    posixpath.relpath(
                        '_doukimd/bootstrap/bootstrap.min.css', relative
                    )
                    if config.theme.framework == 'bootstrap'
                    else None
                ),
                home_url=relative_public_url(
                    page.entry, by_route.get('index.html', pages[0]).entry
                ),
            )
            urls.validate_fragments()
        except (TemplateError, TypeError, TypeCheckError) as error:
            raise BuildError('theme', str(error), page.source) from error
        emit(page.route, html.encode('utf-8'))
        if config.search.enabled and page.settings.search:
            extra = extract_template_search_text(html, content)
            search.extend(search_records(page, tokens, template_text=extra))
        del html
    for artifact in generate_feeds(
        config.feeds, collections, config.site, excerpts
    ):
        emit(artifact.path, artifact.content)
    if config.search.enabled:
        emit(
            'search.json',
            json.dumps(search, ensure_ascii=False, sort_keys=True).encode(
                'utf-8'
            ),
        )
    emit(
        'symbols.json',
        json.dumps(
            {
                'schema_version': 1,
                'symbols': {
                    name: {
                        'url': routes.get(name),
                        'kind': item.kind,
                        'signature': item.signature,
                        'source': item.source,
                        'line': item.line,
                        'canonical': item.canonical,
                        'source_name': item.source_name,
                        'generated': item.generated,
                        'variants': [
                            {
                                'signature': variant.signature,
                                'line': variant.line,
                            }
                            for variant in item.variants
                        ],
                    }
                    for name, item in sorted(inventory.items())
                },
            },
            sort_keys=True,
        ).encode('utf-8'),
    )
    emit(
        MANIFEST,
        json.dumps(
            {
                'schema_version': 1,
                'generator': 'doukimd',
                'files': sorted(output_routes),
            },
            sort_keys=True,
        ).encode('utf-8'),
    )
    return len(pages)


@public
@typechecked
def compile_site(config_path: Path) -> SiteBuild:
    """
    title: Compile a complete site into an explicitly requested memory buffer.
    parameters:
      config_path:
        description: Path to the project configuration file.
    returns:
      description: All generated bytes and page count; use check_site to
        validate or build_site to publish without buffering the output.
    """
    plan = plan_site(config_path)
    output_path(plan.root, plan.config)
    artifacts: dict[str, bytes] = {}
    count = render_site(plan, artifacts.__setitem__)
    return SiteBuild(artifacts, count)


@public
@typechecked
def check_site(config_path: Path) -> SiteBuild:
    """
    title: Validate and render every page while discarding generated output.
    parameters:
      config_path:
        description: Path to the project configuration file.
    returns:
      description: Validated page count and an empty artifact dictionary.
    """
    plan = plan_site(config_path)
    output_path(plan.root, plan.config)

    @typechecked
    def discard(route: str, data: bytes) -> None:
        """
        title: Release an artifact after rendering and validation.
        parameters:
          route:
            description: Validated output destination.
          data:
            description: Generated bytes to discard.
        """

    count = render_site(plan, discard)
    return SiteBuild({}, count)


@public
@typechecked
def build_site(config_path: Path) -> SiteBuild:
    """
    title: Replace managed output only after the entire build succeeds.
    parameters:
      config_path:
        description: Path to the project configuration file.
    returns:
      description: Published files read on demand and page count.
    """
    plan = plan_site(config_path)
    output = output_path(plan.root, plan.config)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(
        prefix='.doukimd-', dir=output.parent
    ) as temporary:
        staging = Path(temporary) / 'site'
        staging.mkdir()
        routes: list[str] = []

        @typechecked
        def write(route: str, content: bytes) -> None:
            """
            title: Write one artifact to staging before rendering the next.
            parameters:
              route:
                description: Validated relative output destination.
              content:
                description: Generated artifact bytes.
            """
            target = staging.joinpath(*PurePosixPath(route).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            routes.append(route)

        count = render_site(plan, write)
        previous = Path(temporary) / 'previous'
        if output.exists():
            output.rename(previous)
        try:
            staging.rename(output)
        except OSError:
            if previous.exists():
                previous.rename(output)
            raise
        if previous.exists():
            shutil.rmtree(previous)
    return SiteBuild(PublishedFiles(output, tuple(routes)), count)
