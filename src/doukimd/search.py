"""
title: Build deterministic search records from expanded document content.
"""

from __future__ import annotations

import re

from html.parser import HTMLParser
from typing import TypedDict
from urllib.parse import quote

from markdown_it.token import Token
from public import private, public

from doukimd.models import Page
from doukimd.runtime import typechecked

VOID_TAGS = frozenset(
    {
        'area',
        'base',
        'br',
        'col',
        'embed',
        'hr',
        'img',
        'input',
        'link',
        'meta',
        'param',
        'source',
        'track',
        'wbr',
    }
)
MARKER = 'data-doukimd-search'


@public
class SearchRecord(TypedDict):
    """
    title: Versioned search entry for a page or a validated section.
    attributes:
      schema_version: Format revision shared by all entries.
      title: Plain text page or section label.
      url: Encoded destination relative to the search index.
      text: Plain text for matching and snippets.
    """

    schema_version: int
    title: str
    url: str
    text: str


@private
@typechecked
class TextContent(HTMLParser):
    """
    title: Extract visible text from document fragments or marked regions.
    attributes:
      parts: Text fragments in document order.
      marked_only: Require explicit selection in rendered templates.
      active: Whether text is selected, or null inside an excluded subtree.
      parents: Enclosing elements and the state to restore when they close.
    """

    def __init__(self, *, marked_only: bool = False) -> None:
        """
        title: Initialize a reader for one page.
        parameters:
          marked_only: Start outside the searchable region.
        """
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.marked_only: bool = marked_only
        self.active: bool | None = not marked_only
        self.parents: list[tuple[str, bool | None]] = []

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        """
        title: Apply exclusions before allowing nested selection.
        parameters:
          tag: HTML or SVG element name.
          attrs: Parsed HTML attributes.
        """
        if tag not in VOID_TAGS:
            self.parents.append((tag, self.active))
        if self.active is None:
            return
        attributes = dict(attrs)
        hidden = (
            tag in {'script', 'style', 'template', 'head'}
            or 'hidden' in attributes
            or 'inert' in attributes
            or (attributes.get('aria-hidden') or '').strip().lower() == 'true'
            or re.search(
                r'(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b',
                attributes.get('style') or '',
                re.IGNORECASE,
            )
        )
        if self.marked_only and (
            tag in {'nav', 'footer'}
            or attributes.get('role') in {'navigation', 'contentinfo'}
        ):
            hidden = True
        selected = self.active or MARKER in attributes
        if tag not in VOID_TAGS:
            self.active = None if hidden else selected
        if selected and not hidden:
            self.parts.append(' ')
            if tag == 'img':
                self.parts.append(attributes.get('alt') or '')
                self.parts.append(' ')

    def handle_endtag(self, tag: str) -> None:
        """
        title: Restore the enclosing region, including after nested markers.
        parameters:
          tag: Closing element name.
        """
        if tag in VOID_TAGS:
            return
        for index in range(len(self.parents) - 1, -1, -1):
            name, previous = self.parents[index]
            if name == tag:
                del self.parents[index:]
                self.active = previous
                if self.active:
                    self.parts.append(' ')
                return

    def handle_data(self, data: str) -> None:
        """
        title: Collect only selected text.
        parameters:
          data: Decoded text node.
        """
        if self.active:
            self.parts.append(data)


@private
@typechecked
def extract_template_search_text(rendered_html: str, content: str = '') -> str:
    """
    title: Extract marked theme copy without indexing rendered Markdown twice.
    parameters:
      rendered_html: Final page HTML for the current iteration only.
      content: Document fragment already indexed from its source tokens.
    returns: Additional page-level text, without inferred section anchors.
    """
    if MARKER not in rendered_html:
        return ''
    reader = TextContent(marked_only=True)
    reader.feed(
        rendered_html.replace(content, ' ') if content else rendered_html
    )
    reader.close()
    return ' '.join(''.join(reader.parts).split())


@private
@typechecked
def html_text(value: str) -> str:
    """
    title: Normalize visible HTML into plain search text.
    parameters:
      value:
        description: Input value to validate or render.
    returns:
      description: Normalized visible text extracted from the HTML.
    """
    parser = TextContent()
    parser.feed(value)
    parser.close()
    return ' '.join(''.join(parser.parts).split())


@private
@typechecked
def document_text(tokens: list[Token]) -> str:
    """
    title: Index prose, code, literal outputs, and rich output fallback text.
    parameters:
      tokens:
        description: Parsed document tokens in rendering order.
    returns:
      description: Searchable text from prose, code, and saved outputs.
    """
    reader = TextContent()
    for token in tokens:
        if token.type in {'fence', 'code_block'}:
            reader.handle_data(' ' + token.content + ' ')
        if token.type == 'html_block' and not token.meta.get(
            'notebook_output'
        ):
            reader.feed(token.content)
        for child in token.children or []:
            if child.type in {'text', 'code_inline', 'image'}:
                reader.handle_data(' ' + child.content + ' ')
            elif child.type == 'html_inline' and not child.meta.get(
                'permalink'
            ):
                reader.feed(child.content)
        rich = token.meta.get('search_text')
        if isinstance(rich, str):
            reader.handle_data(' ' + rich + ' ')
    reader.close()
    return ' '.join(''.join(reader.parts).split())


@public
@typechecked
def search_records(
    page: Page, tokens: list[Token], *, template_text: str = ''
) -> list[SearchRecord]:
    """
    title: Emit a page record plus independently linkable Markdown sections.
    parameters:
      page:
        description: Page being compiled or used to resolve links.
      tokens:
        description: Parsed document tokens in rendering order.
      template_text: Additional visible text from marked theme regions.
    returns:
      description: Search records for the page and its Markdown sections.
    """
    if not page.settings.search:
        return []
    # Search links resolve against search.json, including subpath installs.
    url = page.entry.public_path.removeprefix('/') or './'
    title = page.symbol.removeprefix('python:') if page.symbol else page.title
    text = document_text(tokens)
    if template_text and template_text not in text:
        text = f'{text} {template_text}'.strip()
    records: list[SearchRecord] = [
        {'schema_version': 1, 'title': title, 'url': url, 'text': text}
    ]
    headings = [
        index
        for index, token in enumerate(tokens)
        if token.type == 'heading_open' and token.tag in {'h2', 'h3'}
    ]
    for position, start in enumerate(headings):
        end = (
            headings[position + 1]
            if position + 1 < len(headings)
            else len(tokens)
        )
        anchor = tokens[start].attrGet('id')
        if not isinstance(anchor, str) or anchor not in page.anchors:
            continue
        heading = document_text([tokens[start + 1]])
        records.append(
            {
                'schema_version': 1,
                'title': f'{title} · {heading}',
                'url': url + '#' + quote(anchor),
                'text': document_text(tokens[start:end]),
            }
        )
    return records
