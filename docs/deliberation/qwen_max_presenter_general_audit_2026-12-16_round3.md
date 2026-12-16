# Qwen Max — general Presenter audit round 3

**Runner: qwen4-max @ token-plan.ap-southeast-1.maas.aliyuncs.com**

Status: `ok`

Inventory: `version=0.1.50; ALLOWED_TYPES=30; themes=13; director_presets=7; decks_json=103; mood_packs=10 (action, city, comedy, dacha, drama, fantasy, horror, nature, retro, space); registry=types=30 themes=13 moods=10; MCP profiles core≈18 / full=45 (per CHANGELOG 0.1.50); PyPI dup-presenter; Remotion-only; Media QA fail-closed; DX_R1_2026-12-16: schema/gallery/corpus_lint/qa.reason_codes/render_lock/provenance/asset_catalog/mcp_contract/readability/nle_preview/ASR/golden; DX_R2_contracts: capability_registry+drift, style_resolve/resolved_deck, scene_cache fingerprint (NOT Remotion skip), gallery thumbs, layout_qa, audio_qa_v2, deck_diff/migrate, mood_lint, pronunciation_lexicon_ru, present_pack, cookbook/deck_stats, apply_brand_kit dry_run; DX_WIRING: layout_qa→deck_doctor, lexicon→ru_speech, style_fp→build_deck lock, MCP dry_run render_deck+provenance, skeleton budget+estimate_only, mcp_contract soft=0; tip NOT necessarily pushed — WIP on disk; non-goals: HyperFrames dual renderer, global deck.camera city FPV, CapCut clone, unpaid Imagine without ask, invent PASS/soak.`

---

# Аудит DUP Presenter 0.1.50 — round 3 (fail-closed, local+network only)

**Вердикт в одну строку:** после wiring wave у вас *контракты обогнали исполнение* — следующий прирост ценности даёт не новый контракт, а **замыкание петель**: `fingerprint→реальный skip`, `QA→автофикс`, `ASR→EDL`, `pack→PDF/publish`, `render→job`. Всё ниже — реализуемо на текущем стеке (Remotion + Chromium + ffmpeg + Python/MCP), без вендорских покупок и без второго движка.

---

## 1. Зрелость vs потолок после wiring wave

| Слой | Состояние на диске | Потолок / что упирается |
|---|---|---|
| Контракты | schema, capability_registry+drift, mcp_contract soft=0, resolved_deck, provenance, render_lock | Практически насыщен. Новые контракты дают ≈0 пользовательской ценности |
| Детерминизм | style_fp→build_deck lock, golden, scene_cache **fingerprint plan** | **Ключевой разрыв:** fingerprint считается, но Remotion всё равно рендерит всё. Латентность = главный барьер и для CLI, и для агента |
| Качество | Media QA fail-closed, layout_qa→doctor, audio_qa_v2, readability, mood_lint, readability | QA **детектит**, но не **чинит**. Пользователь получает `ready=false` + код, а не патч |
| Речь | TTS, −16 LUFS, RU lexicon→ru_speech, ASR CLI, subsequence | Нет редактирования по транскрипту с измеримыми метриками (единственный честный ответ Descript) |
| Артефакты | present_pack, thumbs, bounded nle_preview, publish_pack partial | Нет PDF, нет chapters/SRT/VTT, нет NLE-обмена (OTIO) — «видео есть, пакета нет» |
| Сеть | MCP 18\|45, dry_run render_deck/provenance/brand_kit, Console/Docker/GHCR/PyPI | Синхронная модель длинного рендера: таймауты MCP/HTTP, нет job/cancel/progress/idempotency — агент ломается именно тут |
| Корпус | 103 decks, 30 types, 13 themes, 7 presets, 10 moods | 5 тем не покрыты ни одним деком (8/13), 3 дека без `lang` → тихая деградация TTS/lexicon/readability |
| Доверие | budget/egress, paid gated ask | Нет **доказательства** offline: «local path» заявлен, но не проверен тестом на запрет сокетов |

