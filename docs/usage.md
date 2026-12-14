# Authoring and configuration

Run `doukimd build --config doukimd.yaml` or `doukimd check`. The latter
renders and validates every page, then discards the generated output. Builds
write each rendered page to temporary storage beside the output directory and
publish the complete site only after all pages and artifacts succeed. A failed
render or staging write leaves the previous site intact. Allow disk space for
both the previous site and its replacement; generated HTML is not retained in
memory.

Paths are relative to the configuration file; directory traversal and paths
escaping the project are rejected.

See the runnable project under `examples/basic`.

## Markdown and metadata

Markdown and `.ipynb` pages under `docs/` become HTML at the same relative
path. Optional YAML
front matter accepts `title`, `render` (`markdown` or `jinja`), and `meta`,
plus the page controls described below.
Unknown keys, duplicate keys, invalid types, and malformed YAML are errors.

Enable Jinja with `render: jinja`. Templates receive `site`, `project`,
`page`, `collections`, `data`, `api`, `plugins`, and `build`. Project configuration and
front matter remain literal YAML. Content is rendered once, before Markdown
parsing. Values returned by templates are not evaluated again.

Content includes come from `includes/`. Use the `md_text` filter when
inserting a plain string into Markdown. Jinja syntax inside code fences is
still evaluated on templated pages: use Jinja raw blocks for literal examples.
Docstring prose is parsed as Markdown and never evaluated as Jinja.

The dialect includes CommonMark, tables, footnotes, read-only task lists
(`- [ ]` and `- [x]`), API blocks and references. Raw HTML is disabled by
default. Python fences use Pygments. Unknown languages fall back to plain
text. Set `heading_permalinks: true` under `theme` to add a self-link to
each Markdown heading. Repeated headings keep their distinct anchors.

## Configuration

Required settings are `site.title` and `project.name`. Defaults are
`schema_version: 1`, `docs_dir: docs`, `output_dir: build`, and
`includes_dir: includes`. Data is a mapping of names to YAML mapping files.
`project.version` is optional. `api.generate_pages` defaults to true.

An API source has `language: python`, a project-relative `root`, and
`modules` containing import paths. Configured modules and their declared
submodules, classes, and functions are collected statically. Included public
declarations require valid Douki docstrings. Explicit Douki visibility and
atpublic decorators control visibility; underscores do not imply privacy.
Literal `__all__` selects exported declarations; package submodules are also
collected. Without `__all__`, local declarations are included, while imports
are followed only when explicitly exported. Unresolved or cyclic exports fail
the build. Re-exports retain their public names and original declaration
identity and location. Exported aliases must resolve within the selected
source folder; runtime inspection and external dependency imports are disabled.

Douki 0.14 and later keep types in Python annotations. Authored YAML contains
descriptions and metadata; `type` fields are rejected by the shipped schema.
Use `parameters: {value: Description of the value.}` and
`returns: Description of the result.`. Write exceptions and warnings as
mappings, such as `warnings: {UserWarning: Explanation of the warning.}`.
Generated signatures and documentation fields retain source annotations through
Douki's public enrichment API. Callable parameters and returns, and documented
class fields, require annotations. Builds never rewrite source docstrings.

Properties, enum values, fields, constants, and annotated type aliases have
reference pages. Data declarations can rely on their source annotations and
values without an invented docstring; class field descriptions are reused
from Douki `attributes`. Handwritten modules, classes, and callables still
require valid Douki documentation. Generated dataclass constructors are
identified as generated and use their statically derived signatures.

Plum dispatch families (including aliases and `Base.method.dispatch`
registrations) retain every signature and its own docstring. Typing overloads
retain their declared signatures and use implementation prose when a stub has
no docstring. Unknown repeated-definition patterns fail instead of retaining
only the last declaration. Inherited members are not expanded in this version.

### Selecting source folders per page

Name sources to isolate packages in a monorepo:

```yaml
api:
  sources:
    - name: arx
      root: packages/arx/src
    - name: irx
      root: packages/irx/src
```

