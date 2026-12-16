# DeepSeek — general Presenter audit round 3

**Runner: deepseek-chat @ api.deepseek.com**

Status: `ok`

Inventory: `version=0.1.50; ALLOWED_TYPES=30; themes=13; director_presets=7; decks_json=103; mood_packs=10 (action, city, comedy, dacha, drama, fantasy, horror, nature, retro, space); registry=types=30 themes=13 moods=10; MCP profiles core≈18 / full=45 (per CHANGELOG 0.1.50); PyPI dup-presenter; Remotion-only; Media QA fail-closed; DX_R1_2026-12-16: schema/gallery/corpus_lint/qa.reason_codes/render_lock/provenance/asset_catalog/mcp_contract/readability/nle_preview/ASR/golden; DX_R2_contracts: capability_registry+drift, style_resolve/resolved_deck, scene_cache fingerprint (NOT Remotion skip), gallery thumbs, layout_qa, audio_qa_v2, deck_diff/migrate, mood_lint, pronunciation_lexicon_ru, present_pack, cookbook/deck_stats, apply_brand_kit dry_run; DX_WIRING: layout_qa→deck_doctor, lexicon→ru_speech, style_fp→build_deck lock, MCP dry_run render_deck+provenance, skeleton budget+estimate_only, mcp_contract soft=0; tip NOT necessarily pushed — WIP on disk; non-goals: HyperFrames dual renderer, global deck.camera city FPV, CapCut clone, unpaid Imagine without ask, invent PASS/soak.`

---

# Аудит dup-presenter 0.1.50 — round 3: максимальный shippable апгрейд

## 1. Зрелость vs потолок после wiring wave

**Что уже есть (не переизобретать):** полный конвейер Deck→TTS→Remotion→−16 LUFS→Media QA fail-closed; 30 типов / 13 тем / 7 пресетов / 10 moods / ~103 деки; MCP 18|45; Console/Docker/GHCR/PyPI; DX R1 (schema, gallery, corpus_lint, QA reason_codes, render_lock, provenance, asset_catalog, mcp_contract, readability, nle_preview, ASR, golden); DX R2 (capability_registry+drift, style_resolve, scene_cache fingerprint *план*, thumbs, layout/audio QA v2, deck_diff/migrate, mood_lint, RU lexicon, present_pack, cookbook/stats); wiring (layout_qa→doctor, lexicon→ru_speech, style_fp→build_deck lock, MCP dry_run render_deck+provenance, skeleton budget+estimate_only, mcp_contract soft=0).

**Где потолок сейчас (честно):**
- **Контракты есть, исполнения нет.** scene_cache — только fingerprint-план, реального dirty-skip в Remotion нет. Это самый крупный «долг обещания»: DX R2 заявил контракт, но не эффект.
- **Publish-слой недозрелый.** present_pack есть, PDF внутри — нет; SCORM — P3; YouTube chapters — частично. Пользователь получает «пакет», но не готовый к загрузке артефакт.
- **Explain/migrate — половина.** deck_diff/migrate есть, `dup explain` — нет. Это блокирует onboarding и CI-диагностику.
- **Corpus-гигиена:** 5 неиспользуемых тем, 3 деки без lang — это шум в drift и в capability_registry.
- **Vendor schema labs** (Kling mid/native-audio, Luma, Veo) — evidence packs, не soak. Честно: это не «фича», это «доказательство совместимости».
- **Descript-grade polish** — неизмерим, значит не цель. Цель — метрики (WER, cut-accuracy, silence-ratio).

**Потолок после wiring wave:** продукт стал **контрактно-зрелым**, но **эффектно-недозрелым** в трёх местах: (а) реальный инкремент рендера, (б) готовый к публикации артефакт, (в) объяснимость для агента/CI. Всё остальное — либо сделано, либо non-goal.

---

## 2. Competitive gaps vs топы — таблица