**Потолок сейчас:** не «мало фич», а (a) время итерации, (b) отсутствие ремонтных петель, (c) хрупкая длинная операция по сети, (d) нехватка конечных артефактов публикации.

---

## 2. Competitive gaps → реализуемая ставка Presenter

| Peer / кластер | Честный gap у Presenter | Feasible bet (local + network) |
|---|---|---|
| **Remotion Studio** (dev-loop, scrub, hot reload) | Нет быстрого цикла правка→просмотр; каждый прогон = полный рендер | **Proxy tier + per-scene dirty-skip** (P0-1). Local: `--proxy` рендер за секунды; Network: MCP `render_status` + Console SSE-прогресс, покадровый scrub по thumbs |
| **HyperFrames** | Второй движок — **non-goal**, не закрываем | Не клонировать. Вместо движка — `motion_budget_lint` на существующих 7 presets (детерминизм движения), без global camera |
| **Manim-like narrative** | Нет объясняющих сцен: формулы, диаграммы, графы, код | **Offline KaTeX/Mermaid/SVG → asset_catalog** как новые types `formula`/`diagram` (P1). Chromium уже в стеке. Network: MCP ingest ассета + provenance-хэш |
| **Cursor/Claude skills, Video-as-Code agents, Glama MCP** | Агент не знает «как правильно вызывать»: нет outputSchema/примеров/аннотаций, нет job-модели | **MCP job model + tool annotations + `dup skill` recipe pack** (P0-2, P1). Network: агент делает dry_run→job→status→cancel без таймаута |
| **Descript** (edit-from-transcript) | ASR есть, редактирования по слову нет; «polish» неизмерим | **Word-level EDL + метрики** (P1): coverage %, dropped_words, silence_removed_s, A/V drift p95 ms. Никаких субъективных обещаний |
| **Runway / Kling / Luma / Veo** | Vendor schema labs не закрыты; native-audio/mid-frame без pack недоступны | **Replay-cassettes + capability drift**离线 (P1), live только `--ask` + budget + egress allowlist. Mid-frame без pack — не предлагать |
| **HeyGen / Synthesia** | Turnkey-аватар и lip-sync fidelity | Stage VRM default + BYO pack; добавить **измеримый sync-offset** (ASR alignment vs viseme timeline) как QA-метрику, не как «качество аватара». Eleven Avatars — P3 по заказу |
| **YouTube / LMS** | Нет chapters, субтитров, PDF-раздатки | **publish_pack: chapters.txt + desc.md + SRT/VTT + thumb** и **present_pack PDF** (P0-6/7). SCORM-lite — P2, full SCORM — только по заказу |
| **DevEx (drift CI, explain/migrate, cookbook)** | `dup explain` отсутствует; reason_code не ведёт к фиксу | **explain-реестр с coverage-гейтом** (P0-3) + `doctor --fix` (P1) |
| **CapCut** | Таймлайн-редактор — **non-goal** | Не клонировать; скорость закрывается proxy tier, обмен — OTIO |

---

## 3. Новые ставки P0 / P1 / P2 (только то, чего нет на диске)

### P0 — делать сейчас

**P0-1. scene_cache → реальный dirty-skip + proxy tier** *(residual, явно не сделано)*
- Fingerprint сцены = hash(type+props+resolved_style+style_fp+asset_hashes+voice/TTS params+lexicon_version+remotion_version+renderer_cfg). Неизвестый компонент → **полный рендер** (fail-closed).
- Рендер только грязных сцен + «грязного соседа» при cross-scene переходе; concat demuxer; глобальная музыка/ducking — **после** склейки.
- Cross-scene transitions/global camera → инкремент **отключается**, reason_code `cache.incremental_unsafe`.
- Proxy tier: тот же fingerprint, отдельный namespace (`proxy` ≠ `final`), низкое разрешение/fps, никогда не помечается `ready=true` для финала.
- **Done:** тест «второй прогон меняет 1 сцену → `scenes_rendered=1`»; покадровый hash финала совпадает с полным рендером на фикстуре; CLI `dup render --incremental --proxy`; MCP `render_deck(incremental=true)` → `scenes_rendered/scenes_reused/cache_hit_ratio` в provenance.

