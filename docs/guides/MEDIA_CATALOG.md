# Media catalog, Coverr, and B-roll

Local-first catalog plus optional stock adapters. Keys stay in env / secret store — never git.

## Surfaces

| Piece | Role |
|-------|------|
| `media_catalog` + `GET /api/media/catalog` | Inventory of local / curated media |
| Coverr adapter | `coverr_adapter.py` — video + music; deck `background.provider=coverr`; `COVERR_API_KEY` |
| B-roll | `broll_media.py` (Pexels Videos first-class), curated `assets/broll_pack/`, `fetch_broll_pack.py` |
| Console | `POST /api/broll/search` |

## Operator rules

1. Prefer local / curated pack before paid egress.  
2. Privacy Lock (`--offline-only`) blocks stock fetches — expected.  
3. Attribution / license fields must survive into publish credits when required by the source.  
4. Do not invent URLs; use catalog / search results only.

## Related

- [VISUAL_CONTRACT.md](../VISUAL_CONTRACT.md)  
- [GETTING_STARTED.md](../GETTING_STARTED.md)  
- [SECURITY.md](../../SECURITY.md)
