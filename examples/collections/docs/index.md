---
render: jinja
---
# The Night Sky Club

## Recent articles

{% for post in collections.posts[:2] -%}
- [{{ post.title | md_text }}]({{ page_url(post.identity) }}) · {{ post.meta.date }}
{% endfor %}
[All field notes]({{ page_url("blog/index.md") }})

## Observing tutorials

{% for lesson in collections.tutorials -%}
1. [{{ lesson.title | md_text }}]({{ page_url(lesson.identity) }})
{% endfor %}
