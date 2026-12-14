# DeepSeek — WIP code audit (Nexus / art restyle)

**Runner: deepseek-chat @ https://api.deepseek.com/v1**

Date: 2026-12-14. Not PASS / not soak. Media not in scope.

---

# Аудит WIP-кода: Nexus / art restyle / premium GLB

Статус: **не PASS, не soak**. Ниже — только по коду из brief; медиа не проверялось (gitignored). Часть файлов дана усечённо (первые ~80 строк), поэтому по некоторым пунктам — «не видно в excerpt, требует проверки», а не утверждение.

---

## 1. Fail-closed / секреты / uploads в git / «изобретённый PASS»

**Что выглядит корректно:**
- `scripts/art_restyler.py` вызывает `install_egress_guard()` из `secret_guard` на импорте — это правильный fail-closed паттерн для egress. Но: guard стоит **только в art_restyler**, а `comfyui_bridge.py`, `nexus_comfy_pilot.py`, `blender_*` его не вызывают. Если они умеют ходить в сеть (comfyui — только loopback, но `resolve_comfyui_url` может вернуть не-loopback — см. п.4), это дыра в единообразии.
- `ArtRestylerError` — fail-closed исключение, `run_image`/`run_video` не подменяют результат (по docstring). Проверить в теле (не в excerpt), что при `MIN_IMAGE_BYTES`/`MIN_VIDEO_BYTES` недобор действительно бросает, а не пишет файл.

**Риски:**
- **P1 — `scripts/console_post_routes.py` (новый блок `/api/art/restyle`)**: `out = resolve_path(str(body.get("out") or ""))`. Если `resolve_path` в `art_restyler` не ограничивает запись `UPLOADS`/`ROOT`, клиент может записать PNG/MP4 **куда угодно** (в т.ч. в `public/models3d/`, `src/`, `.git/`). В excerpt `resolve_path` не показан — **обязательно проверить**, что он делает `Path.resolve()` + `is_relative_to(ROOT)` и отказывает иначе. Сейчас в роуте нет проверки `out` на принадлежность `UPLOADS`/`public/`.
- **P1 — `input` тоже через `resolve_path`**: `inp = resolve_path(str(body.get("input") or "").strip() or None)`. Без allowlist это чтение произвольного файла с диска и отправка его на внешний провайдер (pollinations/hf_space) — утечка. Нужен allowlist `public/uploads/**` и `out/**`.
- **P2 — `slug`**: `slugify(str(body.get("slug") or "nexus"))` — если `slugify` не режет `..`/`/`, возможен path traversal в `UPLOADS / f"art_{slug}.png"`. Проверить реализацию `slugify`.
- **P2 — `width`/`height`/`seed`**: `int(body.get("width") or 1920)` — невалидный `int` даст `ValueError` → 500 (не 400). Мелочь, но fail-closed должен быть 400.
- **P2 — `mode`**: `mode = str(body.get("mode") or "image").strip().lower()`; всё, что не `"video"`, идёт в `run_image`. Явного `if mode not in ("image","video"): 400` нет — опечатка `mode="vidoe"` тихо станет image. Fail-closed должен отвергать.
- **P2 — `provider`**: аналогично, `provider` не валидируется в роуте; если `run_image` не проверяет allowlist — неизвестный провайдер может упасть 500 вместо 400.

**Uploads в git:** `public/uploads/` в `.gitignore` (по brief). Но `art_restyler` пишет туда по умолчанию, а `console_post_routes` возвращает `rel = path_out.relative_to(ROOT).as_posix()`. Если кто-то запустит с `--out public/models3d/...` — тоже gitignored. Риск случайного коммита — только если `out` укажет в `src/` или `docs/` (см. P1 выше). **Рекомендация:** в `resolve_path` жёстко ограничить запись `UPLOADS` и `out/`, чтение — `UPLOADS`, `out/`, `public/models3d/`.

**«Изобретённый PASS»:** в diff `CHANGELOG.md` (+28) и `docs/DECK_SCHEMA.md` (+29) — не видно текста. Проверить, что там нет формулировок «PASS / soak / verified» без прогона. В `tests/test_cyber_crystal_tuning.py` (58 строк) — проверить, что тест **сверяет константы** с `CYBER_CRYSTAL_TUNING`, а не просто импортирует (иначе это тавтология, а не тест).

