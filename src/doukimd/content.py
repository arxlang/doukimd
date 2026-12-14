"""
title: Discover authored pages and expand their Markdown templates.
"""

from __future__ import annotations

import hashlib
import re

from collections import Counter
from pathlib import Path
from typing import Callable

from jinja2 import (
    Environment,
    FileSystemLoader,
    StrictUndefined,
    TemplateError,
)
from jinja2.sandbox import ImmutableSandboxedEnvironment
from public import private, public
from pydantic import ValidationError
from typeguard import TypeCheckError

from doukimd.config import project_path, read_yaml
from doukimd.errors import BuildError
from doukimd.indexes import ApiIndex
from doukimd.models import ApiSymbol, Config, Page, PageSettings, RouteEntry
from doukimd.notebook_models import MarkdownCell
from doukimd.notebooks import load_notebook, notebook_text
from doukimd.routing import (
    api_destination,
    canonical_url,
    plan_authored_route,
    relative_public_url,
    safe_key,
    selects_source,
)
from doukimd.runtime import typechecked


@private
@typechecked
class ProjectLoader(FileSystemLoader):
    """
    title: Confine template files to a configured directory.
    attributes:
      directory:
        description: Directory containing the selected project resources.
    """

    directory: Path

    def __init__(self, directory: Path) -> None:
        """
        title: Initialize a loader rooted at a resolved directory.
        parameters:
          directory:
            description: Directory containing the selected project resources.
        """
        self.directory = directory.resolve()
        super().__init__(str(self.directory))

    def get_source(
        self, environment: Environment, template: str
    ) -> tuple[str, str, Callable[[], bool]]:
        """
        title: Check template containment before reading content.
        parameters:
          environment:
            description: Jinja environment used to load content templates.
          template:
            description: Template or macro used to render the current content.
        returns:
          description: Template text, source path, and freshness callback.
        """
        project_path(self.directory, template)
        return super().get_source(environment, template)


@public
@typechecked
def split_front_matter(text: str, source: Path) -> tuple[PageSettings, str]:
    """
    title: Extract literal front matter before any template evaluation.
    parameters:
      text:
        description: Text content to process.
      source:
        description: Source content or configured API source name.
    returns:
      description: Validated page metadata and remaining page body.
    """
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != '---':
        return PageSettings(), text
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == '---':
            try:
                raw = ''.join(lines[1:index])
                settings = PageSettings.model_validate(
                    read_yaml(raw, source) if raw.strip() else {}
                )
            except ValidationError as error:
                raise BuildError('metadata', str(error), source) from error
            return settings, ''.join(lines[index + 1 :])
    raise BuildError('metadata', 'Unterminated front matter', source)


@public
@typechecked
def discover_pages(root: Path, config: Config) -> list[Page]:
    """
    title: Discover Markdown and notebook pages with their relative routes.
    parameters:
      root:
        description: Project root used to resolve relative paths.
      config:
        description: Validated project settings or their configuration file.
    returns:
      description: Discovered pages with their planned relative routes.
    """
    docs = project_path(root, config.docs_dir)
    if not docs.is_dir():
        raise BuildError(
            'discovery', 'Documentation directory is missing', docs
        )
    pages: list[Page] = []
    for path in sorted([*docs.rglob('*.md'), *docs.rglob('*.ipynb')]):
        if not path.resolve().is_relative_to(docs):
            raise BuildError('discovery', 'Page escapes docs directory', path)
        key = path.relative_to(docs).as_posix()
        if not selects_source(key, config.content):
            continue
        entry = plan_authored_route(key, config.routing)
        notebook = None
        if path.suffix == '.ipynb':
            notebook = load_notebook(path)
            raw_settings = notebook.metadata.get('doukimd', {})
            try:
                settings = PageSettings.model_validate(raw_settings)
            except ValidationError as error:
                raise BuildError('metadata', str(error), path) from error
            if notebook.cells and isinstance(notebook.cells[0], MarkdownCell):
                cell = notebook.cells[0]
                front, body = split_front_matter(
                    notebook_text(cell.source), path
                )
                settings = PageSettings.model_validate(
                    {
                        **settings.model_dump(exclude_unset=True),
                        **front.model_dump(exclude_unset=True),
                    }
                )
                cell.source = body
            text = '\n\n'.join(
                notebook_text(cell.source)
                for cell in notebook.cells
                if isinstance(cell, MarkdownCell)
                and 'remove-cell' not in cell.metadata.tags
            )
        else:
            try:
                text = path.read_text(encoding='utf-8')
            except (OSError, UnicodeError) as error:
                raise BuildError('discovery', str(error), path) from error
            settings, text = split_front_matter(text, path)
        if settings.origin is not None:
            if not safe_key(settings.origin):
                raise BuildError('metadata', 'Invalid origin path', path)
            origin = project_path(root, settings.origin)
            if not origin.is_file() or origin.is_relative_to(
                project_path(root, config.output_dir)
            ):
                raise BuildError(
                    'metadata',
                    'Expected an existing source outside output for origin',
                    path,
                )
            settings = settings.model_copy(
                update={'origin': origin.relative_to(root).as_posix()}
            )
        body = text
        title = settings.title
        if title is None:
            heading = re.search(r'^# +(.+)$', body, flags=re.MULTILINE)
            title = heading[1] if heading else path.stem
        pages.append(
            Page(
                entry.output_path,
                title,
                body,
                settings,
                path,
                notebook=notebook,
                planned=entry,
            )
        )
    return pages


