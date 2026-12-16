# Qwen Max — general Presenter audit

**Runner: qwen4-max @ token-plan.ap-southeast-1.maas.aliyuncs.com**

Status: `ok`

Inventory: `version=0.1.50; ALLOWED_TYPES=30; themes=13; director_presets=7; decks_json=103; mood_packs=10 (action, city, comedy, dacha, drama, fantasy, horror, nature, retro, space); MCP profiles core≈18 / full=45 (per CHANGELOG 0.1.50); PyPI dup-presenter; Remotion-only; Media QA fail-closed; DX_SHIPPED_2026-12-16: schemas/deck.v1.schema.json; HELP_GALLERY+corpus_lint; qa.v1 reason_codes; render_lock; provenance_ledger; asset_catalog; mcp_contract+estimate_only+idempotency_key; readability_qa; nle_preview bounded (not CapCut); ASR CLI transcript_cut; golden_corpus; showcase animated_chart/before_after; tip commit on main CI green; non-goals: HyperFrames dual renderer, global deck.camera city FPV, CapCut clone, unpaid Imagine without ask, invent PASS/soak.`

---

# DUP Presenter — аудит round 2 (после DX ship 2026-12-16)

**Рамка.** Факты беру только с диска (0.1.50; 30 типов / 13 тем / 7 пресетов / 10 mood packs / ~103 деки; MCP 18|45; Remotion-only; Media QA fail-closed). Всё, что не подтверждено диском, помечаю как **условие проверки**, а не как установленный дефект. Вердиктов «PASS», заявлений о выдержке/прогоне и «готово» не даю. Приоритет оператора учтён: **платный generative path не тащу наверх**, кроме случаев с явным обоснованием.

---

## 1. Что зрело vs где потолок и расползание

**Зрело (не трогать как фундамент):**
- Конвейер `deck → TTS → Remotion → −16 LUFS → Media QA` с `ready=false` — это контракт, а не обещание качества. Он выдержан.
- Контрактный слой после 12-16: schema, reason_codes, provenance, asset_catalog, mcp_contract, estimate_only, idempotency_key. Скачок реальный: продукт стал **описуемым**.
- Честные границы: bounded nle_preview, C2PA sidecar-only, render_lock full-file-only. Это дисциплина, её нельзя размывать.

**Главный сдвиг узкого места после DX ship:** было «нет контрактов» → стало **«контракты описаны, но не исполняются машиной»** и **«валидность ≠ качество»**.

1. **Артефактный дрейф (новый риск, созданный самим DX ship).** Теперь 7+ производных источников правды: `deck.v1.schema`, `ALLOWED_TYPES`, HELP_GALLERY, corpus_lint, golden_corpus, asset_catalog, mcp_contract. Ничто не гарантирует, что enum в схеме = реестр типов = галерея = MCP-манифест. Это классическое расползание после «наведения порядка».
2. **Комбинаторика не покрыта и не измерена.** 30×13 = 390 пар «тип×тема», ×7 = 2 730, ×10 = 27 300. Корпус из 103 дек — это выборка, а не матрица; **процент покрытия нигде не заявлен**. Нет понятия «поддерживаемая комбинация» → неподдержанное рендерится «как получилось» вместо отказа.
3. **Стили разрешаются неявно.** deck / preset / mood_pack / theme — четыре слоя влияния. Порядок precedence и поведение при конфликте не зафиксированы как контракт → непредсказуемость при 10 паках × 7 пресетах.
4. **Fail-closed ловит невалидность, но не уродство.** Переполнение текста, tofu-глифы, обрезка в safe-area, клиппинг/тишина/дрейф таймлайна — это «валидно, но плохо». readability_qa закрыл часть; геометрия и аудио-целостность — открытый потолок.
5. **Стоимость итерации линейна длине деки.** render_lock full-file-only + инкремент не заявлен = каждая правка запятой стоит полного рендера. После DX ship это **главный тормоз DX**, и он решается на CPU.
6. **Идентичность «Presenter» недоработана.** Продукт выдаёт видео, но не выдаёт презентационные артефакты: таймированный скрипт, заметки, главы, субтитры, PDF-раздатка. Это дешёвый free/CPU дифференциатор, который никто не занял.
7. **Платный контур — не потолок, а отложенная ветка.** Vendor schema (Kling/Luma/Veo) из PLATFORM_GAP_AUDIT остаётся открытой; закрывать её покупками при текущем приоритете оператора — неверный ход..Free-часть: реестр возможностей + записанные фикстуры + сигнализация дрейфа. Это **не закрывает** vendor-gap, а делает его наблюдаемым.