When `modules` is omitted, DoukiMD discovers top-level Python modules and
regular packages in the folder. The folder can also be a package directory
containing `__init__.py`. Set `modules: [irx.table_io]` to select a smaller
surface from a source tree. Namespace packages remain unsupported.

Select a default source for a Markdown page:

```markdown
---
title: IRx reference
api_source: irx
---

::: api irx.table_io
members: public
:::

See {@api irx.table_io}.
```

An individual API block can override the page choice with `source: arx`.
Fully qualified references such as `{@api python:arx:arx.get_version}` can
link across sources. Ambiguous unscoped names and unknown source names fail
the build. Folder paths are configured once; Markdown uses source names.
Two folders may contain identically named Python packages without collisions.
Duplicate source names are errors.

Named sources use identities `python:<source>:<qualified-name>` and routes
`api/python/<source>/<qualified-name>.html`. Unnamed sources retain the
original `python:<qualified-name>` identities and routes. The symbol inventory
includes `source_name`, original `canonical` identity, `generated`, and
callable `variants` with signatures and declaration lines.
When API names collide on a case-insensitive filesystem (such as a public
`Compiler` class and a `compiler` module), their filenames receive stable
identity-derived suffixes. API references and generated summaries use the
planned routes automatically.

## API blocks and references

```markdown
::: api python:example.add
show_source: true
:::
```

API blocks accept `members: none` or `members: public` and boolean
`show_source`. The latter displays a source location, not a repository link.
`{@api python:example.add}` links to the canonical generated page.
Unknown symbols and references without a generated destination fail the build.

Generated pages live at `api/python/<qualified-name>.html`. Duplicate routes
are errors; authored overrides and canonical aliases are not implemented.
API directives inside docstrings are rejected.

When collected symbols exist and `api.generate_pages` is enabled, the engine
also generates `api/index.html` (served at `/api/`). The menu gathers all
references under **API Docs**, with nested modules, classes, and functions.
The index lists root declarations; each reference page summarizes and links
to its immediate children. Explicitly selected submodules remain visible
even when their parent module is outside the configured collection.
The default menu is automatic; explicit project menus can place or scope API
entries as described below. The bundled theme expands the active API branch and lists section anchors
under **On this page**. Disabling generated pages removes the API section.

## Project navigation

Without navigation settings, every authored page and the generated API
hierarchy appear in the sidebar. Explicit menus preserve your configured order:

```yaml
navigation:
  navbar:
    - title: Home
      path: index.md
    - title: Arx
      path: arx/index.md
    - title: Tools
      children:
        - title: Repository
          url: https://github.com/arxlang/arx
  default_sidebar: project
  sidebars:
    - id: project
      title: ArxLang
      items:
        - title: Home
          path: index.md
        - title: API Docs
          api: "*"
    - id: arx
      title: Arx
      paths: [arx/, api/python/arx/]
      items:
        - title: Overview
          path: arx/index.md
        - title: Language
          children:
            - title: Getting started
              path: arx/getting-started.md
        - title: Python API
          api: arx
```

`path` is relative to the documentation root and accepts Markdown or HTML
page names, directory URLs, queries, and heading anchors. The engine checks
these targets and computes links relative to each output page. `url` accepts
HTTP, HTTPS, or mailto links. A `children` group needs no target; a page or
external link may also have children.

`api: "*"` inserts the generated API browser in a sidebar.
`api: arx` selects only symbols from the source named `arx` in `api.sources`;
no filesystem paths or handwritten API routes are needed in the menu. A
single package links to its root page. All selected modules and submodules
appear in one flat accordion list. API generation must be enabled and the
selected source must have generated pages.

A sidebar's `paths` match output route prefixes ending in `/`, or exact HTML
routes. The longest matching prefix wins; equally specific matches across
sidebars are errors. Set `sidebar: arx` in front matter to select a menu
explicitly, or `sidebar: false` to hide it. Otherwise the configured
`default_sidebar` applies. With explicit sidebars and no default, unmatched
pages have no sidebar. All configured menu targets are checked, including
menus that are currently hidden. Index links for a product directory mark
that product's navbar branch active on its descendants.