**P0-2. Job-модель длинного рендера (MCP + HTTP)**
- `render_deck` → `job_id` (async), `render_status`, `render_cancel`, `idempotency_key`, прогресс по сценам, SSE в Console.
- Cancel/timeout → артефакт **не** `ready=true`, `render_lock` освобождается, reason_code `job.cancelled` / `job.timeout`.
- **Done:** контракт-тест жизненного цикла (start→status→cancel→status), повтор с тем же idempotency_key не запускает второй рендер, `mcp_contract soft=0` сохраняется.

**P0-3. `dup explain` + coverage-гейт reason_codes** *(residual)*
- Реестр: `code → причина → как чинить (конкретная команда) → doc anchor → related capability`.
- Гейт: каждый код из registry/QA/budget/egress/drift имеет запись; нет записи → corpus_lint падает.
- **Done:** `dup explain <code>` (text+`--json`), `dup doctor --explain`, MCP `explain(code)` байт-в-байт равен CLI JSON.

**P0-4. Гигиена корпуса: `lang` у 3 деков + покрытие 13/13 тем** *(residual)*
- Правила `deck.lang_required`, `theme_coverage_min=1`; для 5 неиспользованных тем — **добавить эталонные деки**, а не удалять темы.
- **Done:** corpus_lint зелёный по новым правилам; MCP `gallery(theme=X)` непуст для всех 13; `deck_stats` показывает 13/13 и 0 без lang.

**P0-5. Доказуемый offline (`--offline` + socket-guard)**
- Флаг жёстко запрещает egress; попытка → fail-closed `egress.blocked_offline`.
- Тест: блокировка сокетов на уровне процесса, полный локальный рендер фикстуры проходит.
- **Done:** `dup render --offline` на fixture deck; pytest `test_offline_no_sockets`; MCP `render_deck(offline=true)` dry_run возвращает `network_calls_planned=0`.

**P0-6. PDF в present_pack** *(residual)*
- Печатный HTML-вид (кадр сцены + заголовок + опц. заметки) → PDF через уже имеющийся headless Chromium. Фиксированные метаданные (без даты) → детерминизм.
- Нет thumbs/кадров → fail-closed `present.pdf_frames_missing`.
- **Done:** `dup present --pdf`; тест: страниц = число сцен, извлечённый текст содержит все заголовки, повторный прогон → идентичный hash; MCP `present_pack(format=pdf, dry_run=true)` → `pages`, `bytes_estimate`.

**P0-7. publish_pack: YouTube chapters + SRT/VTT + description**
- Chapters из границ сцен с валидацией правил YouTube (первая `00:00`, ≥3 глав, минимальная длина); субтитры из TTS-таймингов (ASR — для верификации выравнивания).
- Нарушение правил → не «чинить молча», а `publish.chapters_invalid` + предложение склейки коротких сцен.
- **Done:** `dup publish --youtube`; тест-валидатор правил; MCP `publish_pack(target=youtube, dry_run=true)` → список глав + флаги валидности.

### P1 — сразу после P0