---

## 2. Архитектурная уместность (Presenter vs отдельный пакет)

- **`src/composition/premiumGlbMaterials.ts` + правки `model3d.tsx`** — **в Presenter, правильно**. Это рендер-слой Remotion, зависит от `three`, `MaterialPreset` из `types.ts`, валидируется в `build_deck.py`. Место — здесь.
- **`scripts/art_restyler.py`, `comfyui_bridge.py`, `nexus_comfy_pilot.py`, `blender_depth_export.py`, `blender_crystal_render.py`, `nexus_depth_parallax.py`** — **спорно**. Это генерация ассетов (внешние провайдеры, ComfyUI, Blender, ffmpeg), а не сборка презентации. Аргументы:
  - **За вынос в отдельный пакет/tooling-репо:** разные зависимости (gradio_client, trimesh, Blender, ffmpeg), разный жизненный цикл, разные риски (egress, секреты), Presenter не должен тянуть сеть в рантайме.
  - **Против выноса сейчас:** они уже используют `secret_guard`, `comfyui_adapter`, `UPLOADS` Presenter; вынос — отдельная работа, не блокер для коммита.
  - **Минимум:** держать их в `scripts/` как **offline tooling**, не импортировать из `build_deck.py`/`render` пути, и явно задокументировать в `docs/DECK_SCHEMA.md`, что Presenter-рантайм их не вызывает.
- **`scripts/build_github_constellation_glb.py`** — процедурная генерация GLB, offline, `trimesh`. Это **asset pipeline**, не Presenter. Ок в `scripts/`, но пометить как tooling.
- **`nexus_depth_parallax.py`** — «честно: не diffusion I2V» (docstring) — хорошо, но это тоже tooling.

**Вывод:** архитектурно приемлемо как `scripts/` tooling; вынос в отдельный пакет — P2, не блокер. Главное — не давать Presenter-рантайму импортировать эти модули и не давать им писать в `src/`.

---

## 3. Баги / footguns в CLI-пилотах

- **P1 — `nexus_comfy_pilot.py`**: `OUT_DEFAULT = public/uploads/art_nexus_cn_pilot.png` — хорошо, что не перезаписывает `art_nexus_cn.png` (docstring это обещает). Но `HERO_DEFAULT`/`DEPTH_DEFAULT` — фиксированные пути; если файла нет — `Image.open` упадёт с `FileNotFoundError` (не fail-closed сообщение). Добавить `if not src.is_file(): fail(...)`.
- **P1 — `nexus_comfy_pilot.py::mild_depth`**: `mask = arr > 2.0` — магическое число; если depth-экспорт изменит диапазон (0..1 vs 0..255), маска станет пустой/полной. `raise SystemExit` при пустой маске — ок, но порог должен быть параметром или нормализован.
- **P2 — `nexus_comfy_pilot.py::ensure_square_hero`**: `cropped.resize((1024,1024))` — жёсткий размер; для 4K-героя потеря деталей. Не баг, но зафиксировать в docstring.
- **P1 — `comfyui_bridge.py::upload_image`**: `boundary = "----DupPresenterComfyBoundary7MA4YWxk"` — **константный boundary**. Если в теле файла встретится эта строка (маловероятно, но возможно для бинарника), multipart сломается. Генерировать `secrets.token_hex(16)`.
- **P1 — `comfyui_bridge.py`**: `resolve_image` делает `(ROOT / path).resolve()` без проверки, что путь внутри `ROOT`/`out/`/`public/`. Аналогично `resolve_path` в `blender_*` и `nexus_depth_parallax`. Для CLI это меньше риска, но для `console_post_routes` (если он вызывает `comfyui_bridge`) — критично.
- **P2 — `nexus_depth_parallax.py`**: `--seconds` проверяется `<= 0`, но нет верхней границы (как в `build_deck.py` для `deck_floor_clip_sec` 1..120). Добавить cap, иначе можно случайно сгенерировать гигантский MP4.
- **P2 — `blender_depth_export.py` / `blender_crystal_render.py`**: `find_blender()` на Windows перебирает `Blender *` в обратном порядке — ок; на Linux/macOS только `shutil.which("blender")`. Если Blender в нестандартном пути — fail-closed с сообщением (есть). Ок.
- **P2 — `blender_crystal_render.py`**: `--frames 90 --fps 30` — нет проверки, что `frames >= 1` и `fps > 0`; `--samples` без верхней границы (можно случайно поставить 10000 и повесить CPU). Добавить sanity caps.
- **P2 — `art_restyler.py`**: `POLLINATIONS_BASE = "https://image.pollinations.ai/prompt"` — URL строится конкатенацией с prompt; проверить, что prompt URL-энкодится (`urllib.parse.quote`), иначе инъекция query-параметров. В excerpt не видно — **проверить**.
- **P2 — `art_restyler.py`**: `MIN_IMAGE_BYTES = 20_480`, `MIN_VIDEO_BYTES = 40_960` — проверить, что при недоборе файл **не остаётся** на диске (иначе «мусорный» файл попадёт в `public/uploads/` и в deck). Должен быть `unlink` при fail.
- **P2 — `build_github_constellation_glb.py`**: `OUT_DIR = public/models3d` (gitignored) — ок. Но `paint`/`shade_facets` делают `mesh.copy()` на каждый вызов — для 14 петал + 8 кристаллов ок, для больших мешей — память. Не блокер.