Header API entries link to the API index or a single selected package. When
a named source has multiple roots, the header offers only those root links;
the module accordion stays in the sidebar. Header dropdowns remain
closed until opened by the reader.

The API sidebar keeps the same ordered list of module accordions on every
page. Only one module opens at a time. Each contains a **Module overview**
link and flat declaration links with kind labels; classes never open nested
menus. Their methods, attributes, and nested classes are linked from the
documentation content. Member pages highlight their containing class in
the sidebar with `aria-current="location"`.

The current page's closest module opens automatically; otherwise the first
module starts open. Submodules appear at the same level with dotted names.
When a menu includes multiple roots, names include their package and source
to stay distinct. Named-source menus keep their selected modules even on
pages from another source. Native `details` grouping works without
JavaScript in supporting browsers; the theme adds an exclusivity fallback
for older browsers. All module links remain usable without JavaScript.

Configured nested page menus use full-width accordion headings without tree
lines or increasing indentation. Select a heading to expand or collapse its
children; an **Overview** link inside opens the group's own page, when it
has one.
Groups containing the current page expand automatically, and other groups
start closed. Readers can keep several groups open. Both menu styles work
without JavaScript or Bootstrap.

## Page layouts and branding

Front matter supports `layout: docs` (the default), `full` (unrestricted site
width), or `landing` (full width without the sidebar, title banner, or TOC).
Use boolean `toc`, `show_title`, and `sidebar` to control the standard layout.
A page's first Markdown heading remains authored content; `show_title: false`
hides only the theme banner.

```yaml
site:
  title: ArxLang
  description: Compiler ecosystem documentation
  logo: images/arx-logo.png
  logo_alt: ArxLang
  favicon: favicon.ico
assets: [assets/**, images/**, favicon.ico, styles.css]
theme:
  stylesheets: [styles.css]
```

Top-level `assets` patterns start in `docs_dir`. An explicit list replaces
the default, so keep `assets/**` when needed. `theme.assets` patterns start
in `theme.directory`. Each file keeps its path relative to its own root.
Both roots share one output tree. Logos, favicons, stylesheets and scripts
refer to those copied paths. CSS is copied unchanged, so write its URLs
relative to the published stylesheet.

Patterns select files or whole directories recursively. Only the default
documentation pattern can match nothing. Name hidden files by their exact
paths, such as `.well-known/funding-manifest-urls`. Globs skip hidden paths.
Keep source documents and templates out of asset selections. Paths escaping
their root and collisions with other assets, pages or generated files fail
before publication, including case-only and file-versus-directory conflicts.

For custom homepage markup, opt in with `html: true` in front matter. Combine
it with `render: jinja` to use metadata in HTML or Markdown. This is trusted
authored HTML, without sanitization; enable it only for content you control.
Douki docstrings keep HTML escaped independently of the page setting.
CommonMark requires blank lines around HTML wrappers to parse Markdown inside.
HTML `id` anchors participate in link validation; duplicate ids fail. Local
HTML `href`, `src`, and `poster` attributes are checked and Markdown page
links rewritten, just like ordinary Markdown links. CSS URLs, `srcset`,
inline scripts, and custom-template links are outside this validation.

A page can choose `template: home.html` from `theme.directory`. To customize
part of the bundled layout, that template can extend `page.html` and override
Jinja blocks `head`, `header`, `page_heading`, `page_content`, or `footer`.
For example, `{% extends "page.html" %}` followed by
`{% block footer %}<footer>ArxLang</footer>{% endblock %}` changes the footer.
Missing templates or template paths escaping their configured root fail.

### Links in templates

Use the same helpers in HTML themes and page bodies with `render: jinja`,
including notebook Markdown cells. Pass unescaped paths relative to the
documentation root or a page identity from `page_catalog`. Asset paths use
the shared output tree. For example, a team page can link back to a section
of the homepage and load a photo from its metadata.

```html
<a href="{{ page_url('index.md', fragment='partners') }}">Partners</a>
<img src="{{ asset_url(page.meta.photo) }}" alt="{{ page.meta.name }}">
<link rel="canonical" href="{{ page_url('page:about/team.md', absolute=true) }}">
```

