# Triple — general Presenter audit round 3 (2026-12-16)

- DeepSeek: `ok` · Runner: deepseek-chat @ api.deepseek.com
- Qwen Max: `ok` · Runner: qwen4-max @ token-plan.ap-southeast-1.maas.aliyuncs.com
- Operator: max upgrade; only local+network shippable; competitive peers
- Principal: Composer synthesis after both real outputs

## Full replies

- [`deepseek_presenter_general_audit_2026-12-16_round3.md`](deepseek_presenter_general_audit_2026-12-16_round3.md)
- [`qwen_max_presenter_general_audit_2026-12-16_round3.md`](qwen_max_presenter_general_audit_2026-12-16_round3.md)

## Principal synthesis

Оба: **контракты обогнали исполнение**. Следующий прирост — замыкание петель (explain→fix, pack→publish, ASR→метрики, cache→reuse), не новые типы и не paid cinema без ask.

### Пересечения (брать в работу сейчас)

| Pri | Ставка | DS | Qwen | Feasible now |
|-----|--------|----|------|--------------|
| P0 | `explain` + reason_code→fix | ✓ | ✓ | CLI+MCP |
| P0 | Corpus: lang + theme coverage | ✓ | ✓ | lint+decks |
| P0 | present/publish: PDF + YT chapters/SRT | ✓ | ✓ | Chromium/ffmpeg stack |
| P0 | MCP job hygiene / score / skill recipes | ✓ | ✓ | offline |
| P0–P1 | scene_cache → clip reuse + concat (fail-closed) | ✓ skip | ✓ skip+proxy | bounded, not Remotion-internal skip |
| P1 | transcript edit metrics / EDL | ✓ | ✓ | ASR path |
| P1 | vendor pack verify (replay) | ✓ | ✓ | offline fixtures |
| P1 | doctor --fix | — | ✓ | whitelist |
| P2 | narrative DAG / formula types | soft | soft | later |

### Не трогать (оба)

HyperFrames · global camera · CapCut · Imagine без ask · invent PASS/soak · vendor mid без pack · ломать Media QA / −16 LUFS / render_lock / soft=0 · заявлять Remotion skip без hash-equivalence

### Ordered impl (principal)

1. Corpus lang + 5 theme showcase decks + lint gate  
2. `explain` registry + CLI + MCP  
3. `mcp_score` + `skill_export`  
4. `vendor_pack_verify` offline  
5. present_pack PDF + publish youtube validator  
6. Bounded clip-cache reuse (fail-closed; no Remotion-skip claim)  
7. Tests + PLATFORM_GAP / CHANGELOG  

Honesty: CI ≠ soak. Incremental = our clip reuse, not Remotion engine skip.

## Implemented this turn (principal)

Shipped on disk (not necessarily pushed): corpus lang+5 theme showcases+`--strict`;
`explain` + registry; `present_pack --pdf`; `publish_youtube`; `mcp_score` + resource;
`skill_export`; `vendor_pack_verify`; `clip_cache_reuse` plan; MCP resources (tools stay 45).
Deferred (needs more engineering / hash gate): Remotion dirty-skip+proxy, job cancel SSE,
`doctor --fix`, transcript EDL metrics, OTIO already exists as tool.