---

## 4. Console API `/api/art/restyle` — auth / CSRF / offline-only

**P0 — нет CSRF-защиты.** В diff `console_post_routes.py` блок `/api/art/restyle` не проверяет ни `Origin`/`Referer`, ни CSRF-токен, ни `Content-Type: application/json` (только парсит JSON). Если console слушает на localhost и браузер пользователя открыт — любой сайт может сделать `fetch("http://127.0.0.1:PORT/api/art/restyle", {method:"POST", body: JSON.stringify({...})})` (при `Content-Type: text/plain` — simple request, без preflight). Последствия: запуск внешних запросов (pollinations/hf_space) от имени пользователя, запись файлов в `public/uploads/` (или хуже — см. P1 в п.1), DoS через `width/height`/`seed`. **Нужно:** проверка `Origin` в allowlist (`http://127.0.0.1:*`, `http://localhost:*`), либо CSRF-токен в заголовке, либо `Content-Type: application/json` + проверка `Sec-Fetch-Site: same-origin`. Как минимум — `Origin` check.

**P0 — нет auth.** Если console доступен не только на loopback (проверить `srv` bind), эндпоинт открыт всем. Даже на loopback — см. CSRF выше.

**P1 — `offline_only` не форсируется.** `offline_only = bool(body.get("offline_only") or False)` — клиент сам решает. Для fail-closed консоли должно быть **наоборот**: по умолчанию `offline_only=True`, а сетевые провайдеры — только по явному флагу + подтверждению. Сейчас `provider="pollinations"` по умолчанию и `offline_only=False` по умолчанию — это **fail-open** для egress. Противоречит духу `install_egress_guard`.

**P1 — `provider` не валидируется в роуте.** `provider = str(body.get("provider") or "pollinations").strip().lower()`. Если `run_image` не делает allowlist — неизвестный провайдер может упасть 500 или (хуже) уйти в ветку с произвольным URL. Проверить `run_image`/`run_video` на `if provider not in ("pollinations","hf_space","comfyui"): raise ArtRestylerError`.

**P1 — `space` не валидируется.** `space = (body.get("space") or None)` — для `hf_space` это `OWNER/SPACE`; без проверки формата можно подсунуть произвольный Space (в т.ч. вредоносный). Нужен regex `^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$` + allowlist.

**P1 — `comfyui` через API.** Если `provider="comfyui"`, `run_image` вызывает `comfyui_bridge` → `resolve_comfyui_url`. Проверить, что `resolve_comfyui_url` **всегда** возвращает loopback (`127.0.0.1`/`localhost`/`::1`), а не `DUP_COMFYUI_URL` из env без проверки. Иначе — SSRF через env.

**P2 — таймауты.** В роуте нет таймаута на `run_image`/`run_video`; если провайдер висит — HTTP-запрос консоли висит. Добавить общий timeout (например, 120s image / 600s video) и возвращать 504.

**P2 — `width`/`height` без cap.** `int(body.get("width") or 1920)` — можно запросить 100000×100000 и уронить провайдера/память. Cap `<= 4096`.

**P2 — `seed` без cap.** `int(body["seed"])` — отрицательные/огромные значения; проверить, что `run_image` их нормализует.

