# Golden vault tests (v2)

Pytest modules compare pipeline output to recorded trees under `tests/golden/vault/`.

Update recordings intentionally:

```bash
pytest tests/test_golden_sync.py --update-golden
```

(Flag to be implemented when the first full scenario lands.)

Scenarios (R1 exit):

1. First sync → non-empty notes for fixture corpus
2. Second sync (all 304) → byte-identical vault
3. CDN slug-only change → zero new `page_versions`
