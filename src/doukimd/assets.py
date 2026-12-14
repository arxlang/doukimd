"""
title: Copy explicitly selected static assets without source escapes.
"""

from __future__ import annotations

import posixpath

from collections.abc import Container
from pathlib import Path
from urllib.parse import quote

from public import private, public

from doukimd.config import project_path
from doukimd.errors import BuildError
from doukimd.models import Config
from doukimd.routing import check_output_routes, safe_key
from doukimd.runtime import typechecked


@private
@typechecked
def collect_asset_root(
    root: Path, patterns: list[str], *, theme: bool
) -> dict[str, bytes]:
    """
    title: Collect one input tree without exposing hidden or source files.
    parameters:
      root: Resolved documentation or theme directory.
      patterns: Explicit file, directory and glob selections.
      theme: Whether HTML files are template inputs.
    returns: Copied bytes keyed by portable output paths.
    """
    result: dict[str, bytes] = {}
    if not patterns:
        return result
    # Glob skips linked directories, including links out of the tree.
    for link in root.rglob('*'):
        if link.is_symlink() and not link.resolve().is_relative_to(root):
            raise BuildError('assets', 'Asset escapes its directory', link)
    sources = {'.md', '.ipynb', '.qmd', '.jinja', '.jinja2', '.j2', '.tpl'}
    if theme:
        sources.update({'.html', '.htm'})
    for pattern in patterns:
        if not safe_key(pattern) or any(
            '**' in part and part != '**' for part in pattern.split('/')
        ):
            raise BuildError('assets', f'Invalid asset pattern: {pattern}')
        matched = False
        # Selecting a directory already recurses through its children.
        selection = pattern.removesuffix('/**')
        for match in root.glob(selection):
            if selection != pattern and not match.is_dir():
                continue
            paths = match.rglob('*') if match.is_dir() else [match]
            for path in paths:
                if not path.is_file():
                    continue
                resolved = path.resolve()
                key = path.relative_to(root).as_posix()
                if not resolved.is_relative_to(root) or not safe_key(key):
                    raise BuildError('assets', 'Unsafe asset path', path)
                hidden = any(
                    part.startswith('.')
                    for part in resolved.relative_to(root).parts
                )
                if hidden or any(
                    part.startswith('.') for part in key.split('/')
                ):
                    if key != pattern or resolved != path:
                        continue
                if {path.suffix.lower(), resolved.suffix.lower()} & sources:
                    raise BuildError(
                        'assets',
                        'Asset pattern selects source or template',
                        path,
                    )
                matched = True
                if key not in result:
                    result[key] = path.read_bytes()
        if not matched and (theme or pattern != 'assets/**'):
            raise BuildError('assets', f'No assets match: {pattern}')
    return result


@public
@typechecked
def copy_assets(root: Path, config: Config) -> dict[str, bytes]:
    """
    title: Combine documentation and theme files in one output namespace.
    parameters:
      root: Project directory.
      config: Validated project settings.
    returns: Output destinations mapped to their asset bytes.
    """
    docs = project_path(root, config.docs_dir)
    result = collect_asset_root(docs, config.assets, theme=False)
    if config.theme.directory and config.theme.assets:
        directory = project_path(root, config.theme.directory)
        if directory == root.resolve():
            raise BuildError(
                'assets', 'Cannot use project root for theme assets'
            )
        custom = collect_asset_root(directory, config.theme.assets, theme=True)
        check_output_routes([*result, *custom])
        result.update(custom)
    return result


@public
@typechecked
def asset_url(
    value: str | None, route: str, assets: Container[str]
) -> str | None:
    """
    title: Resolve a copied asset relative to a planned page.
    parameters:
      value:
        description: Input value to validate or render.
      route:
        description: Planned output path relative to the site root.
      assets:
        description: Asset destinations included in the build.
    returns:
      description: Validated asset link relative to the current page.
    """
    if value is None:
        return None
    if value not in assets:
        raise BuildError('assets', f'Asset is not copied: {value}')
    return quote(posixpath.relpath(value, posixpath.dirname(route) or '.'))
