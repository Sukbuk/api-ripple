---
tags:
  - aps/dashboard
---

# APS Documentation Overview

```dataview
TABLE api_title, doc_version, length(rows) AS pages
FROM "APS"
WHERE file.name != "_ACC"
GROUP BY api_title
SORT api_title ASC
```

## Recent runs

See [[Run Log]] in `_Meta`.