---

## 2. Новые ставки

### P0 — доверие и управляемость расползания (всё free/CPU)

**P0-1. Единый реестр возможностей → генерация производных + drift-CI + `support_matrix`.**
Слой: код + docs. Одна таблица (типы/темы/пресеты/паки/аспекты) → из неё генерятся schema enums, HELP_GALLERY, MCP capabilities, docs-матрица. CI падает при расхождении. Матрица с тирами: `supported / best-effort / experimental / refused`.
*Fail-closed:* комбинация вне матрицы → `ready=false`, reason `unsupported_combination`. Не «отрендерили как-нибудь».
*Почему сейчас:* лечит и дрейф после DX ship, и комбинаторику одним движением.

**P0-2. Контракт разрешения стилей + артефакт `resolved_deck`.**
Слой: код. Явный precedence (deck > preset > mood_pack > theme — или как есть, но **зафиксировать**), правила слияния, `style_conflict` reason codes. `resolved_deck` пишется в provenance и входит в ключ render_lock.
*Fail-closed:* неразрешимый конфликт → отказ, а не молчаливый выбор.
*Побочный выигрыш:* воспроизводимость и объяснимость («почему этот шрифт/цвет»).

**P0-3. Измеренный `layout_qa` поверх readability_qa.**
Слой: код + ассеты (шрифты). Реальная геометрия из headless-прохода: overflow, clipping, выход за safe-area, покрытие глифов (кириллица/emoji/тире/кавычки), матрица аспектов.
*Условие проверки:* что именно уже меряет readability_qa. Если геометрию — расширять на glyph coverage и safe-area, не дублировать.
*Fail-closed:* `text_overflow`, `glyph_missing`, `safe_area_violation`.

**P0-4. `audio_qa` v2 — целостность, а не только громкость.**
Слой: код. True-peak ceiling, клиппинг, ведущая/хвостовая тишина, контракт дакинга музыки под голос, **дрейф план/факт по таймлайну** (сумма сцен vs фактическая длительность).
*Fail-closed:* `true_peak_over`, `silent_scene`, `timeline_drift`.
*Не трогать:* цель −16 LUFS. Добавляется измерение, не меняется норматив.

**P0-5. Исполняемый MCP-конформанс + жизненный цикл задачи.**
Слой: код + DX. `mcp_contract` был аудитом — превратить в **набор тестов, гоняемых в CI против живого сервера**: таксономия ошибок (маппинг qa reason_codes → MCP errors), `dry_run` для **всех** мутирующих инструментов (не только cinema_oneshot), progress/cancel/timeout, лимиты конкурентности, пагинация длинных ответов.
*Fail-closed:* расхождение контракта и поведения → красный CI, а не «в доке написано».

### P1 — скорость итерации, качество речи, гигиена

**P1-1. Schema evolution kit.** `dup migrate`, переговоры версии, политика неизвестных полей (fail-closed, не ignore), окно депрекации, CI обратной совместимости на всех 103 деках. Схема только что залита — ломать её дорого именно сейчас.

**P1-2. Content-addressed cache DAG + TTS-кэш + proxy-preview.**
`scene_hash` с ключом версий (рендерер, шрифты, тема, resolved_deck), кэш аудио по (нормализованный текст, голос, версия движка), низкоразрешающий proxy-проход **тем же Remotion**.
*Граница:* это фундамент, а **не заявление** «инкрементальный ререндер» (он не заявлен и заявлять его рано).
*Fail-closed:* любое несовпадение fingerprint → полный рендер. Кэш никогда не отдаёт «почти то же». Семантику render_lock не менять.
*Non-goal note:* второй рендерер для превью = **конфликт с HyperFrames dual renderer**. Proxy — тот же движок, другого качества.