| Ставка | Суть | Done (тест/CLI/MCP) |
|---|---|---|
| **P1-1 `doctor --fix`** | Ограниченный автофикс layout/readability: шаг кегля, split текста/сцены, перенос акцента; только разрешённые мутации, превью через deck_diff, идемпотентность | Fixture с overflow → fix → layout_qa чист; второй fix = пустой diff; MCP `deck_doctor(fix=true, dry_run=true)` → патч |
| **P1-2 Transcript EDL** | Word-level тайминги → EDL JSON → trim/silence/filler; метрики coverage/dropped_words/drift; fail-closed при потере слов вне тишины | `dup transcript edit --edl out.json`; тест на фикстуре с известными filler; MCP `transcript_edit(dry_run=true)` → план склеек + метрики |
| **P1-3 OTIO export** | Открытый обмен с NLE без CapCut-клона; клипы=сцены, маркеры=главы | `dup export --otio`; round-trip read + schema-валидация; MCP `export(format=otio)` |
| **P1-4 Vendor replay harness** | Kling/Luma/Veo: schema + кассеты фикстур, drift против capability_registry; live только `--ask`+budget+egress | `dup vendor lab --replay`; drift-тест; live-тест помечен как gated и не запускается по умолчанию |
| **P1-5 Cost ledger: estimate→actual** | Фактический расход в provenance, дрейф оценки, жёсткий cap → fail-closed | Ledger-тест; MCP `render_deck` → `cost_actual` vs `cost_estimate` |
| **P1-6 MCP discoverability** | outputSchema + ≥1 пример на инструмент, annotations (readOnly/destructive/idempotent), server card | Контракт-тест «нет инструмента без schema/example»; `dup mcp manifest` |
| **P1-7 `dup skill` recipe pack** | Экспорт рецептов (schema + few-shot деки + последовательности вызовов) для агентов; валидация последовательностей против registry | `dup skill --agent claude`; тест «каждый вызов рецепта существует в registry» |
| **P1-8 contrast_qa + audio repair** | Контраст текста ≥4.5 в темах; ducking/true-peak ≤ −1 dBTP/trim как **ремонт**, не детект | Метрики до/после на фикстуре; `dup audio fix` |
| **P1-9 diagram/formula types** | KaTeX/Mermaid/SVG offline → asset_catalog + provenance | Golden-кадр + hash ассета; MCP ingest |

### P2 — по запросу/после P1
- SCORM-**lite** манифест (full SCORM — только по заказу), quiz-lite из deck meta.
- Индекс корпуса/кукбук-навигация по 103 декам (поиск по type/theme/mood) как MCP resource.
- Sync-offset метрика для Stage VRM (измеримо, без обещаний «как HeyGen»).
- Thumbnail-выбор по layout_qa score (A/B детерминированный).
- Расширение лексикона за пределы RU (только с корпусом произношений, иначе — не заявлять).

---

## 4. «Не трогать» + non-goals

**Не трогать (зрелое, регрессоопасное):** Media QA fail-closed и `ready=false`; −16 LUFS цепочку; render_lock; style_fp→build_deck; provenance; mcp_contract soft=0; schema/capability drift CI; golden; corpus_lint; readability; bounded nle_preview; RU lexicon wiring; dry_run-семантику; budget/egress gating; Remotion-only рендер-путь.

**Non-goals (конфликт при попытке):** HyperFrames/второй движок; global `deck.camera` city FPV; CapCut-клон таймлайна; Imagine без ask; выдуманные PASS/soak/mainnet; vendor mid-frame/native-audio **без evidence pack**; full SCORM / C2PA binary / Eleven Avatars — только по заказу (P3); «Descript-grade polish» как заявление — только числа.

---

## 5. Слои

- **Код/фичи:** dirty-skip + proxy (P0-1), job-модель (P0-2), explain-реестр (P0-3), offline-guard (P0-5), doctor--fix, EDL, OTIO.
- **Ассеты:** 5 эталонных деков для непокрытых тем, `lang` у 3 деков, PDF-шаблон печати, SRT/VTT-профили, offline KaTeX/Mermaid вендоринг с hash в asset_catalog, кассеты vendor-фикстур.
- **Paid/cloud:** только `--ask` + budget + egress allowlist; replay-кассеты делают адаптеры тестируемыми без оплаты; ledger estimate→actual; Kling mid/native-audio — **не заявлять** до pack.
- **Docs/DX:** `dup explain` как единая точка «код→фикс», cookbook-рецепты на каждую P0, migration-заметки deck_diff/migrate, «offline proof» страница с командой воспроизведения.
- **Network/MCP/CI:** job/status/cancel + SSE, outputSchema/annotations/примеры, `dup skill`, CI-гейты: reason_code coverage, theme coverage 13/13, lang_required, offline-socket-test, cache-equivalence hash-test, MCP job-lifecycle contract.

