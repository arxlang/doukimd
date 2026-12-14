"""
title: Publish collection feeds and the canonical page inventory.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from collections.abc import Mapping, Sequence
from datetime import datetime, time, timezone
from email.utils import format_datetime
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from public import private

from doukimd.collections import calendar_day
from doukimd.errors import BuildError
from doukimd.models import (
    FeedSettings,
    Page,
    PageRecord,
    SitemapSettings,
    SiteSettings,
)
from doukimd.plugins import GeneratedArtifact
from doukimd.routing import valid_base_url
from doukimd.runtime import typechecked
from doukimd.template_urls import TemplateURLs

ATOM = 'http://www.w3.org/2005/Atom'


@private
@typechecked
def xml_artifact(output: str, root: ET.Element) -> GeneratedArtifact:
    """
    title: Serialize XML while rejecting characters forbidden by XML 1.0.
    parameters:
      output: Validated destination.
      root: Completed document.
    returns: Managed XML file.
    """
    document = ET.tostring(root, encoding='unicode', xml_declaration=True)
    if re.search(
        r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', document
    ):
        raise BuildError('publishing', f'Invalid XML character in {output}')
    return GeneratedArtifact(output, document.encode('utf-8'))


@private
@typechecked
def canonical(page: PageRecord) -> str:
    """
    title: Require a public identity for syndicated content.
    parameters:
      page: Catalog member.
    returns: Untracked canonical URL.
    """
    if not page.canonical_url:
        raise BuildError('publishing', 'Publishing requires site.base_url')
    return page.canonical_url


@private
@typechecked
def generate_sitemap(
    settings: SitemapSettings, catalog: Sequence[PageRecord]
) -> GeneratedArtifact | None:
    """
    title: Enumerate public pages independently of search indexing.
    parameters:
      settings: Output policy.
      catalog: Canonical pages including generated references.
    returns: Sitemap file when enabled.
    """
    if not settings.enabled:
        return None
    root = ET.Element(
        'urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'
    )
    for page in catalog:
        url = ET.SubElement(root, 'url')
        ET.SubElement(url, 'loc').text = canonical(page)
        if 'updated' in page.meta:
            day = calendar_day(
                page.meta['updated'],
                'publishing',
                f'{page.identity} meta.updated',
            )
            ET.SubElement(url, 'lastmod').text = day.isoformat()
    return xml_artifact(settings.output, root)


@private
@typechecked
def feed_links(
    settings: Sequence[FeedSettings], site: SiteSettings
) -> tuple[dict[str, str], ...]:
    """
    title: Share deployment-aware feed identifiers with HTML themes.
    parameters:
      settings: Ordered feed declarations.
      site: Site defaults and deployment prefix.
    returns: Discovery links with media types and display titles.
    """
    return tuple(
        {
            'href': site.base_url.rstrip('/') + '/' + quote(feed.output),
            'type': f'application/{feed.format}+xml',
            'title': feed.title or site.title,
        }
        for feed in settings
    )


@private
@typechecked
def feed_date(page: PageRecord, key: str, feed: FeedSettings) -> datetime:
    """
    title: Interpret a calendar date once in the configured zone.
    parameters:
      page: Selected item.
      key: Required date field.
      feed: Wall clock and time zone.
    returns: Aware timestamp using the first occurrence of a repeated hour.
    """
    label = f'{feed.output}: {page.identity} meta.{key}'
    if key not in page.meta:
        raise BuildError('publishing', f'{label} is missing')
    day = calendar_day(page.meta[key], 'publishing', label)
    zone = ZoneInfo(feed.timezone)
    value = datetime.combine(day, time.fromisoformat(feed.time), zone)
    try:
        round_trip = value.astimezone(timezone.utc).astimezone(zone)
    except OverflowError as error:
        raise BuildError('publishing', f'{label} is out of range') from error
    if round_trip != value:
        raise BuildError('publishing', f'{label} has a nonexistent local time')
    return value


@private
@typechecked
def labels(page: PageRecord, key: str) -> tuple[str, ...]:
    """
    title: Require literal lists for feed authors and tags.
    parameters:
      page: Selected catalog entry.
      key: Metadata field to read.
    returns: Values in authored order.
    """
    values = page.meta.get(key, ())
    if not isinstance(values, tuple) or any(
        not isinstance(value, str) or not value.strip() for value in values
    ):
        raise BuildError(
            'publishing',
            f'{page.identity} meta.{key} requires a list of names',
        )
    return values


@private
@typechecked
def add_item(
    parent: ET.Element, feed: FeedSettings, page: PageRecord, summary: str
) -> datetime:
    """
    title: Encode an entry with an identity independent of click tracking.
    parameters:
      parent: RSS channel or Atom feed.
      feed: Configured feed policy.
      page: Selected page.
      summary: Authored description or a plain text excerpt.
    returns: Entry revision time for the feed timestamp.
    """
    url = canonical(page)
    link = url
    if feed.url_parameters:
        link += '?' + urlencode(sorted(feed.url_parameters.items()))
    stamp = feed_date(page, feed.date_field, feed)
    authors = labels(page, 'authors')
    tags = labels(page, 'tags')
    if feed.format == 'rss':
        item = ET.SubElement(parent, 'item')
        ET.SubElement(item, 'title').text = page.title
        ET.SubElement(item, 'link').text = link
        ET.SubElement(item, 'guid', isPermaLink='true').text = url
        ET.SubElement(item, 'pubDate').text = format_datetime(stamp)
        ET.SubElement(item, 'description').text = summary
        for author in authors:
            ET.SubElement(item, 'dc:creator').text = author
        for tag in tags:
            ET.SubElement(item, 'category').text = tag
        return stamp
    entry = ET.SubElement(parent, 'entry')
    ET.SubElement(entry, 'id').text = url
    ET.SubElement(entry, 'title').text = page.title
    ET.SubElement(entry, 'link', href=link)
    ET.SubElement(entry, 'summary').text = summary
    if 'date' in page.meta:
        published = (
            stamp
            if feed.date_field == 'date'
            else feed_date(page, 'date', feed)
        )
        ET.SubElement(entry, 'published').text = published.isoformat()
    if feed.date_field != 'updated' and 'updated' in page.meta:
        stamp = feed_date(page, 'updated', feed)
    ET.SubElement(entry, 'updated').text = stamp.isoformat()
    for author in authors:
        ET.SubElement(ET.SubElement(entry, 'author'), 'name').text = author
    for tag in tags:
        ET.SubElement(entry, 'category', term=tag)
    return stamp


@private
@typechecked
def generate_feeds(
    settings: Sequence[FeedSettings],
    collections: Mapping[str, tuple[PageRecord, ...]],
    site: SiteSettings,
    excerpts: Mapping[str, str],
) -> tuple[GeneratedArtifact, ...]:
    """
    title: Syndicate selected records without rendering their pages again.
    parameters:
      settings: Ordered feed declarations.
      collections: Planned and sorted collection memberships.
      site: Site defaults and deployment base.
      excerpts: Bounded fallback summaries by page identity.
    returns: Managed XML files in configuration order.
    """
    files = []
    home = site.base_url.rstrip('/') + '/'
    for feed, link in zip(settings, feed_links(settings, site), strict=True):
        description = feed.description or site.description or link['title']
        if feed.format == 'rss':
            root = ET.Element(
                'rss',
                {
                    'version': '2.0',
                    'xmlns:atom': ATOM,
                    'xmlns:dc': 'http://purl.org/dc/elements/1.1/',
                },
            )
            parent = ET.SubElement(root, 'channel')
            ET.SubElement(parent, 'link').text = home
            ET.SubElement(parent, 'description').text = description
            ET.SubElement(parent, 'language').text = site.lang
            ET.SubElement(parent, 'atom:link', {'rel': 'self', **link})
        else:
            root = parent = ET.Element(
                'feed', {'xmlns': ATOM, 'xml:lang': site.lang}
            )
            ET.SubElement(parent, 'id').text = link['href']
            ET.SubElement(parent, 'link', {'rel': 'self', **link})
            ET.SubElement(parent, 'link', href=home)
            ET.SubElement(parent, 'subtitle').text = description
            ET.SubElement(
                ET.SubElement(parent, 'author'), 'name'
            ).text = site.title
        ET.SubElement(parent, 'title').text = link['title']
        stamps = []
        for page in collections[feed.collection][: feed.limit]:
            summary = page.meta.get(
                'description', excerpts.get(page.identity, '')
            )
            if not isinstance(summary, str):
                raise BuildError(
                    'publishing',
                    f'{page.identity} requires a text description',
                )
            stamps.append(add_item(parent, feed, page, summary))
        if feed.format == 'atom':
            if not stamps:
                raise BuildError(
                    'publishing', f'{feed.output} needs a dated entry for Atom'
                )
            ET.SubElement(parent, 'updated').text = max(stamps).isoformat()
        files.append(xml_artifact(feed.output, root))
    return tuple(files)


@private
@typechecked
def page_metadata(
    page: Page, site: SiteSettings, urls: TemplateURLs
) -> dict[str, str | None]:
    """
    title: Resolve shared page metadata independently of the HTML theme.
    parameters:
      page: Planned page with authored or enriched metadata.
      site: Site defaults.
      urls: Bound asset resolver.
    returns: Effective description, language, preview image and revision date.
    """
    meta = page.settings.meta
    description = meta.get('description', site.description)
    language = meta.get('lang', site.lang)
    if not isinstance(description, str):
        raise BuildError(
            'metadata', 'Expected text for meta.description', page.source
        )
    if not isinstance(language, str) or not re.fullmatch(
        r'[a-zA-Z]+(-[a-zA-Z0-9]+)*', language
    ):
        raise BuildError('metadata', 'Invalid meta.lang', page.source)
    updated = None
    if 'updated' in meta:
        updated = calendar_day(
            meta['updated'], 'metadata', f'{page.entry.identity} meta.updated'
        ).isoformat()
    image = meta.get('image', site.image)
    if image is not None:
        if not isinstance(image, str) or not image.strip():
            raise BuildError(
                'metadata', 'Expected a preview image path', page.source
            )
        if re.match(r'https?://', image, re.IGNORECASE):
            if not valid_base_url(image.split('?', 1)[0]) or re.search(
                r'[\s\\\x00-\x1f]', image
            ):
                raise BuildError(
                    'metadata', 'Invalid preview image URL', page.source
                )
        else:
            image = urls.asset_url(image, absolute=bool(site.base_url))
    return {
        'description': description,
        'lang': language,
        'image_url': image,
        'updated': updated,
    }