Both helpers encode paths and account for nesting and directory routes.
`absolute=true` requires `site.base_url` and preserves its deployment prefix.
`page_url('api:index')` also works when the API overview is generated.
Pass a fragment without `#`. DoukiMD checks body references after all pages
have anchors, including forward references. Theme calls use the same content
anchors. IDs added only by the HTML layout or JavaScript are outside this
check. Missing targets fail the build. Template expansion runs once.

## Links and output

Relative Markdown links are rewritten to HTML and checked after all pages
and heading anchors are known. Duplicate heading anchors get stable numeric
suffixes. Local images and downloads must match the configured `assets`
patterns (by default `docs/assets/**`).
Absolute external URLs are left alone. Known site-root paths, with or
without the configured deployment prefix, are checked and rebased. Unknown
root paths may belong to another application and pass through unchanged.

### Page routes and discovery

By default every Markdown file and notebook under `docs_dir` keeps its
relative path with an `.html` extension. To serve directory URLs under a
deployment prefix, set these options in your configuration:

```yaml
site:
  title: Community
  base_url: https://example.org/labs
routing:
  style: directory
content:
  include: ["**/*.md", "**/*.ipynb"]
  exclude: ["**/.ipynb_checkpoints/**", "drafts/**"]
```

Patterns match whole, case-sensitive paths relative to `docs_dir`. Use
`/` between components. Within a component, `*`, `?` and bracket expressions
match filenames. A whole `**` component spans zero or more components.
Exclusions take priority before parsing. Asset selection is separate.

With `style: directory`, `index.md` serves `/`. Both `about.md` and
`about/index.md` would write `about/index.html` and serve `/about/`, so
selecting both fails. Generated API filenames stay fixed. From
`about/team.md`, link to the sibling source with `[Overview](index.md)`.
The resulting link is `../` from `/about/team/`. Source links must use the
actual extension. Links to public directories resolve from the public URL.

In templates, `page.url` remains the physical filename, `page.public_path`
is the encoded site path and `page.canonical_url` includes the optional
HTTP(S) base, for example `https://example.org/labs/about/`. Without a
base the canonical value is null. For a legacy fragment, an explicit
`<a id="old-name"></a>` on a trusted `html: true` page preserves the old
link without changing how other headings are named.

### Inspect planned pages

```python
from pathlib import Path
from doukimd.build import page_catalog

for page in page_catalog(Path("doukimd.yaml")):
    print(page.identity, page.public_path)
```

The catalog contains immutable records for selected documents and generated
API pages, including pages omitted from search. It uses static discovery
without rendering, running plugins or writing output. Run `doukimd check`
to also validate links, assets and templates.

Output includes HTML, CSS, the local search script and index, `symbols.json`,
and a versioned build manifest. No generated Markdown is written into source.

DoukiMD replaces an existing output directory only when its manifest identifies
it as a managed build. A failed compilation preserves the previous output.
The output directory must not overlap documentation, source, includes, theme,
or configured data inputs.

## Content collections

Use a collection to list selected pages without maintaining a second index.
For example, publish a blog from both Markdown and notebook articles and
keep the blog landing page out of its own list.

```yaml
collections:
  posts:
    include: ["blog/**/index.md", "blog/**/index.ipynb"]
    exclude: [blog/index.md]
    sort: {field: meta.date, descending: true}
```

Patterns follow `content` rules and apply only to already selected authored
pages. The default include pattern is `**`. Exclusions win, empty selections
are valid, and one page can belong to several collections. Generated API
pages are never selected. Each member is the original immutable catalog
record. It has metadata and planned URLs, with no body or rendered HTML.

In a `render: jinja` page or notebook Markdown cell, list the two most recent
articles with links relative to the current page.

```jinja
{% for post in collections.posts[:2] -%}
- [{{ post.title | md_text }}]({{ page_url(post.identity) }}) · {{ post.meta.date }}
{% endfor %}
```

HTML themes receive the same `collections` mapping. Use bracket access for
names such as `collections["items"]` that overlap mapping methods. In Python,
pass `config.collections` and the result of `page_catalog` to
`doukimd.collections.build_collections` to reuse a catalog without reading
the pages again.