---

## 6. P0: как проверить локально и по сети

> Имена CLI/эндпоинтов ниже — предлагаемые; сверить с фактическим argparse/роутером перед реализацией.

**P0-1 dirty-skip / proxy**
- Local: `dup render demo.json --out a.mp4` → правка одной сцены → `dup render demo.json --incremental --out b.mp4`; лог `scenes_rendered=1, scenes_reused=N-1`; `ffmpeg`-покадровый hash b == hash полного рендера изменённого дека. Прокси: `dup render --proxy` → отдельный namespace, финальный `ready` не выставляется.
- Network: MCP `render_deck{deck, incremental:true, dry_run:true}` → план reuse; затем реальный job → `render_status` показывает per-scene hit/miss; HTTP `GET /api/render/{job}/scenes` → badges cache.

**P0-2 job-модель**
- Local: `dup render --async` → `dup job status <id>` → `dup job cancel <id>`; каталог артефактов не содержит `ready=true`, lock снят.
- Network: MCP `render_deck`→`job_id`; `render_status(job_id)`; `render_cancel(job_id)`; повтор `render_deck` с тем же `idempotency_key` → тот же `job_id`. HTTP `GET /api/jobs/{id}/events` (SSE) отдаёт прогресс по сценам.

**P0-3 explain**
- Local: `dup explain layout.overflow --json`; тест обходит реестр кодов и требует запись для каждого.
- Network: MCP `explain{code:"layout.overflow"}` == CLI JSON (контракт-тест); Console показывает «как чинить» рядом с `ready=false`.

**P0-4 корпус**
- Local: `dup corpus-lint --strict` → 0 нарушений `lang_required`, `theme_coverage`; `dup deck-stats` → 13/13.
- Network: MCP `gallery{theme}` для всех 13 → непусто; `capability_registry` репортит покрытие тем.

**P0-5 offline**
- Local: `dup render demo.json --offline` (fixture) проходит; pytest с блокировкой сокетов — проходит; попытка paid-типа → `egress.blocked_offline`, `ready=false`.
- Network: MCP `render_deck{offline:true, dry_run:true}` → `network_calls_planned=0`; при offline+paid → отказ с reason_code, а не тихий fallback.

**P0-6 PDF**
- Local: `dup present demo.json --pdf` → `pdfinfo` страниц = число сцен; `pdftotext` содержит заголовки; повтор → идентичный hash.
- Network: MCP `present_pack{format:"pdf", dry_run:true}` → `pages/bytes_estimate`; реальный вызов → ссылка на артефакт + provenance-hash.

**P0-7 publish**
- Local: `dup publish demo.json --youtube` → chapters/desc/SRT; валидатор правил YouTube; SRT-тайминги монотонны, без наложений.
- Network: MCP `publish_pack{target:"youtube", dry_run:true}` → главы + `valid:true/false` + reason_code при нарушении.

---

## 7. Честность формулировок

Ничего из перечисленного не является заявлением о готовности релиза, стабильности под нагрузкой или «прохождении» — только проверяемые команды, тесты и контракты. Субъективное («polish», «fidelity», «как у Synthesia») не заявляется: вместо этого coverage %, dropped_words, drift p95 ms, LUFS/dBTP, contrast ratio, cache_hit_ratio, estimate→actual drift. Инкрементальный рендер **не** заявляется как «Remotion skip» до прохождения hash-equivalence теста; при небезопасных переходах — полный рендер.

---

## 8. Top-10 «добавить» / Top-10 «не трогать»

