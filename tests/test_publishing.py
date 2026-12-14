"""
title: Check XML identity, syndication fields and managed publication.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

from pathlib import Path

import pytest

from doukimd.build import (
    MANIFEST,
    build_site,
    check_site,
    compile_site,
    page_catalog,
)
from doukimd.errors import BuildError
from doukimd.runtime import typechecked

ATOM = '{http://www.w3.org/2005/Atom}'
MAP = '{http://www.sitemaps.org/schemas/sitemap/0.9}'


@typechecked
def test_publishing(project: Path) -> None:
    """
    title: Compare RSS and Atom identities with catalog and sitemap URLs.
    parameters:
      project: Temporary project containing a non-blog collection.
    """
    config = project / 'doukimd.yaml'
    config.write_text("""site: {title: "Labs & Guides", base_url: "https://example.org/sub/"}
project: {name: Test}
routing: {style: directory}
collections:
  latest: {sort: {field: meta.date, descending: true}}
feeds:
  - collection: latest
    output: news/rss.xml
    title: 'Stories & notes'
    description: 'Daily <digest>'
    url_parameters: {utm_source: docs, utm_medium: RSS}
    timezone: Europe/Paris
    time: "09:30"
  - {collection: latest, format: atom, output: "all posts.xml", limit: 1}
sitemap: {enabled: true}
""")
    (project / 'docs/index.md').write_text(
        '---\nmeta: {date: "2025-01-02"}\nrender: jinja\n---\n# Welcome\n'
        '[RSS](news/rss.xml) [Map]({{ asset_url("sitemap.xml") }})\n\n'
        'See **{{ site.title }}**.\n\n<!-- more -->\n\nDetails.'
    )
    (project / 'docs/guide #1.md').write_text("""---
title: 'Learn <X> & Y'
search: false
meta:
  date: "2025-06-10"
  updated: "2025-06-11"
  description: 'One & two < three'
  authors: ["Ana & Jo", Mira]
  tags: ["A & B", news]
---
# Guide
Body should not replace the description.
""")
    guide, home = page_catalog(config)
    assert guide.canonical_url == 'https://example.org/sub/guide%20%231/'
    assert not check_site(config).files
    assert not (project / 'build').exists()
    result = compile_site(config)
    files = result.files
    assert files == compile_site(config).files
    rss = ET.fromstring(files['news/rss.xml']).find('channel')
    assert rss is not None
    assert rss.findtext('description') == 'Daily <digest>'
    assert (
        rss.find(f'{ATOM}link').get('href')
        == 'https://example.org/sub/news/rss.xml'
    )
    first, second = rss.findall('item')
    assert first.findtext('guid') == guide.canonical_url
    assert (
        first.findtext('link')
        == guide.canonical_url + '?utm_medium=RSS&utm_source=docs'
    )
    assert first.findtext('title') == 'Learn <X> & Y'
    assert first.findtext('description') == 'One & two < three'
    assert first.findtext('pubDate') == 'Tue, 10 Jun 2025 09:30:00 +0200'
    assert second.findtext('pubDate') == 'Thu, 02 Jan 2025 09:30:00 +0100'
    assert second.findtext('guid') == home.canonical_url
    assert 'See Labs & Guides' in second.findtext('description')
    assert 'Details' not in second.findtext('description')
    assert [t.text for t in first.findall('category')] == ['A & B', 'news']
    assert (
        first.findtext('{http://purl.org/dc/elements/1.1/}creator')
        == 'Ana & Jo'
    )
    atom = ET.fromstring(files['all posts.xml'])
    assert (
        atom.findtext(f'{ATOM}id') == 'https://example.org/sub/all%20posts.xml'
    )
    (entry,) = atom.findall(f'{ATOM}entry')
    assert entry.findtext(f'{ATOM}id') == guide.canonical_url
    assert entry.findtext(f'{ATOM}published') == '2025-06-10T00:00:00+00:00'
    assert (
        entry.findtext(f'{ATOM}updated')
        == atom.findtext(f'{ATOM}updated')
        == '2025-06-11T00:00:00+00:00'
    )
    assert entry.findtext(f'{ATOM}summary') == first.findtext('description')
    assert len(entry.findall(f'{ATOM}author')) == 2
    assert entry.find(f'{ATOM}category').get('term') == 'A & B'
    sitemap = ET.fromstring(files['sitemap.xml'])
    assert [item.findtext(f'{MAP}loc') for item in sitemap] == [
        guide.canonical_url,
        home.canonical_url,
    ]
    assert sitemap[0].findtext(f'{MAP}lastmod') == '2025-06-11'
    assert sitemap[1].find(f'{MAP}lastmod') is None
    html = files[guide.output_path].decode()
    assert f'rel="canonical" href="{guide.canonical_url}"' in html
    assert 'type="application/rss+xml" title="Stories &amp; notes"' in html
    assert 'href="https://example.org/sub/all%20posts.xml"' in html
    assert 'href="news/rss.xml"' in files['index.html'].decode()
    assert {'sitemap.xml', 'all posts.xml', 'news/rss.xml'} <= set(
        json.loads(files[MANIFEST])['files']
    )


@pytest.mark.parametrize(
    ('meta', 'error'),
    [
        ('{}', 'meta.date is missing'),
        ('{date: "2024-02-30"}', 'YYYY-MM-DD'),
        ('{date: "2026-03-29"}', 'nonexistent local time'),
        ('{date: "2025-01-01", tags: test}', 'meta.tags'),
        ('{date: "2025-01-01", authors: [false]}', 'meta.authors'),
        (r'{date: "2025-01-01", description: "bad\x01"}', 'Invalid XML'),
    ],
)
@typechecked
def test_feed_failure(project: Path, meta: str, error: str) -> None:
    """
    title: Fail invalid entries without publishing already rendered pages.
    parameters:
      project: Temporary site.
      meta: Invalid item metadata.
      error: Expected validation detail.
    """
    config = project / 'doukimd.yaml'
    config.write_text("""site: {title: Test, base_url: "https://example.org"}
project: {name: Test}
collections: {pages: {}}
feeds:
  - collection: pages
    output: feed.xml
    timezone: Europe/Paris
    time: "02:30"
""")
    path = project / 'docs/index.md'
    path.write_text('---\nmeta: {date: "2025-01-01"}\n---\n# Prior')
    before = dict(build_site(config).files)
    path.write_text(f'---\nmeta: {meta}\n---\n# New')
    with pytest.raises(BuildError, match=error):
        build_site(config)
    assert (project / 'build/index.html').read_bytes() == before['index.html']
    assert (project / 'build/feed.xml').read_bytes() == before['feed.xml']


@typechecked
def test_empty_collection(project: Path) -> None:
    """
    title: Permit empty RSS but never invent a required Atom timestamp.
    parameters:
      project: Site with a collection that matches no pages.
    """
    config = project / 'doukimd.yaml'
    config.write_text("""site: {title: Test, base_url: "https://example.org"}
project: {name: Test}
collections: {news: {include: []}}
feeds: [{collection: news, output: news.xml, format: rss}]
""")
    rss = ET.fromstring(compile_site(config).files['news.xml'])
    assert not rss.findall('channel/item')
    config.write_text(
        config.read_text().replace('format: rss', 'format: atom')
    )
    with pytest.raises(BuildError, match='dated entry'):
        check_site(config)