### Ordering and metadata

Collections default to ascending page identity. Sort by `title` or one
`meta.<key>`. Every selected page needs a nonempty string or a finite number
for that field. Mixing text and numbers, booleans, nulls and containers fails.
Text sorts case-sensitively. Ties always use ascending identity, including
when `descending: true`.

Keep publishing fields inside front matter's `meta` mapping.

```yaml
meta:
  date: "2026-03-09"
  updated: "2026-03-10"
  authors: [Mira Chen]
  tags: [Moon, Sketching]
  description: How we picked out crater rims in the evening light.
  image: images/moon.svg
  lang: en
```

Quote publication and revision dates as `YYYY-MM-DD`. Sorting by either
checks calendar validity. Use lists of names and tags, plain text for the
summary and language code, and a copied asset path or absolute HTTP(S) URL
for a preview image. Pass local paths to `asset_url`. Collection ordering
validates only its chosen field. Other JSON metadata stays available to your
templates. The route plan owns the canonical URL.

Run `doukimd build --config examples/collections/doukimd.yaml` to try the
example. Its blog filters and paginates in the browser. All articles remain
visible without JavaScript. The same notebook also appears in a tutorial
sequence ordered by lesson number.

### Publish a collection

With an absolute `site.base_url`, add feeds to the collections example.
Each feed takes the first `limit` members in collection order (20 by default).
Use a separate collection sorted by `meta.updated` and set
`date_field: updated` for a revision feed.

```yaml
feeds:
  - collection: posts
    output: news.xml
    timezone: Europe/Paris
    time: "09:30"
    url_parameters: {utm_source: newsletter}
  - collection: posts
    format: atom
    output: atom.xml
sitemap:
  enabled: true
```

RSS GUIDs, Atom entry IDs and sitemap locations use canonical URLs.
Only reader links carry tracking parameters. Each selected item needs a
`meta.date` by default. Dates use midnight UTC unless you supply a local
time and IANA zone. A missing clock hour fails validation and a repeated
hour uses its first occurrence. Atom uses `meta.updated` when present and
needs at least one dated item for the feed timestamp.

Supply `meta.description` for an exact summary. Otherwise the feed uses up
to 160 characters of visible body text before a rendered `<!-- more -->`
comment. The sitemap includes all planned pages, even with `search: false`.
Link to these files with ordinary document links or `asset_url`.

HTML themes receive `feeds` with `href`, `type` and `title` for discovery.
The default theme uses `page.title`, `page.description`, `page.lang`,
`page.canonical_url`, `page.image_url` and `page.updated` for page and
Open Graph metadata. Page metadata overrides `site.description`, `site.lang`
and `site.image`. Local previews use the asset registry and become absolute
when the site has a base URL.

### Revision history and converted sources

Set `git_metadata: {enabled: true}` to fill missing `meta.updated` dates
before collection sorting. Add `creation: true` to fill missing `meta.date`
from the addition of the current path. Both use UTC commit days. Authored
values take precedence. Use a full local checkout. Shallow repositories,
untracked files and unavailable history leave dates absent. Builds never
fetch Git history or substitute the build time.

For a converted page, set `origin: papers/study.qmd` alongside `title` in
front matter. The original must be an existing project-relative file outside
the output directory. The catalog exposes this path as `record.origin`.
Only history lookup changes. The discovered page keeps its identity and URL.

## Notebooks

Version 4 Jupyter notebooks are discovered alongside Markdown. A notebook
`tutorials/lesson.ipynb` produces `tutorials/lesson.html`; links and menus can
use the `.ipynb` name, including queries and heading anchors. Notebook and
Markdown files share one route namespace, so matching stems are errors.

When both `docs/study.ipynb` and a conversion at `docs/study.md` exist,
set `exclude: [study.md]` under `content` to render the saved notebook. To publish
the conversion instead, exclude `study.ipynb` and put
`origin: docs/study.ipynb` in the Markdown front matter. For Quarto, produce
Markdown externally and set `origin` to the project-relative `.qmd` path.
Keep generated files separate from hand-written sources.

