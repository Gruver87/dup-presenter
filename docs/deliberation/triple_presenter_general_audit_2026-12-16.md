# Triple — general Presenter audit (2026-12-16)

- DeepSeek: `ok` · Runner: deepseek-chat @ api.deepseek.com
- Qwen Max: `ok` · Runner: qwen4-max @ token-plan.ap-southeast-1.maas.aliyuncs.com
- Inventory: `version=0.1.50; ALLOWED_TYPES=30; themes=13; director_presets=7; decks_json=101; mood_packs=10; MCP core≈18/full=45; Remotion-only; Media QA fail-closed`
- Principal: Composer synthesis after both real outputs (operator: paid generative not wanted)

## Full replies

- [`deepseek_presenter_general_audit_2026-12-16.md`](deepseek_presenter_general_audit_2026-12-16.md)
- [`qwen_max_presenter_general_audit_2026-12-16.md`](qwen_max_presenter_general_audit_2026-12-16.md)

## Principal synthesis

Оба согласны: ядро (deck → TTS → Remotion → LUFS → Media QA fail-closed) зрелое; следующий шаг — не новые типы/эффекты и не второй рендерер, а **контракты + DX + воспроизводимость**. Оператор явно отказался от платного generative — P1 cinema fidelity (mid-keyframes / multi-ref / cloud upscale / Imagine) **откладываем**, пока не попросят иначе.

### Пересечения (оба)

| Слой | Согласие |
|------|----------|
| Зрело | Declarative pipeline, honesty language, Remotion-only, MCP/Agent Video Factory, cinema_stage stylized (не photoreal default) |
| Потолок | Discoverability (30 types / 45 MCP), cinema continuity (paid-слой), скорость итерации (NLE preview / ASR) |
| Не трогать | HyperFrames, global deck.camera / city FPV, CapCut clone, multi-agent default, unpaid Imagine, PASS/soak, инфляция типов «на KPI» |
| Добавить | Vendor honesty packs (когда paid снова нужен), help gallery, ASR realign, ограниченный NLE preview (не монтаж), MCP discoverability |

### Где Qwen сильнее DeepSeek (принять)

Qwen сдвинул фокус с «cinema fidelity next» на **фундамент без paid**:

1. Deck JSON Schema v1 + миграции + deck lint  
2. Render manifest + `deck.lock` + инкрементальный ре-рендер  
3. QA-report v1 (reason codes, измеренные значения; hard_fail не waiver)  
4. Provenance / license ledger  
5. MCP hardening (dry_run/estimate, idempotency, APPROVE TTL)  
6. Timing substrate: ASR realign → ритм, не только субтитры  
7. Asset catalog + reuse-first (каталог → free archives → paid только с ask)  
8. QA-гейты читаемости (overflow, glyph coverage, contrast)

DeepSeek полезен как компактный top-10 и жёсткий список non-goals; его P0 «binary C2PA refuse» — дёшевый honesty-пункт, можно взять вместе с Qwen P2.

### Рекомендуемый порядок (с учётом «платные не надо»)

**Сейчас (free/CPU, высокий ROI)**

1. Help gallery / рецепты из корпуса decks + corpus lint  
2. Deck Schema v1 (или ужесточение публичного контракта deck) + lint  
3. QA-report v1 как артефакт (reason codes)  
4. ASR realign productize (CLI/MCP)  
5. MCP core vs full discoverability  
6. Asset catalog / reuse-first для free archives  
7. Provenance ledger для скачанных ассетов  
8. Binary C2PA refuse honesty (строка в help/манифесте)

**Позже / по заказу**

- Vendor honesty packs, mid-keyframes, FLF, cloud upscale — только когда снова нужен paid cinema  
- Deeper NLE preview — только с письменной границей «не CapCut»  
- C2PA embed, Eleven Avatars, SCORM, more langs — P3 по заказу  

### Не трогать (оба + non-goals)

HyperFrames / второй рендерер · global deck.camera · CapCut marketplace · multi-agent default · photoreal hosts default · unpaid Imagine · PASS/soak · новый slide type без пример+тест+галерея · waivers на hard_fail

### Honesty

Оба runner'а реальные (`ok`). CI ≠ soak. Это предложение roadmap, не PASS и не измеренные метрики.