| Peer / кластер | Gap у Presenter | Feasible Presenter bet (local + network) |
|---|---|---|
| **Remotion Studio** | Нет live-preview сцены без полного рендера; нет «scrub» по таймлайну | `dup preview --scene <id> --at <ms>` → рендер одного кадра/сегмента через Remotion `renderStill`/`renderMedia` с `--frames`; MCP tool `preview_scene` (dry_run=false, но bounded budget). Локально: CLI. Сеть: MCP/HTTP. |
| **HyperFrames** | Non-goal (2-й движок). Не трогаем. | — |
| **Manim-like narrative** | Нет «narrative graph» — сцены линейны | `deck.narrative` (опционально): DAG сцен с ветвлением по mood/audience; рендер — топологический порядок. Локально: schema + resolver. Сеть: MCP `resolve_narrative`. **P2**, не P0. |
| **Cursor/Claude skills / Video-as-Code agents** | Нет готового skill-пакета для агента (только MCP) | `dup skill install` → генерация `.cursor/skills/dup-presenter/SKILL.md` + `mcp.json` из capability_registry. Локально: CLI. Сеть: MCP `list_skills`. **P0** — дёшево, закрывает агентский gap. |
| **Glama MCP scores** | Нет публичного score-артефакта | `dup mcp score` → JSON с покрытием tools/resources/prompts, latency-бюджетами, error-rate из golden. Локально: CLI. Сеть: HTTP `/mcp/score`. **P1**. |
| **Descript (edit-from-transcript)** | ASR есть, но нет «cut+polish» цикла с метриками | `dup transcript edit --cut-fillers --cut-silence --max-gap 400ms` → новый deck + отчёт (WER, cut-accuracy, silence-ratio). Локально: CLI+ASR. Сеть: MCP `transcript_edit`. **P0** — это измеримо, в отличие от «Descript-grade». |
| **Runway/Kling/Luma/Veo** | Vendor packs частичные; нет evidence-pack контракта | `dup vendor pack verify <vendor>` → прогон schema-фикстур (не soak!), отчёт `evidence.json` с полями `schema_version`, `fields_ok`, `native_audio`, `mid_frame`. Локально: CLI. Сеть: MCP `vendor_pack_verify`. **P1** — закрывает «vendor schema labs» без soak. |
| **HeyGen/Synthesia** | Stage default + BYO pack есть; нет «avatar parity report» | `dup avatar report` → сравнение Stage vs BYO по latency/quality-метрикам (не субъективно). Локально: CLI. Сеть: MCP `avatar_report`. **P2**. |
| **YouTube chapters / SCORM light** | present_pack без PDF; chapters частично | `dup publish pack --format pdf,chapters,scorm-light` → PDF (через существующий рендер), chapters.md, scorm-light zip (manifest+index). Локально: CLI. Сеть: MCP `publish_pack`. **P0** — «готовый к загрузке артефакт». |
| **DevEx: schema drift CI, explain/migrate** | `dup explain` нет; drift CI частично | `dup explain <deck|error|capability>` → человекочитаемое объяснение из reason_codes+capability_registry. Локально: CLI. Сеть: MCP `explain`. **P0**. |

---

## 3. Top «стоит добавить» — новые, shippable

### P0 (делать сегодня)
1. **`dup explain`** — объяснение деки/ошибки/capability из reason_codes + capability_registry. Done: CLI возвращает 0 на валидной деке, 1 на невалидной с человекочитаемым текстом; MCP tool `explain` в mcp_contract; golden-тест на 3 кейса (ok, qa_fail, drift).
2. **`dup publish pack --format pdf,chapters,scorm-light`** — готовый к загрузке артефакт. Done: PDF генерируется из существующего рендера (без нового движка), chapters.md с таймкодами из deck, scorm-light zip с `imsmanifest.xml` + `index.html`; MCP `publish_pack`; golden на 1 деку.
3. **`dup transcript edit --cut-fillers --cut-silence`** — измеримый Descript-lite. Done: CLI принимает ASR-выход, возвращает новый deck + `report.json` (WER до/после, cut-accuracy, silence-ratio); MCP `transcript_edit`; golden на 1 аудио.
4. **`dup skill install`** — агентский skill-пакет из capability_registry. Done: генерирует `.cursor/skills/dup-presenter/SKILL.md` + `mcp.json`; CLI exit 0; MCP `list_skills`; тест на идемпотентность.
5. **scene_cache → реальный Remotion dirty-skip (bounded)** — закрыть «долг обещания». Done: `build_deck --cache` пропускает сцены с совпадающим fingerprint (не Remotion skip, а наш skip на уровне входов); метрика `cache_hit_ratio` в отчёте; тест: 2-й билд быстрее на ≥30% на 5-сценной деке; MCP `build_deck` возвращает `cache_stats`.