Builds validate the original document against nbformat's shipped schema and
render existing cells and outputs. They never start a kernel, import notebook
code, install its dependencies, execute cells, or change notebook files.
Run notebooks in Jupyter separately to refresh their saved results.

The first cell, when Markdown, can contain the same YAML front matter as a
`.md` page. Alternatively, put page settings in notebook JSON metadata under
`metadata.doukimd`; first-cell front matter overrides explicitly supplied
fields. All page controls, API source selection, and search exclusion apply.
With `render: jinja`, only Markdown cell sources are templated. Code, raw
cells, attachments, and saved outputs remain literal.

Markdown cells support the normal API blocks, references, local links,
headings, and TOC. Reference definitions and footnotes are scoped to their
cell; footnotes receive unique page-wide ids. Code is highlighted using
`language_info.name` or `kernelspec.language`. Raw cells render as escaped
text. Standard cell tags `remove-cell`, `remove-input`, and `remove-output`
omit the selected content from both HTML and search; the latter two apply
to code cells.

Saved stdout, stderr, and tracebacks render as escaped text without ANSI
control codes. MIME bundles choose one representation in this order: HTML,
SVG, PNG, JPEG, GIF, WebP, Markdown, JSON, then plain text. Markdown outputs
use plain CommonMark and tables without Jinja or API directives. Unsupported
formats need a supported fallback; otherwise the build fails with a cell
location. A widget with a plain-text fallback displays that fallback.

PNG and other raster outputs are validated as base64. Images and Markdown
image attachments are embedded as data URLs, with SVG kept in image context.
HTML outputs use sandboxed frames with scripts, forms, parent access, and
external resource loading disabled. Inline styles and embedded data images
are allowed; frames can be resized vertically. Interactive widgets and
JavaScript outputs are not executed. Rich-output links are separate from
document reference validation.

Try `doukimd build --config examples/notebooks/doukimd.yaml` for a complete
example with saved output.

## Local search

Search is enabled by default and runs in the reader's browser, using only the
bundled `search.js` and lazily fetched `search.json`. It indexes guide prose,
code, generated API documentation, and visible notebook content, with links
to Markdown heading anchors. API result titles include qualified identities.
Each query requires all its words; title matches rank above body matches,
and results keep the best matching section per page.

```yaml
search:
  enabled: true
  limit: 8
  min_length: 2
```

`limit` accepts 1–50 results; `min_length` accepts 1–10 characters. Set
`search: false` in page front matter or notebook page metadata to omit that
page from the index. This affects search, not whether the page is published.
Disabling the site search omits its controls, script, and index.

Open search with the header button, `/`, or Ctrl/Cmd+K when outside editable
controls. Arrow keys move between results, Tab follows native dialog focus,
and Escape closes the dialog and restores focus. Queries support Unicode
normalization and case-insensitive matching. Failed index loads show a retry
message. Result text is inserted as text, never interpreted as HTML.

Serve the generated site over HTTP, including under a repository subpath.
For local use: `python -m http.server --directory build`. Browsers generally
block fetching the search index when opening HTML through `file://`.
Search requires JavaScript and native dialog support; other navigation works
without either. Custom themes receive `search`, `search_script`, and
`search_index_url` to integrate their own controls. The index remains a JSON array.
Each record has numeric `schema_version: 1`, plain strings `title` and `text`,
and a string `url` relative to `search.json`. For example, `./` denotes the
directory-style home page and `methods/#results` links to a section. The
bundled dialog also accepts older records without a version.

### Searchable template content

Mark the regions that supply extra text, such as a directory generated
entirely from project data. Leave navigation and shared page chrome outside.

```html
<section data-doukimd-search>
  {% for team in data.projects.teams %}
  <h2>{{ team.name }}</h2>
  <p>{{ team.description }}</p>
  {% endfor %}
</section>
```

These words join the page record. Only validated document headings produce
section results. The extractor skips the original rendered document,
navigation, footers, scripts, styles and explicitly hidden regions such as
`hidden` and `aria-hidden="true"`. It cannot evaluate external CSS or content
added by JavaScript. Page and notebook search exclusions still apply.

