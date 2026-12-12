# Factory brief · ProofPack IMAX (EN/RU)

**Слаги:** `dup-proofpack-imax-en`, `dup-proofpack-imax-ru`
**Формат:** 1920x1080 · 30 fps · `quantum_ledger` · `cinema_cosmos` · karaoke-субтитры · music duck −10.5 dB
**Длина:** 13 слайдов, ~328 слов EN / ~284 слов RU ≈ 130–145 c озвучки. Это трейлер, не отчёт о готовности.

## Арка (13 кадров)
| # | id | type | бит |
|---|----|------|-----|
| 1 | pp00 | cinema_clip | холодный пролог: зелёное ≠ всё |
| 2 | pp01 | hero_3d | крюк: запечатай то, что запускал |
| 3 | pp02 | versus_split | театр «валидно» vs карта дыр |
| 4 | pp03 | cinema_stage | философ vs инженер, 4 реплики |
| 5 | pp04 | model_3d | расколотая печать (capture GLB) |
| 6 | pp05 | ledger_layers | 5 слоёв стека честности |
| 7 | pp06 | timeline | опись свидетельств, soak = unavailable |
| 8 | pp07 | code_split | seal → scorecard → require |
| 9 | pp08 | bento_grid | тракшн + пустая ячейка soak |
| 10 | pp09 | model_3d | карточка-артефакт (card GLB) |
| 11 | pp10 | cinema_clip | финальная плита: трейлер ≠ готовность |
| 12 | pp11 | quote | ask: ревью и партнёрство, не токен |
| 13 | pp12 | outro_3d | единственный реальный URL |

## Голоса
- EN: narration `am_michael` (kokoro_v1). Второй ведущий сцены — `af_bella` (по образцу `cinema-stage-demo`); закадровый голос остаётся `am_michael`.
- RU: narration `eugene`, второй ведущий `dmitry`. **Перед сборкой сверить строку `voice.engine` с существующей `decks/dup-proofpack-cinema-ru.json`** — здесь стоит `silero` как рабочее значение; при расхождении брать движок из RU-cinema деки.
- В RU `voice_text` латиница заменена фонетикой (Пруфпак, си-ай, о-ай-ди-си, соук, пасс, Гитхаб); в титрах бренд остаётся латиницей.

## Guardrails (fail-closed)
- Запрещено в кадре и в голосе: PASS, «аутентично», «soak пройден», «mainnet-ready», «эквивалент C2PA по авторству».
- Разрешено: seal/verify, RAS, триада, scorecard без вердикта, contract_met ≠ PASS, unavailable ≠ satisfied.
- Тег указываем как `v0.9.x` (не выдумывать точный патч).
- Единственный URL: `github.com/Gruver87/dup-proofpack`. Presenter упоминается как инструмент, не как влитый MCP.
- Медиа: только существующие плиты и GLB. Новые имена MP4 не изобретать. Per-slide `sfx.src` не заданы — работает глобальный SFX-профиль (имена файлов не выдумываем).

## Перед рендером
1. `work/proofpack-imax/claim_audit.md`: каждое утверждение сверить с репозиторием и `docs/DEMO_SCRIPT.md`.
2. CLI-строки в `pp07` сверить с `docs/DEMO_SCRIPT.md`; при расхождении флагов — править деку, а не доки.
3. Сборка штатным пайплайном Presenter (build_deck → render → Media QA); точные команды брать из README/quickstart, не из головы.
4. После рендера: `out/*.mp4` + `out/*_qa.json`, превью в `docs/media/`.
5. Опционально — seal мастер-файла через ProofPack (`docs/PROOFPACK_BRIDGE.md`) и показать остаточные риски. Печать мастера доказывает байты, не готовность и не авторство.