**P1-3. Слой нормализации и произношения (ru).** Числа, даты, единицы, аббревиатуры, бренды («DUP»), топонимы. Лексикон как версионированный ассет, вход в ключ TTS-кэша. Дешевле любого paid-апгрейда и слышно сразу.

**P1-4. Пакет презентационного вывода.** Forced alignment → word-level timestamps → SRT/VTT (+ опциональный burn-in) + caption QA (символов/сек, длина строки, рассинхрон); таймированный скрипт/заметки спикера; главы; PDF/contact-sheet.
*Условие проверки:* есть ли уже word-level timestamps в ASR CLI (`transcript_cut` — не то же самое).

**P1-5. Гигиена конвейера.** SSRF-allowlist и caps (размер/время/редиректы) на remote assets, path traversal в архивах, инъекция аргументов ffmpeg, redaction-lint логов/provenance (ключи, токены, локальные пути), **атомарная публикация** (temp → manifest → rename) и fault-drills: 404 ассета, таймаут TTS, SIGKILL ffmpeg, переполнение диска → ожидаем `ready=false` + код + отсутствие публикуемого огрызка.
*Эскалация:* если проверка покажет, что частичный артефакт может утечь наружу — это P0.

**P1-6. Жизненный цикл ассетов.** Dedup по хэшу, license class, авто-кредиты из provenance_ledger, детектор гниения ссылок free archives, offline vendored pack с чексуммами. Asset_catalog сейчас — запись; нужен цикл.

**P1-7. Docs как исполняемый артефакт.** Все примеры из HELP_GALLERY/docs прогоняются в CI; `dup explain <reason_code>` с ремедиацией; матрица поддержки генерируется, а не пишется руками.

### P2 — по запросу/после P0-P1

- **P2-1. Visual regression** с перцептивным допуском и **ручным** утверждением базлайнов. Никакого автовердикта.
- **P2-2. Theme authoring kit + theme tokens lint + mood pack manifest schema.** Удешевляет сопровождение 13 тем и 10 паков, снижает расползание.
- **P2-3. Бюджет рендера:** concurrency/memory guard, OOM → fail-closed, калиброванная **оценка** времени (estimate с разбросом, не SLA).
- **P2-4. A11y/calm-вариант:** reduced-motion, клавиатурный плеер, опциональная аудио-дескрипция.
- **P2-5. Locale hardening ru/en:** форматы чисел/дат/плюрализация, RTL → явный отказ. **Не** «больше языков» (это P3 по заказу).
- **P2-6. OTIO/EDL export как handoff.** *Non-goal boundary:* экспорт таймлайна ≠ редактор; при трактовке как шаг к **CapCut clone — конфликт**, требуется явный заказ.
- **P2-7. Локальная телеметрия использования типов/тем** → кандидаты на депрекацию. Governance, не рост.

---

## 3. Не трогать + non-goals

| Что | Статус |
|---|---|
| HyperFrames / любой второй рендерер (SVG/canvas preview) | **non-goal conflict**; вместо — proxy tier в том же Remotion |
| Global `deck.camera`, city FPV | **non-goal**; per-scene motion budget допустим только если не мутирует в глобальную камеру |
| CapCut clone / расширение nle_preview в редактор | **non-goal**; bounded остаётся bounded |
| Imagine и любой paid без ask | **non-goal**; paid-контур в `estimate_only` |
| PASS / soak / «готово» без артефактов | не изобретать; формулировки только «заявлено / не заявлено / требует проверки» |
| C2PA embed | остаётся sidecar-only honesty (P3 по заказу) |
| −16 LUFS и семантика `ready=false` | норматив не менять, только дополнять измерениями |
| render_lock full-file replay | семантику не подменять кэшем молча |
| Числа ради чисел (новые типы/темы/паки/деки) | заморозить до появления матрицы покрытия |
| MCP full=45 | не расширять до конформанса |
| Vendor schema «закрыть покупкой» | не закрывать; free-обсервабилити (реестр + фикстуры + дрейф), gap остаётся открытым |
| Paid cinema P1 (mid-keyframes, multi-ref identity, FLF preference, cloud upscale) | отложено по приоритету оператора; возврат только с ask + бюджетом |
| Remotion-only, PyPI/Docker/GHCR | каналы работают, не переизобретать |