### Optional multilingual ranking

The default matcher needs no dependencies. The multilingual example uses
local Lunr scripts with English, Spanish and Portuguese stemmers. Run these
commands from the checkout with DoukiMD and Node installed.

```bash
npm ci --prefix examples/multilingual/theme --ignore-scripts
doukimd build --config examples/multilingual/doukimd.yaml
node tests/search.cjs examples/multilingual/build/search.js examples/multilingual/build
python -m http.server --directory examples/multilingual/build
```

Try `observação` or `observacao` to find *Observações*, `investigadores` to
find *investigador*, and `runs` to open *Running experiments*. The theme
loads the scripts in `theme.scripts` order. The first query builds the index
once per page. All searches stay in the browser.

To supply another ranker, set `doukimdSearchIndex` on the `search-dialog`
element in a deferred theme script. The dialog calls this factory with the
validated records. Return a function that takes the query words (unique,
lowercase, NFKC-normalized) and returns record positions in relevance order
starting at index zero. The dialog resolves links, keeps the best section
per page and renders titles and snippets as text.

## Themes and plugins

The bundled theme uses Bootstrap by default. Configure presentation under
`theme`:

```yaml
theme:
  framework: bootstrap
  color_mode: auto
  palette: terracotta
```

`framework` accepts `bootstrap` or `none`; the latter omits Bootstrap for
custom themes. Bootstrap 5.3.8 CSS and its license are bundled locally.
Builds and readers do not need a CDN, npm, or Bootstrap JavaScript.
The built-in layout and appearance controls also work with `none`.

`color_mode` accepts `auto` (the system preference), `light`, or `dark`.
Readers can change Appearance in the header; their choice overrides the
configured default and is saved per project when browser storage is available.
System mode follows subsequent OS preference changes. Without JavaScript,
the configured light/dark mode is used; `auto` falls back to light.
Navigation stays usable without JavaScript, including on mobile.

`palette` accepts five presets: `terracotta` (the default), `ocean`, `forest`,
`violet`, and `slate`. Each has light and dark colors and works with either
framework setting. Readers can change Palette in the header independently
of Appearance; both choices persist per project when storage is available.
Invalid saved values fall back to configuration. Without JavaScript, the
configured palette still applies.

[![Light and dark colors for all five presets][palette-chart]][palette-chart]

[palette-chart]: assets/color-palettes.svg

Select the chart to open it at full size. It shows all nine theme color roles
in both modes, using the exact preset values.

