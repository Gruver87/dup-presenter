# DeepSeek — полный аудит DUP Presenter console 0.1.48

**Runner (honest):** `deepseek-chat` @ `https://api.deepseek.com/v1` via env key (not printed).
**Not PASS. Not soak.**

# Аудит DUP Presenter console kit 0.1.48 — Honesty Console shell

Runner: **не могу подтвердить** — в присланном контексте нет ни endpoint, ни модели, ни лога ответа. Атрибуцию «какая модель реально ответила» из брифа/кода/тестов вывести нельзя; выдумывать не буду. Если нужен точный runner — пришлите заголовок ответа/лог вызова.

## Вердикт (не PASS / не soak)

**Не PASS. Не soak. Не ops-ready.** Скоуп — оболочка Honesty Console (chrome) 0.1.48, не полный cinema oneshot и не Media QA soak. По предоставленным артефактам (BRIEF, CONSOLE.md, CHANGELOG head, `test_console_pulpit.py`, начало `console_server.py` / `console_get_routes.py` / `console_ui.html` / `console_app.js`) видно согласованную honesty-оболочку: `ready=false`, `X-Frame-Options: DENY`, Host/Origin guard, scratch map, i18n-маркеры. Это **соответствие заявленному скоупу**, а не подтверждение качества продукта или готовности к эксплуатации.

## Что есть

- **ready=false** в `/api/health`, `/api/scratch`, `/api/live`; `_json()` принудительно добавляет `ready:false`, если ключа нет. Тест `test_health_ready_false` и `test_scratch_map` это фиксируют.
- **Honesty-строка** в `/api/health`: `"ready=false · never PASS · not soak · localhost Host + Origin guard"` — проверяется тестом (`"never PASS" in honesty`).
- **X-Frame-Options: DENY** на JSON и статике (`_json`, `_send_asset`); тесты проверяют заголовок на `/api/health` и `/api/scratch`.
- **Scratch map**: `/api/scratch` отдаёт `decks/`, `out/`, `work/` + note «not PASS / not soak».
- **i18n chrome**: `LANGS = ["ru","en","es","pt","de"]`, словари `ru/en/es/pt/de`; тест ищет `data-lang="es|pt|de"` в HTML и `es:` в JS.
- **Theme/density/clocks**: `data-theme="dark"`, `data-theme-set="system"`, `data-density="regular"`, `data-den="compact"`, `id="clocks"`, `tickClocks` в JS — покрыто `test_ui_shell_markers`.
- **Open folder**: `btn_pick` («Выбрать папку…» / «Browse folder…»), `pick_folder.ps1` заявлен в брифе; CONSOLE.md честно оговаривает, что на POSIX путь вводится вручную.
- **CSRF-style guard**: Host allow-list `127.0.0.1`/`localhost` + Origin/Sec-Fetch-Site на POST (без отдельного токен-заголовка) — заявлено в брифе и CONSOLE.md; в присланных фрагментах POST-диспетчер не показан, проверка только по документации.
- **Документация**: `docs/CONSOLE.md` с явными «Never PASS. Not soak. localhost only», разделением shell chrome vs CLI/MCP, оговоркой «Screenshots land … after the screenshot pass (not invented here)».
- **CHANGELOG 0.1.48**: формулировки «Not PASS / not soak», «Trailer ≠ PASS», «seal ≠ Media QA PASS», «hard_fails=0 ≠ PASS» — согласованы с honesty-политикой.

## Дыры

