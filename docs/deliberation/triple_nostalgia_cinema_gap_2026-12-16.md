# Triple deliberation — nostalgia courtyard cinema gap (2026-12-16)

- DeepSeek: `ok` · Runner: deepseek-chat @ api.deepseek.com
- Qwen Max: `ok` · Runner: qwen4-max @ token-plan.ap-southeast-1.maas.aliyuncs.com
- Principal: Composer synthesis after real model outputs on disk

Full replies:
- [`deepseek_nostalgia_cinema_gap_2026-12-16.md`](deepseek_nostalgia_cinema_gap_2026-12-16.md)
- [`qwen_max_nostalgia_cinema_gap_2026-12-16.md`](qwen_max_nostalgia_cinema_gap_2026-12-16.md)

## Principal synthesis (intersection)

Оба раннера сходятся: целевое «мини-кино двора с людьми» **не закрывается** текущим Remotion-слайдшоу / Commons+Ken Burns. Разрыв не в «ещё одной теме», а в **continuity персонажей + непрерывный игровой кадр + плёночный грейд как стадия**.

### Чего не хватает (сводка A/B/C/D)

**A — продукт/код (без новых slide types)**
1. Shot-list / continuity-метаданные поверх `cinema_clip` (`character_ref`, `location_ref`, `reference_frame_id`) + QA-отказ при ложном клейме идентичности.
2. Плёночный **post-grade** (LUT/зерно/halation) как стадия рендера — отдельно от theme `paper_warm`.
3. Жёсткая 9:16 crop/resolution policy (fail-closed).
4. Кино-гейты Media QA (min-motion, frozen, provenance/credits).
5. Режиссёр: бриф → shot list с длительностями от VO.
6. `--budget=0` / free-first router (не уходить в paid молча).

**B — ассеты/контент**
1. Утверждённый сценарий + **reference board** «наш двор» до финального рендера.
2. Character bible / reference sheets (иначе ни free, ни paid не дадут одного человека в 3 шотах).
3. Плейты конкретного двора (панелька/качели/школа) — сток разрознен.
4. CC0/field ambience двора + лицензированный bed (сверх текущего atlasaudio).
5. Нет courtyard GLB → любой city-FPV остаётся non-goal.

**C — paid/cloud (только с APPROVE)**
1. Generative video / i2v через `cinema_oneshot` — единственный реалистичный путь к людям + motion.
2. Edge egress для нормального RU male VO (offline Silero — честный компромисс, не broadcast-клейм).
3. Pexels/Pixabay keys (опционально, видео-сток ближе к take, но не «наш двор»).
4. Imagine — только явное «жги Imagine».

**D — остаётся отказанным**
HyperFrames · global `deck.camera` · выдуманные slide types · VRM как «дети во дворе» · Ken Burns как «непрерывное кино» · unpaid Imagine · PASS/soak.

### Поправки principal к моделям (факты с диска)
- **Ducking:** в Presenter уже есть `music.duck_db` + master loudnorm; Qwen/DeepSeek частично недооценили. Не хватает скорее **per-stem QA** и богатой ambience-библиотеки двора, не «duck с нуля».
- **Karaoke:** word-level путь есть (Edge word events / ASR; Silero → estimated). Не хватает **fail-closed контракта** («нет word timings → не клеймить karaoke») и оффлайн forced-align как продукта.
- **Grade:** `cinema.grade: cinema_warm` на клипах уже есть; модели правы, что это **не** полноценный film-look pipeline (LUT/зерно/halation как стадия).

### Минимальный честный путь (согласие обоих)
1. **Tier 0:** сценарий + reference board + 5s look-test (animatic, «не финал») — иначе третий отказ.
2. **Tier 1 free:** оживлённые плейты / без клейма «игровое кино с людьми» — только если оператор явно согласен.
3. **Tier 2 code:** A-слой (continuity + film_look stage + QA) — база под любой paid.
4. **Tier 3–4 paid:** 1–2 или 6–8 generative shots + reference-lock + budget/egress APPROVE; идентичность всё равно не гарантируется.

Honesty: Media QA / CI ≠ soak. Stock Ken Burns ≠ continuous character cinema.