Terracotta keeps DoukiMD's original colors. The other four presets use
[Radix Colors](https://www.radix-ui.com/colors) 3.0.0 scales under the MIT
license, bundled with their attribution. They require no Radix components,
npm package, or network access. Body text, muted text, links, and active
navigation colors are checked at 4.5:1 or better against their backgrounds.
API-kind colors stay consistent across palettes.

API labels identify modules, classes, functions, and methods in navigation
and declaration headings. Method kinds are collected from class parentage,
including static and class methods. Labels use text as well as color.

Set `theme.directory` to a local directory containing `page.html` to override
the bundled HTML template. Themes receive the content context plus
`content`, `navigation` (the selected sidebar), `navbar`, `sidebar_title`,
`table_of_contents`, and `stylesheet`.
Navigation entries expose `title`, relative `url`, `kind` (null for authored
pages), `current` (exact route),
`active` (current route or descendant), and recursive `children`. Group-only
entries have a null `url`; render their labels without an anchor.
Table-of-contents entries expose `title`, anchor `url`, and `level` (`h2` or
`h3`). Both structures are planned by the engine and can be styled by themes.
HTML autoescaping is enabled;
only the engine-rendered content should use Jinja's `safe` filter.

Templates also receive `theme` settings, `palettes` (supported preset names),
`home_url`, `theme_script`, `logo_url`, `favicon_url`, `extra_stylesheets`, and
`framework_stylesheet` (null for `none`). Load the optional framework CSS
before `stylesheet`. The `page` object includes its API `identifier` and
`kind`, both null for authored pages, as well as all front matter settings. Symbol kinds are also in `symbols.json`.

### Independent themes

To supply all markup and behavior, provide a local `theme/page.html` and
select its static files explicitly. This example publishes `theme/css/base.css`
as `css/base.css`. Keep the theme directory separate from the project root
and the output directory.

```yaml
theme:
  directory: theme
  bundled: false
  framework: none
  assets: [css/**, js/**, images/**, fonts/**]
  stylesheets: [css/base.css]
  scripts: [js/navigation.js, js/site.js]
```

```html
<!doctype html>
<title>{{ page.title }}</title>
{% for url in extra_stylesheets %}<link rel="stylesheet" href="{{ url }}">{% endfor %}
{% for url in extra_scripts %}<script src="{{ url }}" defer></script>{% endfor %}
<main>{% block main %}{{ content | safe }}{% endblock %}</main>
```

Per-page templates can extend this layout and use includes or macros.
Import macros `with context` when they call the page helpers. The default
layout also loads `extra_scripts` in configuration order with `defer`.

- `bundled: true` (default) provides template fallback, theme CSS and scripts,
  palette colors and syntax highlighting styles. `false` requires local
  templates and sets `stylesheet`, `theme_script` and `search_script` to
  null. Highlighted code still has token classes for your CSS.
- `framework` controls Bootstrap separately. Its default is `bootstrap`.
  Use `none` to omit Bootstrap CSS and its license.
- `search.enabled` controls `search.json` and `search_index_url`. When
  disabled, both search URLs are null. With search enabled, independent
  themes can use the index with their own controls and scripts.

### Plugins

Enable installed Python entry points from the `doukimd.plugins` group by
name, for example `plugins: [analytics]`. DoukiMD calls each provider once
in configuration order during `check` or `build`. `page_catalog` runs no
plugins. Missing or duplicate entry points and unsupported hooks fail the
build.

Choose exactly one hook per provider, decorated with
`@doukimd.plugins.hookimpl`.

- `doukimd_context(config)` returns a JSON-compatible dictionary. Existing
  providers and callers of `plugin_context(config)` can keep using this API.
- `doukimd_contribute(input)` returns a `PluginContribution`. Use this hook
  when you need planned pages, configured data or generated files.

Both expose their context under `plugins.<name>` in HTML and opt-in content
templates. Context must contain only JSON values with string keys and finite
numbers. A provider receives no other provider's context.

`PluginInput` supplies isolated settings (`config`), the resolved project
`root`, the immutable `catalog` and `collections`, and read-only configured
`data`. The same page records appear in the catalog and collections. Data
is loaded once per build. Derive related output from that snapshot.

```python
import json

from doukimd.plugins import (
    GeneratedArtifact, PluginContribution, PluginInput, hookimpl,
)


@hookimpl
def doukimd_contribute(input: PluginInput) -> PluginContribution:
    summary = {"pages": len(input.catalog)}
    content = json.dumps(summary).encode("utf-8")
    return PluginContribution(
        context=summary,
        artifacts=(GeneratedArtifact("reports/count.json", content),),
    )
```

Use unescaped, site-relative POSIX paths and immutable bytes. DoukiMD
registers files before resolving links, so `{{ asset_url("reports/count.json") }}`
and ordinary document links can target them. All files share the output
namespace with pages, copied assets, bundled resources and inventories.
Conflicts and unsafe paths fail before publication.

Plugins run trusted Python. Read inputs without modifying them and return
files through the hook. Never write to live output. `check` discards generated
bytes, while `build` stages them with the site, lists them in the manifest
and retires stale files on the next successful build.

To try the offline dashboard from a checkout, install both packages in a
fresh environment with `python -m pip install . ./examples/analytics`. Run
`doukimd build --config examples/analytics/doukimd.yaml`. The dashboard
and `analytics/data.json` use the same validated counts from `snapshot.json`.

## Initial boundaries

Arx collection, inherited members, dynamic Python APIs,
automatic repository source links, incremental builds, a preview server, and
cross-project inventories are follow-up work. Arx configuration is rejected
until an adapter can consume retained frontend docstrings.
