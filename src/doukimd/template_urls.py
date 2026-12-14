"""
title: Resolve template links against one build's pages and static files.
"""

from __future__ import annotations

from collections.abc import Container
from dataclasses import dataclass, field
from typing import cast
from urllib.parse import quote

from public import private

from doukimd.assets import asset_url
from doukimd.errors import BuildError
from doukimd.indexes import SiteIndex
from doukimd.models import Page
from doukimd.routing import canonical_url, relative_public_url
from doukimd.runtime import typechecked


@private
@typechecked
@dataclass(repr=False)
class TemplateURLs:
    """
    title: Bind URL helpers to a single originating page.
    attributes:
      origin: Page containing the template call.
      site: Validated routing plan.
      assets: Names of copied assets.
      base_url: Optional deployment prefix including the origin.
      fragments: Anchor checks awaiting complete target documents.
      body_assets: Unambiguous body URLs mapped to their shortest form.
    """

    origin: Page
    site: SiteIndex
    assets: Container[str]
    base_url: str
    fragments: list[tuple[Page, str]] = field(init=False, default_factory=list)
    body_assets: dict[str, str] = field(init=False, default_factory=dict)

    def page_url(
        self,
        source_or_identity: str,
        *,
        fragment: str | None = None,
        absolute: bool = False,
    ) -> str:
        """
        title: Link to a source key or a planned page identity.
        parameters:
          source_or_identity: Exact unescaped source path or identity.
          fragment: Optional unescaped content anchor without a hash.
          absolute: Include the deployment base URL.
        returns: Encoded URL preserving the planned routing style.
        """
        target = self.site.by_source.get(
            source_or_identity
        ) or self.site.by_identity.get(source_or_identity)
        if target is None:
            raise BuildError(
                'references',
                f'Unknown page: {source_or_identity}',
                self.origin.source,
            )
        url = (
            canonical_url(self.base_url, target.entry)
            if absolute
            else relative_public_url(self.origin.entry, target.entry)
        )
        if url is None:
            raise BuildError(
                'references',
                'Absolute URLs require site.base_url',
                self.origin.source,
            )
        if fragment is not None:
            self.fragments.append((target, fragment))
            url += '#' + quote(fragment, safe='')
        return url

    def asset_url(self, path: str, *, absolute: bool = False) -> str:
        """
        title: Link to a copied file in either asset root.
        parameters:
          path: Unescaped output path relative to the site root.
          absolute: Include the deployment base URL.
        returns: Encoded URL relative to this output page or absolute.
        """
        try:
            url = cast(
                str,
                asset_url(
                    path, '' if absolute else self.origin.route, self.assets
                ),
            )
        except BuildError as error:
            raise BuildError(
                error.phase, error.message, self.origin.source
            ) from error
        if absolute:
            if not self.base_url:
                raise BuildError(
                    'references',
                    'Absolute URLs require site.base_url',
                    self.origin.source,
                )
            return self.base_url.rstrip('/') + '/' + url
        return url

    def body_asset_url(self, path: str, *, absolute: bool = False) -> str:
        """
        title: Disambiguate source links when routing adds a directory.
        parameters:
          path: Unescaped asset key.
          absolute: Include the deployment base URL.
        returns: A working URL even outside a parsed Markdown link.
        """
        url = self.asset_url(path, absolute=absolute)
        source = self.origin.entry.source_key
        depth = self.origin.route.count('/')
        if absolute or not source or depth == source.count('/'):
            return url
        # Going via the site root is valid from the output but would
        # escape from the shallower source. No valid literal link can
        # mean a different file with this spelling.
        via_root = '../' * depth + quote(path)
        self.body_assets[via_root] = url
        return via_root

    def validate_fragments(self) -> None:
        """
        title: Check every requested anchor once all documents are parsed.
        """
        for target, fragment in self.fragments:
            if fragment not in target.anchors:
                raise BuildError(
                    'references',
                    'Unknown heading anchor: '
                    f'{target.entry.identity}#{fragment}',
                    self.origin.source,
                )
        self.fragments.clear()
