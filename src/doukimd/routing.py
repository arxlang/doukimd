"""
title: Plan source identities and encode public destinations once.
"""

from __future__ import annotations

import posixpath
import re

from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from urllib.parse import quote, unquote, urlsplit

from public import private, public

from doukimd.errors import BuildError
from doukimd.models import ContentSettings, RouteEntry, RoutingSettings
from doukimd.runtime import typechecked


@private
@typechecked
def safe_key(key: str) -> bool:
    """
    title: Require portable root-relative components.
    parameters:
      key: Unescaped source path or selection pattern.
    returns: Whether each component stays within the root.
    """
    return not (
        any(part in {'', '.', '..'} for part in key.split('/'))
        or re.search(r'[:\\\x00-\x1f\x7f]', key)
    )


@private
@typechecked
def validate_artifact_path(path: str) -> None:
    """
    title: Reject unsafe components in a generated output path.
    parameters:
      path: Unescaped site-relative destination.
    raises:
      ValueError: The path is unsafe or nonportable.
    """
    if not safe_key(path) or any(
        part.endswith((' ', '.'))
        or re.search(r'[<>?"*|\ud800-\udfff]', part)
        or re.fullmatch(
            r'CON|CONIN\$|CONOUT\$|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³]',
            part.split('.')[0].rstrip().upper(),
        )
        for part in path.split('/')
    ):
        raise ValueError(f'Unsafe artifact path: {path!r}')


@private
@typechecked
def matches_source(key: str, pattern: str) -> bool:
    """
    title: Match case-sensitive POSIX components with recursive globstars.
    parameters:
      key: Documentation-relative filename.
      pattern: Validated selection pattern.
    returns: Whether the whole path matches.
    """
    parts = key.split('/')
    # Track reachable offsets instead of backtracking over repeated **.
    offsets = {0}
    for component in pattern.split('/'):
        if not offsets:
            return False
        if component == '**':
            offsets = set(range(min(offsets), len(parts) + 1))
        else:
            offsets = {
                i + 1
                for i in offsets
                if i < len(parts) and fnmatchcase(parts[i], component)
            }
    return len(parts) in offsets


@private
@typechecked
def selects_source(key: str, settings: ContentSettings) -> bool:
    """
    title: Apply the same source selection rules to discovery and collections.
    parameters:
      key: Documentation-relative source filename.
      settings: Inclusion and exclusion patterns.
    returns: Whether the source is included and no exclusion matches.
    """
    return any(matches_source(key, p) for p in settings.include) and not any(
        matches_source(key, p) for p in settings.exclude
    )


@public
@typechecked
def plan_authored_route(
    source_key: str, settings: RoutingSettings
) -> RouteEntry:
    """
    title: Plan a Markdown or saved notebook page.
    parameters:
      source_key: Unescaped documentation-relative POSIX source filename.
      settings: Authored routing style.
    returns: Stable identity and physical and public destinations.
    """
    stem, extension = posixpath.splitext(source_key)
    if (
        not safe_key(source_key)
        or extension not in {'.md', '.ipynb'}
        or not safe_key(stem)
    ):
        raise BuildError('planning', f'Invalid page path: {source_key}')
    output = stem + '.html'
    public_path = '/' + quote(output)
    if settings.style == 'directory':
        if posixpath.basename(stem) != 'index':
            output = stem + '/index.html'
        public_path = '/' + quote(output.removesuffix('index.html'))
    return RouteEntry('page:' + source_key, source_key, output, public_path)


@private
@typechecked
def api_destination(output: str, symbol: str | None = None) -> RouteEntry:
    """
    title: Preserve API declaration filenames and the API overview directory.
    parameters:
      output: Disambiguated API output filename.
      symbol: Qualified declaration or omitted for the overview.
    returns: Generated destination outside the authored identity namespace.
    """
    return RouteEntry(
        symbol or 'api:index',
        None,
        output,
        '/' + quote(output) if symbol else '/api/',
    )


@private
@typechecked
def rebase_path(directory: str, path: str) -> str:
    """
    title: Rebase an encoded public path preserving its trailing slash.
    parameters:
      directory: Unescaped site-relative origin directory.
      path: Encoded destination relative to the site root.
    returns: Encoded document-relative URL path.
    """
    relative = posixpath.relpath(
        '/' + path.lstrip('/'), '/' + quote(directory)
    )
    if path.endswith('/'):
        return './' if relative == '.' else relative + '/'
    return relative


@public
@typechecked
def relative_public_url(origin: RouteEntry, target: RouteEntry) -> str:
    """
    title: Link two planned pages independently of deployment prefix.
    parameters:
      origin: Page containing the link.
      target: Resolved page destination.
    returns: Encoded relative link.
    """
    return rebase_path(
        posixpath.dirname(origin.output_path), target.public_path
    )


@public
@typechecked
def canonical_url(base_url: str, target: RouteEntry) -> str | None:
    """
    title: Append a planned URL to a validated deployment base.
    parameters:
      base_url: Configured HTTP or HTTPS URL or an empty string.
      target: Planned page destination.
    returns: Absolute canonical URL when configured.
    """
    return base_url.rstrip('/') + target.public_path if base_url else None


@private
@typechecked
def local_path(path: str, origin: str = '') -> str:
    """
    title: Resolve a decoded relative path without escaping the site.
    parameters:
      path: Decoded path component without query or fragment.
      origin: Relative source or output filename, empty at the root.
    returns: Normalized root-relative path preserving directory syntax.
    """
    joined = posixpath.normpath(
        posixpath.join(posixpath.dirname(origin), path)
    )
    if (
        joined == '..'
        or joined.startswith(('../', '/'))
        or re.search(r'[:\\\x00-\x1f\x7f]', path)
    ):
        raise BuildError('references', f'Unsafe local path: {path}')
    if joined == '.':
        return ''
    return joined + '/' if path.split('/')[-1] in {'', '.', '..'} else joined


@private
@typechecked
def valid_base_url(value: str) -> bool:
    """
    title: Validate an optional absolute deployment base and prefix.
    parameters:
      value: Configured base URL.
    returns: Whether canonical destinations can be safely appended.
    """
    if not value:
        return True
    try:
        url = urlsplit(value)
        prefix = unquote(url.path, errors='strict')
        return bool(
            url.scheme in {'http', 'https'}
            and url.hostname
            and url.username is None
            and url.port != 0
            and not url.netloc.endswith(':')
            and not re.search(
                r'[\s\\?#\x00-\x1f\x7f]|%(?![a-fA-F0-9]{2})', value
            )
            and '%' not in url.netloc
            and not re.search(r'%2f', url.path, re.IGNORECASE)
            and '//' not in prefix
            and (not prefix.strip('/') or safe_key(prefix.strip('/')))
        )
    except ValueError:
        return False


@private
@typechecked
def check_output_routes(routes: list[str]) -> None:
    """
    title: Reject case-insensitive file and directory collisions before output.
    parameters:
      routes:
        description: Planned output routes used to validate destinations.
    """
    seen: set[str] = set()
    for route in routes:
        folded = route.casefold()
        if folded in seen:
            raise BuildError('planning', f'Output collides with {route}')
        seen.add(folded)
    for route in routes:
        for parent in PurePosixPath(route.casefold()).parents:
            if str(parent) in seen:
                raise BuildError('planning', f'Output collides with {route}')