### P1
6. **`dup vendor pack verify <vendor>`** — evidence-pack контракт (Kling/Luma/Veo schema-фикстуры). Done: `evidence.json` с полями; CLI exit 0/1; MCP `vendor_pack_verify`; golden на 1 фикстуру.
7. **`dup mcp score`** — публичный score-артефакт. Done: JSON с покрытием tools/resources/prompts, latency-бюджетами, error-rate из golden; HTTP `/mcp/score`; тест на схему.
8. **`dup preview --scene <id> --at <ms>`** — bounded preview. Done: рендер одного кадра через Remotion `renderStill`; CLI exit 0; MCP `preview_scene` с budget-гардом; тест на 1 сцену.
9. **Corpus-гигиена** — 5 неиспользуемых тем + 3 деки без lang. Done: `corpus_lint --strict` падает на них; миграция добавляет lang; тест на 0 warnings.

### P2
10. **`deck.narrative` DAG** — опциональный narrative graph. Done: schema + resolver + MCP `resolve_narrative`; тест на 2 ветки.
11. **`dup avatar report`** — Stage vs BYO метрики. Done: CLI + MCP; тест на 1 пару.

---

## 4. «Не трогать» + non-goals

- **HyperFrames / 2-й движок** — non-goal, конфликт. Не предлагать.
- **Global `deck.camera` city FPV** — non-goal.
- **CapCut clone** — non-goal.
- **Unpaid Imagine без ask** — non-goal.
- **Invent PASS/soak/mainnet** — запрещено.
- **C2PA binary, Eleven Avatars, full SCORM** — P3, только по заказу.
- **Descript-grade polish как цель** — неизмерим; заменяем метриками (см. P0-3).
- **Vendor mid-frame без pack** — не предлагать; только evidence-pack (P1-6).
- **Paid P1 cinema fidelity** — только с ask+budget, не в этом апгрейде.

---

## 5. Слои

- **Код/фичи:** explain, publish_pack (PDF/chapters/scorm-light), transcript_edit, skill_install, scene_cache dirty-skip, vendor_pack_verify, mcp_score, preview_scene, corpus-гигиена, narrative DAG (P2), avatar_report (P2).
- **Ассеты:** PDF-шаблон (из существующего рендера), scorm-light manifest, skill-шаблон SKILL.md, vendor-фикстуры (Kling/Luma/Veo schema), chapters-шаблон.
- **Paid/cloud:** не трогаем в этом апгрейде; vendor_pack_verify — offline schema, не soak.
- **Docs/DX:** `dup explain` в HELP_GALLERY; cookbook-рецепты для publish_pack и transcript_edit; mcp_contract обновить на новые tools; capability_registry + drift на новые capabilities.
- **Network/MCP/CI:** новые MCP tools (explain, publish_pack, transcript_edit, list_skills, vendor_pack_verify, mcp_score, preview_scene, resolve_narrative, avatar_report); HTTP `/mcp/score`; CI: golden на каждый P0; drift-тест на capability_registry.

---

## 6. P0 — как проверить локально и по сети

