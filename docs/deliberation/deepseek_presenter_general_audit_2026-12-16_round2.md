# DeepSeek — general Presenter audit

**Runner: deepseek-chat @ api.deepseek.com**

Status: `ok`

Inventory: `version=0.1.50; ALLOWED_TYPES=30; themes=13; director_presets=7; decks_json=103; mood_packs=10 (action, city, comedy, dacha, drama, fantasy, horror, nature, retro, space); MCP profiles core≈18 / full=45 (per CHANGELOG 0.1.50); PyPI dup-presenter; Remotion-only; Media QA fail-closed; DX_SHIPPED_2026-12-16: schemas/deck.v1.schema.json; HELP_GALLERY+corpus_lint; qa.v1 reason_codes; render_lock; provenance_ledger; asset_catalog; mcp_contract+estimate_only+idempotency_key; readability_qa; nle_preview bounded (not CapCut); ASR CLI transcript_cut; golden_corpus; showcase animated_chart/before_after; tip commit on main CI green; non-goals: HyperFrames dual renderer, global deck.camera city FPV, CapCut clone, unpaid Imagine without ask, invent PASS/soak.`

---

# Аудит DUP Presenter 0.1.50 — round 2 (после DX ship 2026-12-16)

## 1. Что уже зрело vs где потолок / расползание

**Зрело (не трогать как «надо добавить»):**
- Ядро пайплайна: declarative deck → TTS → Remotion → −16 LUFS → Media QA fail-closed. Это закрытый контур, менять нечего.
- Контентная база: 30 типов, 13 тем, 7 пресетов, 10 mood-паков, ~103 деки. Покрытие достаточное для «презентация за 5 минут».
- DX-слой после 2026-12-16: JSON Schema, HELP_GALLERY+corpus_lint, reason_codes, render_lock, provenance_ledger, asset_catalog, mcp_contract, readability_qa, bounded nle_preview, ASR CLI, golden_corpus. Это уже «взрослый» DX — новые ставки тут дадут маргинальный выигрыш.
- Дистрибуция: Console/Docker/GHCR/PyPI — закрыто.
- Честность: C2PA sidecar-only, estimate_only, idempotency_key — правильно, не расширять.

**Потолок / расползание (где реально болит):**
- **Paid cinema path** — застыл на «есть пакеты, нет soak». Kling mid/native-audio, Luma mid, Veo last-frame — это не «фича», это vendor-лотерея. Оператор сказал: платное не приоритет. Значит — **заморозить как есть**, не наращивать.
- **ASR** — CLI есть, но Descript-grade polish нет. Это CPU/free — сюда можно.
- **Incremental scene re-render** — не заявлено, но именно это отделяет «игрушку» от «инструмента» для 103 дек. CPU/free.
- **Gallery thumbs** — light vs cosmos визуально неразличимы в галерее. Мелочь, но бьёт по первому впечатлению.
- **MCP 18|45** — 45 профилей это расползание контракта; аудит mcp_contract уже был, дальше расширять не надо.
- **NLE preview** — bounded, честно не CapCut. Не пытаться догонять.

## 2. Top «стоит добавить» — новые ставки (не дублируют DX_SHIPPED)

### P0 (free/CPU, высокая отдача)
1. **Incremental scene re-render** — кэш по scene-hash (deck.v1 + theme + mood + assets), пересборка только изменённых сцен. Прямо просится после render_lock (full-file replay) — render_lock даёт детерминизм, инкремент даёт скорость. Без этого 103 деки — боль.
2. **Gallery thumbnails: light vs cosmos differentiation** — превью-рендер первой сцены с реальной темой/мудом, а не заглушка. Дёшево, чинит первое впечатление.
3. **ASR polish (Descript-grade, CPU)** — пунктуация, speaker diarization-lite, word-level timestamps в transcript_cut. Free, закрывает P2 residual.

### P1 (free/CPU, средняя отдача)
4. **Deck diff / migration tool** — `deck.v1` schema есть, но нет `dup deck diff a.json b.json` и `dup deck migrate`. Нужно для 103 дек и для пользователей.
5. **Scene-level QA report** — readability_qa есть, но агрегация по сценам с указанием «какая сцена, какой reason_code» в одном JSON. DX-улучшение, не фича.
6. **Mood pack lint** — 10 mood-паков, но нет проверки «mood pack X совместим с theme Y». corpus_lint покрывает деки, не паки.
7. **Deterministic TTS cache** — по (text, voice, speed) хэш → аудио. Ускоряет итерации, free.

