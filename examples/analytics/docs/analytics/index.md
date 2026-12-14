---
template: dashboard.html
render: jinja
---
# Dashboard

Total views: {{ plugins.analytics.total }}

[Download JSON]({{ asset_url("analytics/data.json") }})