**Добавить (по приоритету):**
1. scene_cache → реальный dirty-skip (+ безопасный fallback)
2. Proxy tier + per-scene прогресс
3. MCP/HTTP job-модель: async/status/cancel/idempotency
4. `dup explain` + coverage-гейт reason_codes
5. `--offline` + socket-guard тест (доказуемый local path)
6. PDF в present_pack
7. publish_pack: chapters + SRT/VTT + description
8. Корпус: `lang` у 3 деков + 13/13 покрытие тем
9. `doctor --fix` (ограниченный, идемпотентный, через deck_diff)
10. Transcript EDL с метриками + OTIO export (следующим шагом)

**Не трогать:**
1. Media QA fail-closed / `ready=false`
2. −16 LUFS цепочка
3. render_lock
4. style_fp → build_deck lock
5. provenance
6. mcp_contract soft=0
7. schema/capability drift CI + golden
8. Remotion-only (HyperFrames — non-goal)
9. budget/egress + paid только с ask
10. global camera / CapCut-таймлайн / vendor mid-frame без pack — не открывать

---

## Ordered implementation list (что делать в коде сегодня)

1. **Корпус-инварианты:** `deck.lang_required` + `theme_coverage_min` в corpus_lint; проставить `lang` 3 декам; добавить 5 эталонных деков (по одному на непокрытую тему). Гейт в CI. *Разблокирует gallery/stats/темы.*
2. **explain-реестр:** файл `reason_codes.explain.json` + `dup explain` (text/`--json`) + тест покрытия всех кодов; MCP-инструмент `explain` = тот же payload.
3. **offline-guard:** флаг `--offline`, единая точка egress-политики, reason_code `egress.blocked_offline`, pytest с блокировкой сокетов на fixture-рендере.
4. **MCP tool hygiene (дешёвый слой перед job):** outputSchema + ≥1 пример + annotations на все 18|45; контракт-тест «нет инструмента без schema/example».
5. **Job-модель:** таблица джобов поверх render_lock, `render_deck(async)`→`job_id`, `render_status`, `render_cancel`, idempotency_key; SSE в Console; тест lifecycle + cancel не оставляет `ready=true`.
6. **Fingerprint v1 (полный):** включить remotion_version, renderer_cfg, asset hashes, voice/TTS params, lexicon_version, resolved_style/style_fp. Неизвестный компонент → полный рендер.
7. **Dirty-skip:** per-scene сегменты → concat demuxer → глобальное аудио после склейки; правило «грязного соседа»; `cache.incremental_unsafe` для cross-scene переходов. **Гейт: hash-equivalence с полным рендером на 2–3 фикстурах.**
8. **Proxy tier:** отдельный namespace, низкие res/fps, запрет финального `ready`; per-scene прогресс в `render_status`.
9. **PDF:** печатный HTML + headless Chromium, фиксированные метаданные; тест страниц/текста/hash; MCP dry_run `pages/bytes_estimate`.
10. **publish_pack:** chapters-валидатор YouTube + SRT/VTT из TTS-таймингов + desc/thumb; reason_code при невалидных главах.
11. **`doctor --fix`:** whitelist мутаций, превью через deck_diff, идемпотентность; fixture overflow→clean.
12. **Transcript EDL:** word-level тайминги → EDL → trim/silence/filler + метрики; fail-closed при потере слов.
13. **OTIO export:** клипы=сцены, маркеры=главы; round-trip тест.
14. **Vendor replay harness:** schema + кассеты Kling/Luma/Veo, drift против capability_registry; live-путь под `--ask`+budget, по умолчанию выключен.
15. **`dup skill` recipe pack:** рецепты валидируются против capability_registry; экспорт для агентов + MCP resource.

Шаги 1–5 — малые и независимые, дают немедленный DX/сеть-эффект; 6–8 — главный перф-рычаг и требуют hash-гейта перед любым заявлением об инкрементальности; 9–15 — расширяют конечные артефакты и агентную эргономику без выхода за non-goals.