| P0 | Локально | По сети (MCP/HTTP) |
|---|---|---|
| **explain** | `dup explain deck.json` → exit 0/1, текст из reason_codes; golden 3 кейса | MCP `explain` tool; HTTP `/explain`; тест на schema ответа |
| **publish_pack** | `dup publish pack --format pdf,chapters,scorm-light` → 3 файла; golden на 1 деку | MCP `publish_pack`; HTTP `/publish/pack`; тест на zip-структуру |
| **transcript_edit** | `dup transcript edit --cut-fillers --cut-silence` → deck + report.json; golden на 1 аудио | MCP `transcript_edit`; HTTP `/transcript/edit`; тест на WER-метрику |
| **skill_install** | `dup skill install` → SKILL.md + mcp.json; идемпотентность | MCP `list_skills`; HTTP `/skills`; тест на schema |
| **scene_cache dirty-skip** | `build_deck --cache` дважды → 2-й быстрее ≥30%; `cache_stats` в отчёте | MCP `build_deck` возвращает `cache_stats`; HTTP `/build` с `cache=true`; тест на hit_ratio |

---

## 7. Без PASS/soak/mainnet

Все P0/P1 — **shippable локально и по сети**, без soak, без mainnet, без PASS-инвентаря. Vendor packs — evidence, не soak. Paid — не в этом апгрейде. HyperFrames / global camera / CapCut — non-goal, не предлагаем.

---

## 8. Top-10 «добавить» и «не трогать»

**Добавить (ordered):**
1. `dup explain` (P0)
2. `dup publish pack --format pdf,chapters,scorm-light` (P0)
3. `dup transcript edit --cut-fillers --cut-silence` (P0)
4. `dup skill install` (P0)
5. scene_cache → реальный Remotion dirty-skip (P0)
6. `dup vendor pack verify <vendor>` (P1)
7. `dup mcp score` (P1)
8. `dup preview --scene --at` (P1)
9. Corpus-гигиена: 5 тем + 3 lang (P1)
10. `deck.narrative` DAG (P2)

**Не трогать:**
1. HyperFrames / 2-й движок
2. Global `deck.camera` city FPV
3. CapCut clone
4. Unpaid Imagine без ask
5. Invent PASS/soak/mainnet
6. C2PA binary / Eleven Avatars / full SCORM (P3)
7. Descript-grade polish как цель (только метрики)
8. Vendor mid-frame без pack
9. Paid P1 cinema fidelity без ask+budget
10. Переизобретение уже сделанного (DX R1/R2/wiring)

---

## Ordered implementation list (что делать первым в коде сегодня)

1. **`dup explain`** — CLI + MCP tool + golden (3 кейса). Самый дешёвый, закрывает onboarding/CI-gap.
2. **`dup publish pack --format pdf,chapters,scorm-light`** — PDF из существующего рендера, chapters.md, scorm-light zip; MCP + golden.
3. **`dup transcript edit --cut-fillers --cut-silence`** — ASR→deck + report.json (WER, cut-accuracy, silence-ratio); MCP + golden.
4. **`dup skill install`** — генерация SKILL.md + mcp.json из capability_registry; MCP `list_skills`; тест идемпотентности.
5. **scene_cache dirty-skip** — включить реальный skip на уровне входов в `build_deck --cache`; метрика `cache_hit_ratio`; тест «2-й билд ≥30% быстрее».
6. **Corpus-гигиена** — `corpus_lint --strict` на 5 тем + 3 lang; миграция; тест на 0 warnings.
7. **`dup vendor pack verify`** — evidence.json контракт; фикстуры Kling/Luma/Veo; MCP + golden.
8. **`dup mcp score`** — JSON score + HTTP `/mcp/score`; тест на схему.
9. **`dup preview --scene --at`** — Remotion `renderStill` bounded; MCP `preview_scene` с budget-гардом.
10. **`deck.narrative` DAG** — schema + resolver + MCP `resolve_narrative` (P2, после P0/P1).

**Первый коммит сегодня:** `dup explain` + golden + mcp_contract update. Второй: `publish_pack` PDF/chapters/scorm-light. Третий: `transcript_edit`. Дальше — по списку.