Отдельно: **«Descript-grade ASR polish» как цель — переформулировать.** «Полиш» неизмерим; заменить на caption QA метрики (CPS, длина строки, drift) и лексикон произношения. Иначе это бесконечная ставка без критерия завершения.

---

## 4. Разрез по слоям

| Слой | Делать | Не делать |
|---|---|---|
| **Код / фичи** | реестр+дрейф-CI, precedence/resolved_deck, layout_qa, audio_qa v2, конформанс, cache DAG, гигиена конвейера | второй рендерер, глобальная камера, расширение NLE, заявление инкремента до контракта инвалидации |
| **Ассеты** | лексикон произношения, покрытие глифов шрифтов, license class + кредиты, dedup, rot-detector, offline pack | наращивать mood packs/темы до матрицы; тянуть paid-медиа ради витрины |
| **Paid / cloud** | реестр возможностей вендоров + записанные фикстуры + сигнализация дрейфа; spend cap и reconcile как гигиена | закрывать vendor-gap покупками; mid-keyframes/multi-ref/upscale без заказа; любые вызовы без ask |
| **Docs / DX** | генерируемая матрица поддержки, исполняемые примеры, `dup explain`, migration guide, semver/deprecation policy | ручные таблицы, расходящиеся с кодом; обещания качества без измерений |

---

## 5. Итог

### Top-10 «стоит добавить»
1. **Единый реестр → генерация schema/gallery/MCP/docs + drift-CI + `support_matrix` с отказом на неподдержанных комбинациях** (P0)
2. **Контракт precedence стилей + артефакт `resolved_deck` в provenance и в ключе lock** (P0)
3. **Измеренный `layout_qa`: overflow / clipping / safe-area / покрытие глифов** (P0)
4. **`audio_qa` v2: true-peak, клиппинг, тишина, дакинг, дрейф таймлайна** (P0)
5. **Исполняемый MCP-конформанс + dry_run для всех мутирующих + progress/cancel/timeout** (P0)
6. **Schema evolution kit: migrate, unknown-field fail-closed, депрекация, CI на 103 деках** (P1)
7. **Cache DAG + TTS-кэш + proxy-preview тем же Remotion** (P1, фундамент; инкремент не заявлять)
8. **Нормализация и лексикон произношения ru** (P1)
9. **Гигиена конвейера: SSRF/injection/redaction + атомарная публикация + fault-drills** (P1, эскалация до P0 при утечке огрызка)
10. **Пакет презентационного вывода: субтитры + caption QA + скрипт/главы + PDF** (P1)

*Следующие два вне десятки:* asset lifecycle (dedup/license/кредиты/rot/offline) и исполняемые docs.

### Top-10 «не трогать»
1. HyperFrames и любой второй рендерер — **non-goal conflict**
2. Global `deck.camera` / city FPV — **non-goal**
3. CapCut clone и расширение bounded nle_preview — **non-goal**
4. Imagine / paid generative без ask
5. PASS / soak / «готово» без артефактов
6. C2PA embed — остаётся sidecar-only
7. −16 LUFS и семантика `ready=false`
8. render_lock full-file replay semantics
9. Рост чисел (типы/темы/паки/деки) до матрицы покрытия; MCP full=45 до конформанса
10. Paid cinema P1 и vendor-gap «через покупку» — отложено, gap честно остаётся открытым

**Одна фраза для решения:** после DX ship следующий рубль инженерного времени надо тратить не на новые типы и не на платные кадры, а на то, чтобы **существующие контракты исполнялись машиной и покрывали комбинаторику** — и чтобы правка одной сцены перестала стоить полного рендера.