**P2 — ответ `rel`.** `path_out.relative_to(ROOT).as_posix() if path_out.is_relative_to(ROOT) else str(path_out)` — если `out` вне `ROOT`, возвращается абсолютный путь (утечка структуры ФС). Лучше — 400, если вне `ROOT`.

---

## 5. Дыры в тестах (что покрыть до коммита)

Существующие новые тесты (по brief): `test_art_restyler.py` (236), `test_comfyui_bridge.py` (72), `test_blender_crystal_render.py` (53), `test_nexus_comfy_pilot.py` (90), `test_nexus_depth_parallax.py` (113), `test_github_constellation_glb.py` (36), `test_cyber_crystal_tuning.py` (58). Плюс правки `test_model3d_slide.py` (+15), `test_universe_inside_3d.py` (+11).

**Обязательно добавить/проверить:**

1. **`/api/art/restyle` — нет теста в diff.** P0. Нужны тесты:
   - невалидный JSON → 400;
   - `mode` вне `image|video` → 400 (сейчас тихо image);
   - `provider` вне allowlist → 400/503;
   - `out` вне `UPLOADS`/`out/` → 400 (path traversal);
   - `input` вне allowlist → 400;
   - `slug` с `../` → 400;
   - `offline_only=true` + `provider=pollinations` → 503 (fail-closed);
   - `offline_only` по умолчанию → должен быть `true` (после фикса);
   - CSRF: запрос с чужим `Origin` → 403;
   - `width`/`height` > cap → 400.
2. **`art_restyler.py`**:
   - `run_image` при ответе < `MIN_IMAGE_BYTES` → `ArtRestylerError` и **файл не создан**;
   - `run_video` аналогично;
   - `offline_only=True` + `pollinations`/`hf_space` → ошибка **до** сетевого вызова (мок `urllib.request.urlopen` не должен вызываться);
   - `slugify` на `"../x"`, `"a/b"`, `""`, `"..."` → безопасный результат;
   - `resolve_path` на абсолютный путь вне `ROOT` → отказ;
   - prompt URL-энкодится (мок `urlopen`, проверить URL).
3. **`comfyui_bridge.py`**:
   - `upload_image` с бинарником, содержащим boundary-строку → не ломается (после фикса на random boundary);
   - `resolve_image` вне `ROOT` → отказ;
   - `resolve_comfyui_url` с `DUP_COMFYUI_URL=http://evil` → отказ (loopback-only).
4. **`nexus_comfy_pilot.py`**:
   - отсутствие `HERO_DEFAULT`/`DEPTH_DEFAULT` → понятная ошибка, не `FileNotFoundError`;
   - `mild_depth` на полностью чёрном depth → `SystemExit` (есть), на полностью белом → проверить.
5. **`nexus_depth_parallax.py`**:
   - `--seconds 0` / `-1` → fail (есть);
   - `--seconds 10000` → fail (после cap);
   - отсутствие plate/depth → fail (есть).
6. **`blender_*`**:
   - `find_blender()` возвращает `None` → fail-closed сообщение (есть);
   - `--frames 0` / `--fps 0` → fail (после cap).
7. **`premiumGlbMaterials.ts` / `test_cyber_crystal_tuning.py`**:
   - тест должен **сверять** `CYBER_CRYSTAL_TUNING` с `docs/DECK_SCHEMA.md` (или с эталонным объектом), а не просто импортировать;
   - `classifyMeshRole` на именах `iris_mesh_0`, `reactor_mesh_1`, `glass_shard_2` → корректные роли (регулярки с `[^a-z]` — проверить на `_`);
   - `applyMaterialPreset` на `raw` → материалы не трогаются (backward compat);
   - `wantsBloom("raw") === false`, `wantsPremiumLook("raw") === false`.
8. **`model3d.tsx`**:
   - `material_preset` по умолчанию `raw` → старый путь (без RoomEnvironment/Bloom);
   - `look="cinema_nexus"` → `StarDust` рендерится, `toneMapping` ACES;
   - dispose: `bloom`, `envTex`, `pmrem` освобождаются (мок).
9. **`build_deck.py`**:
   - `model3d.look` вне `studio|cinema_nexus` → `DeckValidationError` (есть в diff);
   - `model3d.material_preset` вне allowlist → ошибка (есть);
   - `universe3d.material_preset` вне allowlist → ошибка (есть);
   - **нет теста** на `model3d.look` + `material_preset` вместе (premium + cinema) — проверить, что валидатор не конфликтует.
