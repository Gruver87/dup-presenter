# Triple — general Presenter audit round 2 (2026-12-16)

- DeepSeek: `ok` · Runner: deepseek-chat @ api.deepseek.com
- Qwen Max: `ok` · Runner: qwen4-max @ token-plan.ap-southeast-1.maas.aliyuncs.com
- Inventory: v0.1.50; 30 types / 13 themes / 7 presets / 103 decks / 10 moods; MCP 18/45; DX ship 2026-12-16 on main CI green
- Operator: paid generative not priority
- Principal: Composer synthesis after both real outputs

## Full replies

- [`deepseek_presenter_general_audit_2026-12-16_round2.md`](deepseek_presenter_general_audit_2026-12-16_round2.md)
- [`qwen_max_presenter_general_audit_2026-12-16_round2.md`](qwen_max_presenter_general_audit_2026-12-16_round2.md)

## Principal synthesis

Оба согласны: **DX ship закрыл контрактную дыру**; следующий рубеж — не новые типы и не paid cinema, а **исполнение контрактов машиной + скорость итерации + измеренное качество**.

### Пересечения (брать в работу)

| Приоритет | Ставка | Кто |
|-----------|--------|-----|
| P0 | Инкремент / cache по scene_hash **поверх** render_lock (не вместо; не заявлять soak) | оба |
| P0 | Gallery thumbs light vs cosmos | DeepSeek |
| P0 | Единый реестр capabilities → gen schema/gallery/MCP + **drift-CI** + support_matrix | Qwen (сильнее) |
| P0 | Style precedence + `resolved_deck` в lock/provenance | Qwen |
| P0–P1 | Layout/audio QA глубже readability (overflow geometry, timeline drift, ducking) | Qwen; DS scene QA |
| P0–P1 | MCP conformance runnable + dry_run на мутирующих | Qwen |
| P1 | Schema migrate / deck diff | оба |
| P1 | TTS cache (у нас уже есть частично — проверить gaps) | оба |
| P1 | Mood pack lint / theme×mood | DeepSeek |
| P1 | RU pronunciation lexicon | Qwen |
| P1–P2 | Presenter export pack: chapters/script/PDF/caption QA | Qwen |
| P2 | Cookbook из golden_corpus; deck stats | DeepSeek |

### Не трогать (оба)

Paid cinema P1 без ask · HyperFrames / 2nd renderer · global camera · CapCut · C2PA embed · раздувать 30/13/10 · MCP 45 до conformance · invent PASS/soak · ломать семантику render_lock / −16 LUFS / ready=false

### Отличия от round 1

Round 1 → сделали schema/gallery/lock/provenance/MCP audit/readability/NLE.  
Round 2 → **не повторять DX**; фокус на drift после DX, комбинаторика, cache/инкремент, измеренный QA, migrate.

### Honesty

Оба runner'а реальные (`ok`). CI ≠ soak. Рекомендации — roadmap, не PASS.
