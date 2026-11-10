---
tags:
  - aps/dashboard
---

# Recent Changes

```dataview
LIST
FROM "_Changes"
SORT file.name DESC
LIMIT 10
```

```dataview
TABLE portal_url, http_method, endpoint_path, content_hash
FROM "APS"
WHERE last_changed
SORT last_changed DESC
LIMIT 25
```

> Note: `last_changed` is populated when frontmatter is refreshed on change runs.