10. **`test_universe_inside_3d.py` (+11)** — проверить, что покрыт `material_preset` в `spatial_3d` (default `raw` сохраняет `polishEmblemMaterials`).

**Не покрыто (по brief):** нет теста на `console_post_routes.py` вообще (файл изменён +60, теста нет). Это P0-дыра.

---

## 6. Что мержить первым vs держать локально

**Мержить первым (низкий риск, высокая ценность):**
- `src/types.ts` (`MaterialPreset`, `look`, `material_preset`) — типы, backward-compatible.
- `scripts/build_deck.py` (валидация `look`/`material_preset`) — fail-closed, тесты есть/добавить.
- `src/composition/premiumGlbMaterials.ts` + `src/composition/model3d.tsx` — при условии, что `test_cyber_crystal_tuning.py` реально сверяет константы и `raw` — no-op. Это рендер-слой, изолирован.
- `docs/DECK_SCHEMA.md` + `CHANGELOG.md` — после проверки, что нет «PASS/soak».
- `tests/test_model3d_slide.py`, `tests/test_universe_inside_3d.py`, `tests/test_cyber_crystal_tuning.py` — вместе с кодом.

**Держать локально / не мержить до фиксов:**
- `scripts/console_post_routes.py` (`/api/art/restyle`) — **P0 CSRF/auth/offline-only/path traversal**. Мержить только после: Origin/CSRF check, `offline_only` по умолчанию `true`, allowlist `provider`/`space`/`out`/`input`, cap `width/height/seed`, тесты.
- `scripts/art_restyler.py` — после проверки `resolve_path`/`slugify`/URL-энкода/`unlink` при fail. Пока — WIP.
- `scripts/comfyui_bridge.py` — после random boundary + path check + loopback-only `resolve_comfyui_url`.
- `scripts/nexus_comfy_pilot.py`, `nexus_depth_parallax.py`, `blender_*` — CLI-пилоты, низкий риск, но добавить sanity caps и `is_file()` проверки. Можно мержить как tooling после мелких фиксов.
- `scripts/build_github_constellation_glb.py` — offline, ок, но пометить как tooling; мержить после теста на детерминизм (одинаковый GLB при одинаковом seed).

**Не коммитить вообще (медиа):** `public/uploads/*`, `public/models3d/*`, `out/*`, `public/cinema/*` — gitignored, проверить `git status --ignored` перед коммитом. Убедиться, что `art_restyler`/`comfyui_bridge` не пишут в `src/`/`docs/`.

---

## 7. Ранжирование находок

### P0 (блокеры)
1. **`scripts/console_post_routes.py` — `/api/art/restyle` без CSRF/Origin-проверки и без auth.** Любой сайт может POST-ить на loopback-консоль. Файл: `console_post_routes.py`, блок `if path == "/api/art/restyle":`.
2. **`scripts/console_post_routes.py` — `offline_only` по умолчанию `False`, `provider` по умолчанию `"pollinations"`.** Fail-open для egress; противоречит `install_egress_guard`. Символ: `offline_only = bool(body.get("offline_only") or False)`.
3. **`scripts/console_post_routes.py` — `out`/`input` через `resolve_path` без allowlist.** Потенциальная запись/чтение произвольного файла (path traversal / утечка на внешний провайдер). Символы: `out = resolve_path(...)`, `inp = resolve_path(...)`. Требует проверки `art_restyler.resolve_path` — если не ограничивает, это P0.
4. **Нет теста на `/api/art/restyle`.** Файл изменён, теста нет — регрессии не поймаются.