@public
@typechecked
def api_route(identifier: str) -> str:
    """
    title: Assign a stable route that does not depend on source traversal.
    parameters:
      identifier:
        description: Stable, source-qualified API identity.
    returns:
      description: Stable output route for the API declaration.
    """
    language, path = identifier.split(':', maxsplit=1)
    return f'api/{language}/{path.replace(":", "/")}.html'


@private
@typechecked
def api_summary(
    items: tuple[ApiSymbol, ...], route: RouteEntry, api: ApiIndex
) -> str:
    """
    title: Group links to immediate API children by declaration kind.
    parameters:
      items:
        description: Entries to process in display order.
      route:
        description: Origin of the summary.
      api: Planned API destinations by symbol.
    returns:
      description: Markdown links grouped by immediate declaration kind.
    """
    groups = [
        ('module', 'Modules'),
        ('class', 'Classes'),
        ('function', 'Functions'),
        ('method', 'Methods'),
        ('property', 'Properties'),
        ('attribute', 'Attributes'),
        ('enum-member', 'Enum values'),
        ('type-alias', 'Type aliases'),
    ]
    sections: list[str] = []
    for kind, title in groups:
        members = sorted(
            (item for item in items if item.kind == kind),
            key=lambda item: item.identifier,
        )
        if not members:
            continue
        sections.append(f'## {title}')
        for item in members:
            target = relative_public_url(
                route, api.destinations[item.identifier]
            )
            summary = ' '.join(
                str(item.documentation.get('title', '')).split()
            )
            label = (
                f'{item.source_name} / {item.name}'
                if route.identity == 'api:index' and item.source_name
                else item.name
            )
            sections.append(
                f'- [{md_text(label)}]({target}) — {md_text(str(summary))}'
            )
    return '\n\n'.join(sections)


@public
@typechecked
def plan_pages(
    pages: list[Page], inventory: dict[str, ApiSymbol], config: Config
) -> dict[str, str]:
    """
    title: Add virtual API pages and reject duplicate routes.
    parameters:
      pages:
        description: Pages with their planned output routes.
      inventory:
        description: Collected API declarations keyed by symbol identity.
      config:
        description: Validated project settings or their configuration file.
    returns:
      description: Authored and generated pages with unique output routes.
    """
    routes: dict[str, str] = {}
    if config.api.generate_pages and inventory:
        routes = {name: api_route(name) for name in inventory}
        counts = Counter(route.casefold() for route in routes.values())
        for name, route in list(routes.items()):
            if counts[route.casefold()] > 1:
                suffix = hashlib.sha256(name.encode('utf-8')).hexdigest()[:16]
                routes[name] = route[:-5] + f'--{suffix}.html'
        overview = api_destination('api/index.html')
        api = ApiIndex(inventory, routes)
        roots = tuple(inventory[name] for name in api.roots.get(None, ()))
        pages.append(
            Page(
                overview.output_path,
                'API Docs',
                api_summary(roots, overview, api),
                PageSettings(),
                planned=overview,
            )
        )
        for identifier, item in sorted(inventory.items()):
            route = routes[identifier]
            pages.append(
                Page(
                    route,
                    (
                        f'{item.source_name} / {item.name}'
                        if item.source_name and item.parent not in inventory
                        else item.name
                    ),
                    f'::: api {identifier}\n:::\n\n'
                    + api_summary(
                        api.children.get(identifier, ()),
                        api.destinations[identifier],
                        api,
                    ),
                    PageSettings(),
                    symbol=identifier,
                    planned=api.destinations[identifier],
                )
            )
    seen: set[str] = set()
    for page in pages:
        if page.route.casefold() in seen:
            raise BuildError('planning', f'Duplicate route: {page.route}')
        seen.add(page.route.casefold())
    return routes


@private
@typechecked
def md_text(value: str) -> str:
    """
    title: Escape plain text inserted into Markdown templates.
    parameters:
      value:
        description: Input value to validate or render.
    returns:
      description: Text escaped for safe insertion into Markdown.
    """
    return re.sub(r'([\\`*_{}\[\]()#+.!<>|~-])', r'\\\1', value)


@public
@typechecked
def expand_page(
    page: Page, root: Path, config: Config, context: dict[str, object]
) -> str:
    """
    title: Render enabled content templates exactly once.
    parameters:
      page:
        description: Page being compiled or used to resolve links.
      root:
        description: Project root used to resolve relative paths.
      config:
        description: Validated project settings or their configuration file.
      context:
        description: Template variables available for the current page.
    returns:
      description: Page body after any explicitly enabled template expansion.
    """
    if page.settings.render != 'jinja':
        return page.body
    includes = project_path(root, config.includes_dir)
    environment = ImmutableSandboxedEnvironment(
        loader=ProjectLoader(includes),
        undefined=StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
    )
    environment.filters['md_text'] = md_text
    try:
        return environment.from_string(page.body).render(
            **context,
            page=page_context(page, config),
        )
    except (TemplateError, TypeError, TypeCheckError) as error:
        raise BuildError(
            'template',
            f'{error}; locations refer to the Markdown template',
            page.source,
        ) from error


@private
@typechecked
def page_context(page: Page, config: Config) -> dict[str, object]:
    """
    title: Share page destinations across body and theme templates.
    parameters:
      page: Planned page.
      config: Validated project configuration.
    returns: Page settings and resolved presentation fields.
    """
    return {
        **page.settings.model_dump(),
        'title': page.title,
        'url': page.route,
        'public_path': page.entry.public_path,
        'canonical_url': canonical_url(config.site.base_url, page.entry),
    }
