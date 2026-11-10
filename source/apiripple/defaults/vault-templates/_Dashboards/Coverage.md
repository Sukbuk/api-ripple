---
tags:
  - aps/dashboard
---

# Coverage

```dataview
TABLE page_kind, count(rows) AS count
FROM "APS"
GROUP BY page_kind
SORT count DESC
```

```dataview
TABLE length(rows) AS endpoints
FROM "APS"
WHERE page_kind = "http_reference"
GROUP BY api_title
SORT endpoints DESC
```