### P1 (до мержа)
5. **`scripts/console_post_routes.py` — `mode`/`provider`/`space` не валидируются в роуте.** `mode="vidoe"` тихо → image; неизвестный `provider` → 500; `space` без regex. Символы: `mode = ...`, `provider = ...`, `space = ...`.
6. **`scripts/console_post_routes.py` — нет таймаута и cap на `width`/`height`/`seed`.** DoS/зависание. Символы: `width=int(body.get("width") or 1920)`, `height=...`, `seed=...`.
7. **`scripts/console_post_routes.py` — `rel` возвращает абсолютный путь, если `out` вне `ROOT`.** Утечка структуры ФС. Символ: `rel = path_out.relative_to(ROOT)...`.
8. **`scripts/comfyui_bridge.py::upload_image` — константный multipart boundary.** Символ: `boundary = "----DupPresenterComfyBoundary7MA4YWxk"`.
9. **`scripts/comfyui_bridge.py::resolve_image` / `blender_*::resolve_path` / `nexus_depth_parallax.py` — нет проверки, что путь внутри `ROOT`.** Символы: `resolve_image`, `resolve_path`.
10. **`scripts/art_restyler.py` — не видно URL-энкода prompt и `unlink` при недоборе байт.** Проверить `run_image`/`run_video`; если prompt не энкодится — инъекция query. Символы: `POLLINATIONS_BASE`, `MIN_IMAGE_BYTES`, `MIN_VIDEO_BYTES`.
11. **`scripts/nexus_comfy_pilot.py` — `HERO_DEFAULT`/`DEPTH_DEFAULT` без `is_file()` проверки; `mild_depth` с магическим порогом `2.0`.** Символы: `ensure_square_hero`, `mild_depth`.
12. **`scripts/nexus_depth_parallax.py` — нет верхней границы `--seconds`.** Символ: `args.seconds <= 0`.
13. **`scripts/blender_crystal_render.py` — нет cap на `--frames`/`--fps`/`--samples`.** Символы: `parse_args`.
14. **`tests/test_cyber_crystal_tuning.py` — проверить, что тест сверяет константы, а не тавтологичен.** Символ: `CYBER_CRYSTAL_TUNING`.

### P2 (после мержа / техдолг)
15. **`scripts/console_post_routes.py` — `int(body.get("width") or 1920)` даёт 500 на невалидном int вместо 400.** Символ: `width=int(...)`.
16. **`scripts/art_restyler.py::slugify` — проверить на `..`/`/`/пустую строку.** Символ: `slugify`.
17. **`scripts/nexus_comfy_pilot.py::ensure_square_hero` — жёсткий resize 1024.** Символ: `cropped.resize((1024, 1024), ...)`.
18. **`scripts/build_github_constellation_glb.py` — нет теста на детерминизм вывода.** Символ: `main`/`build`.
19. **Архитектура: `art_restyler`/`comfyui_bridge`/`blender_*`/`nexus_*` — tooling в `scripts/`, не импортировать из Presenter-рантайма.** Задокументировать в `docs/DECK_SCHEMA.md`.
20. **`CHANGELOG.md` / `docs/DECK_SCHEMA.md` — проверить отсутствие «PASS/soak/verified» без прогона.**

---

## Итог по вопросам brief

- **Безопасно коммитить без медиа:** `src/types.ts`, `src/composition/premiumGlbMaterials.ts`, `src/composition/model3d.tsx`, `scripts/build_deck.py`, `docs/DECK_SCHEMA.md`, `CHANGELOG.md` (после проверки формулировок), `tests/test_model3d_slide.py`, `tests/test_universe_inside_3d.py`, `tests/test_cyber_crystal_tuning.py` (после проверки, что не тавтология), `scripts/build_github_constellation_glb.py` (offline, после теста детерминизма), `scripts/blender_*` (после sanity caps).
- **Опасно коммитить как есть:** `scripts/console_post_routes.py` (`/api/art/restyle` — P0 CSRF/auth/offline-only/path traversal), `scripts/art_restyler.py` (проверить `resolve_path`/`slugify`/URL-энкод/`unlink`), `scripts/comfyui_bridge.py` (boundary, path check, loopback-only).
- **Дыры в тестах:** нет теста на `/api/art/restyle` вообще; нет тестов на path traversal/CSRF/offline-only; нет теста на `unlink` при недоборе байт; нет теста на `resolve_comfyui_url` loopback-only; проверить `test_cyber_crystal_tuning.py` на тавтологию.
- **CSRF/offline для `/api/art/restyle`:** CSRF — **отсутствует** (P0); `offline_only` — **fail-open по умолчанию** (P0); `provider`/`space`/`out`/`input` — **без allowlist** (P0/P1); таймаут/cap — **отсутствуют** (P1).

Статус: **не PASS, не soak** — требуется закрытие P0/P1 и добавление тестов на роут.