### P2 (free/CPU, низкая отдача / nice-to-have)
8. **`dup deck stats`** — распределение типов/тем по корпусу, для курации 103 дек.
9. **Theme contrast audit** — автоматическая проверка контраста текста на фоне для всех 13 тем (расширение readability_qa на уровне темы, не деки).
10. **Docs: «cookbook» из golden_corpus** — 10-15 рецептов «хочу X → вот deck.v1». Docs/DX, не код.

### Явно НЕ добавлять в этом раунде
- Paid cinema расширения (Kling/Luma/Veo mid, multi-ref, FLF preference, cloud upscale) — оператор сказал «не приоритет», vendor-лотерея, soak всё равно не будет.
- C2PA embed, Eleven Avatars, SCORM, more langs — P3, только по заказу.
- HyperFrames dual renderer, global deck.camera, CapCut clone — non-goal conflict, не трогать.

## 3. «Не трогать» + non-goals

**Не трогать:**
- Paid cinema path (заморозить на текущем состоянии пакетов; estimate_only + idempotency_key уже есть).
- MCP профили (18|45 — не расширять, контракт аудирован).
- NLE preview (bounded — честно, не догонять CapCut).
- C2PA (sidecar-only — честно, embed не делать без заказа).
- Render_lock семантику (full-file replay — не ломать инкрементом; инкремент должен быть **над** render_lock, не вместо).
- 30 типов / 13 тем / 10 mood-паков — не раздувать, курация важнее количества.

**Non-goals (подтвердить):**
- HyperFrames dual renderer — non-goal.
- Global `deck.camera` city FPV — non-goal.
- CapCut clone — non-goal.
- Unpaid Imagine без ask — non-goal.
- Invent PASS/soak — запрещено.
- Mainnet — вне скоупа.

## 4. Слои

| Слой | Статус | Что делать |
|---|---|---|
| **Код/фичи** | Зрело в ядре, дыры в инкременте и ASR | P0: incremental re-render, ASR polish. P1: deck diff/migrate, scene QA report, mood lint, TTS cache |
| **Ассеты** | 103 деки, 10 mood, 13 тем — достаточно | Только курация (stats, cookbook), не раздувать |
| **Paid/cloud** | Заморожено по решению оператора | Не трогать; soak не обещать |
| **Docs/DX** | DX ship закрыл базу | P1: deck diff/migrate docs; P2: cookbook из golden_corpus; gallery thumbs (визуальный DX) |

## 5. Честность

- PASS/soak не заявляю: incremental re-render и ASR polish — это CPU/free, проверяемо локально, но soak не проводился.
- Paid cinema — статус «пакеты есть, soak нет» сохраняется, не маскировать.
- HyperFrames / global camera / CapCut clone — только как non-goal conflict, не предлагаю.

## 6. Итог

### Top-10 «стоит добавить»
1. **Incremental scene re-render** (кэш по scene-hash, поверх render_lock) — P0, free/CPU.
2. **Gallery thumbs: light vs cosmos differentiation** — P0, free/CPU.
3. **ASR polish (Descript-grade, CPU)** — P0, free/CPU.
4. **`dup deck diff` + `dup deck migrate`** — P1, free/CPU.
5. **Scene-level QA report (агрегация readability_qa по сценам)** — P1, free/CPU.
6. **Mood pack lint (совместимость mood × theme)** — P1, free/CPU.
7. **Deterministic TTS cache** — P1, free/CPU.
8. **`dup deck stats`** — P2, free/CPU.
9. **Theme contrast audit (13 тем)** — P2, free/CPU.
10. **Cookbook из golden_corpus (10-15 рецептов)** — P2, docs/DX.

### Top-10 «не трогать»
1. Paid cinema расширения (Kling/Luma/Veo mid, multi-ref, FLF, cloud upscale) — заморожено оператором.
2. MCP профили 18|45 — не расширять.
3. NLE preview — bounded, не догонять CapCut.
4. C2PA embed — sidecar-only, честно.
5. Render_lock семантику — не ломать.
6. 30 типов / 13 тем / 10 mood — не раздувать.
7. HyperFrames dual renderer — non-goal.
8. Global `deck.camera` city FPV — non-goal.
9. CapCut clone — non-goal.
10. Unpaid Imagine без ask / invent PASS/soak / mainnet — запрещено.