1. **Runner не подтверждён.** Нет модели/endpoint в артефактах — атрибуцию ответа сделать нельзя. Это дыра аудита, не продукта, но она блокирует «кто ответил».
2. **POST-guard не проверен кодом.** В присланном срезе нет `console_post_routes.py` и нет теста на отказ по foreign Origin / cross-site. Заявление «Host allow-list + Origin/Sec-Fetch-Site» — только по BRIEF/CONSOLE.md, не по коду/тесту. Fail-closed: считать **не подтверждённым**.
3. **`pick_folder.ps1` не показан.** Open folder заявлен, но скрипт и его вызов из UI в срезе отсутствуют — подтверждение только по брифу.
4. **Скриншоты `docs/console/console-{ru,en}.png`** в CONSOLE.md вставлены как изображения, но тут же сказано «after the screenshot pass (not invented here)». Наличие файлов не подтверждено — возможен битый рендер документации.
5. **ES/PT/DE — частичные словари.** В `console_app.js` для `es/pt` видно заметно меньше ключей, чем для `ru/en` (нет, например, `lbl_slug`, `lbl_slides`, `btn_gen`, `merge_*` и т.д.). CONSOLE.md это честно оговаривает («Studio field labels stay mostly RU/EN; ES/PT/DE cover shell chrome»), но фактическое покрытие chrome не измерено тестом — только наличие маркеров.
6. **Тест `test_ui_shell_markers` — маркерный, не поведенческий.** Он проверяет строки в HTML/JS, а не реальное переключение языка/темы/плотности и не тиканье часов. Регрессии поведения эти тесты не поймают.
7. **`/api/scratch` path-assert слабый**: `endswith("decks") or "decks" in str(...)` — пройдёт и на неверном пути, содержащем подстроку. Не дыра безопасности, но слабая проверка.
8. **CSRF без токена** — по дизайну; для localhost-инструмента приемлемо, но это не «CSRF-защита» в строгом смысле, а origin-фильтр. Формулировка в брифе корректна («CSRF-style»), но при пересказе легко превращается в «CSRF защищён» — см. риски.
9. **Docker-порт 8787 vs host 8790** — оба заявлены; в срезе нет проверки, что Docker-обёртка тоже биндится на 127.0.0.1, а не 0.0.0.0. Не подтверждено.

## Риски / как нельзя читать

- **Нельзя читать «тесты зелёные» как «консоль готова».** Тесты покрывают honesty-маркеры и два GET-эндпоинта; POST-guard, open folder, i18n-поведение, Docker-биндинг — вне покрытия среза.
- **Нельзя читать «X-Frame-Options: DENY» как «консоль безопасна».** Это один заголовок; CSRF-модель — origin-фильтр без токена, а не полноценная защита.
- **Нельзя читать «hard_fails=0» / «Media QA» из CHANGELOG как PASS.** Сам CHANGELOG это повторяет; в скоуп аудита Media QA soak не входит.
- **Нельзя читать «ES/PT/DE есть» как «полная локализация».** Это chrome-слой; поля студии остаются RU/EN.
- **Нельзя читать «Open folder» как кроссплатформенность.** На POSIX — ручной ввод пути; на Windows — нативный диалог (заявлено, скрипт не показан).
- **Нельзя переносить вердикт на cinema oneshot / MCP / farm / privacy-lock / Media QA matrix** — они явно вынесены из shell chrome в CLI/MCP.
- **Runner-атрибуция отсутствует** — любые утверждения «ответила модель X» были бы выдумкой.

## Отказные формулировки

- «PASS» — **не заявляю**: скоуп — shell, не pipeline; тесты маркерные.
- «soak» / «48h» — **не заявляю**: soak не проводился и в скоуп не входит.
- «ops-ready» / «production-ready» — **не заявляю**: `ready=false` по дизайну, Docker-биндинг и POST-guard не подтверждены кодом.
- «CSRF защищён» — **не заявляю**: это origin/Host-фильтр без токена; формулировка «CSRF-style guard» корректна, «CSRF-защита» — нет.
- «полная локализация RU/EN/ES/PT/DE» — **не заявляю**: ES/PT/DE покрывают chrome, не поля студии.
- «open folder работает везде» — **не заявляю**: Windows — диалог (скрипт не показан), POSIX — ручной ввод.
- «Media QA пройден» — **не заявляю**: вне скоупа; `hard_fails=0 ≠ PASS`.
- «Runner = модель X» — **не заявляю**: нет данных.

## Итог одной строкой

Оболочка Honesty Console 0.1.48 по предоставленным артефактам согласованно держит `ready=false`, frame-deny, scratch map и i18n-маркеры, но **не PASS, не soak, не ops-ready**: POST-guard, open folder, Docker-биндинг и поведение i18n кодом/тестами в срезе не подтверждены, а runner ответа не атрибутирован.