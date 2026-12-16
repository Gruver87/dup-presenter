# DeepSeek — general Presenter audit

**Runner: deepseek-chat @ api.deepseek.com**

Status: `ok`

Inventory: `version=0.1.50; ALLOWED_TYPES=30; themes=13; director_presets=7; decks_json=101; mood_packs=10 (action, city, comedy, dacha, drama, fantasy, horror, nature, retro, space); MCP profiles core≈18 / full=45 (per CHANGELOG 0.1.50); PyPI dup-presenter; Remotion-only; Media QA fail-closed; non-goals: HyperFrames dual renderer, global deck.camera city FPV, CapCut clone, unpaid Imagine without ask, invent PASS/soak.`

---

# Аудит DUP Presenter 0.1.50 — общий разбор и приоритеты развития

Дисклеймер: аудит по фактам с диска (version=0.1.50, ALLOWED_TYPES=30, themes=13, director_presets=7, decks_json=101, mood_packs=10, MCP core≈18/full=45, PyPI dup-presenter, Remotion-only, Media QA fail-closed). Никаких PASS/soak/mainnet не клеймлю. Всё, что ниже — предложения, не гарантии.

---

## 1. Где проект уже зрелый

**Ядро пайплайна — состоявшееся.**
- Declarative deck → TTS → Remotion → −16 LUFS → Media QA fail-closed — это законченный контур с честным контрактом отказа. Fail-closed на Media QA — главный актив: он превращает «генератор видео» в «студию с приёмкой».
- 30 slide types + 7 director presets + 13 themes + 10 mood packs — это уже не «демо», а рабочая палитра. 101 decks_json — доказательство, что декларативный формат живёт на реальных сценариях, а не на одном showcase.
- Agent Video Factory / MCP (core≈18 / full=45) — сильная дифференциация: Presenter как **MCP-узел**, а не только CLI. Это редкость на рынке declarative-video.

**Честность как фича.**
- ready=false, hard_fails≠PASS, явные non-goals, budget/egress APPROVE на paid-пути — это взрослая инженерная культура. Её надо не «улучшать», а **защищать** от расползания.

**Дистрибуция и эксплуатация.**
- PyPI + Console + Docker + GHCR — три канала поставки, покрывающие и dev, и self-host, и CI. Для 0.1.x это выше среднего.

**Cinema-слой — аккуратно ограничен.**
- cinema_oneshot + cinema_router с бюджетом/egress APPROVE, cinema_stage как stylized VRM (не photoreal HeyGen по умолчанию) — правильно выбранная планка: не обещаем фотореализм, не платим за него молча.

---

## 2. Где потолок (честно)

**Потолок 1: cinema fidelity.**
Mid-keyframes, multi-ref identity lock, FLF preference, cloud upscale on pack — всё это в P1 backlog. Пока их нет, cinema_oneshot упирается в «один кадр — один шот», и длинные сцены с персонажем будут плыть по identity. Это **главный продуктовый потолок** текущей версии.

**Потолок 2: vendor honesty.**
P0 vendor schema labs (Kling/Luma/Veo) — без них cinema_router работает на обобщённых схемах и может «промахнуться» мимо реальных лимитов вендора. Это не про фичи, это про **доверие к paid-пути**.

**Потолок 3: NLE-превью и ASR realign.**
P2 deeper NLE preview и productize ASR realign — без них пользователь не может быстро итерировать таймингом, а субтитры/синхрон остаются полуручными. Это бьёт по **скорости итерации**, а не по возможностям.

**Потолок 4: discoverability.**
Help gallery (P2) отсутствует — 30 типов слайдов, 7 пресетов, 10 mood packs и 45 MCP-профилей **не находятся** новым пользователем. Потолок не технический, а **onboarding**.

**Потолок 5: binary C2PA refuse honesty (P2).**
Пока нет — нельзя честно сказать «мы не умеем C2PA», и это оставляет дыру в honesty-контуре.

---

## 3. Где риск расползания

**Риск A: cinema fidelity → второй рендерер.**
Самая опасная траектория: «раз Remotion не тянет mid-keyframes, давайте HyperFrames». Это прямой конфликт с non-goals. Mid-keyframes и identity lock **решаются на уровне провайдера/пайплайна**, а не второго рендерера.

**Риск B: global deck.camera / city FPV.**
Соблазн «сделать как в CapCut» — прямой конфликт с non-goals. Камера должна оставаться per-shot/per-scene, иначе декларативность ломается.

**Риск C: CapCut clone / marketplace.**
Любая попытка «шаблоны от сообщества» тянет за собой модерацию, версионирование, лицензии, UGC-политику. Это отдельный продукт, не Presenter.

**Риск D: multi-agent as default.**
MCP уже даёт агентность. Превращать multi-agent в дефолт — значит удвоить стоимость, усложнить отладку и размыть fail-closed контур. Оставить как opt-in.

**Риск E: unpaid Imagine / photoreal hosts.**
Соблазн «добавим фотореалистичных ведущих» тянет за собой paid-путь без APPROVE и ломает honesty-контур. cinema_stage stylized VRM — правильная планка, её не двигать.

**Риск F: feature debt в slide types.**
30 типов — уже много. 31-й, 32-й… без help gallery и без чёткого критерия «когда новый тип оправдан» — это расползание. Новый тип должен приходить с примером, тестом и строкой в галерее.

**Риск G: distribution-фичи (C2PA embed, Eleven Avatars, SCORM, more langs) без заказа.**
P3 — правильно отложено. Преждевременная дистрибуция съедает фокус с P0/P1.

---

## 4. Что стоит добавить — по приоритетам

### P0 — доверие к paid-пути и honesty-контур
1. **Vendor schema labs (Kling/Luma/Veo) honesty packs.** Не «интеграция», а **пакеты честности**: что вендор реально умеет, какие лимиты, какие поля игнорируются, что мы не обещаем. Формат: machine-readable schema + human-readable «что мы знаем / чего не знаем». Это закрывает P0 из PLATFORM_GAP_AUDIT и укрепляет cinema_router.
2. **Binary C2PA refuse honesty.** Явная декларация «C2PA не поддерживаем» в манифесте сборки и в help. Дёшево, закрывает honesty-дыру, снимает P2-пункт заранее.

### P1 — cinema fidelity (без второго рендерера)
3. **Mid-keyframes в cinema_oneshot.** Провайдерский параметр, не рендерер. Критерий приёмки: Media QA fail-closed ловит рассинхрон identity между keyframes.
4. **Multi-ref identity lock.** Несколько референсов на персонажа в рамках шота. Тоже провайдерский слой.
5. **FLF preference.** Явное предпочтение first-last-frame там, где вендор это умеет; честный fallback, если не умеет (см. P0 schema labs).
6. **Cloud upscale on pack.** Только как **opt-in paid-шаг** с budget/egress APPROVE, не дефолт.

### P2 — скорость итерации и discoverability
7. **Help gallery.** Автогенерируемая из 30 slide types + 7 presets + 10 mood packs + 45 MCP-профилей. Один артефакт, который закрывает onboarding-потолок. Дёшево, высокий ROI.
8. **Deeper NLE preview.** Не «свой CapCut», а **таймлайн-превью декларативного deck** с показом, какой slide type / preset / mood pack где сработал. Цель — итерация, не монтаж.
9. **ASR realign productize.** Из полуручного в CLI/MCP-команду с fail-closed проверкой синхрона. Закрывает P2.
10. **MCP profile discoverability.** core≈18 / full=45 — нужна команда «что входит в core vs full и зачем». Часть help gallery, но отдельным пунктом, потому что это главный DX-рычаг для агентов.

---

## 5. Что НЕ стоит добавлять (ловушки)

- **HyperFrames / второй рендерер** — прямой конфликт с non-goals. Mid-keyframes и identity lock решаются на провайдере. Если когда-то понадобится — только с очень сильным обоснованием и отдельным ADR, помеченным как конфликт с non-goals.
- **Global deck.camera / city FPV** — конфликт с non-goals, ломает декларативность.
- **CapCut clone / marketplace шаблонов** — отдельный продукт, UGC-политика, модерация, лицензии.
- **Multi-agent as default** — удваивает стоимость и размывает fail-closed. Оставить opt-in.
- **Photoreal hosts по умолчанию** — ломает honesty-контур и тянет unpaid Imagine. cinema_stage stylized VRM — планка.
- **Unpaid Imagine без ask** — запрещено, не обсуждается.
- **C2PA embed, Eleven Avatars, SCORM suite, more langs** — P3, только по заказу. Преждевременная дистрибуция съедает фокус.
- **31-й slide type без критерия** — feature debt. Новый тип = пример + тест + строка в help gallery.
- **Любые «PASS/soak/mainnet» клейма** — запрещено.

---

## 6. Разделение по слоям

**Код/фичи:**
- P0: vendor schema labs, binary C2PA refuse honesty.
- P1: mid-keyframes, multi-ref identity lock, FLF preference, cloud upscale on pack (opt-in).
- P2: help gallery (генератор), deeper NLE preview, ASR realign productize, MCP profile discoverability.

**Ассеты:**
- Mood packs (10) и themes (13) — уже достаточны. Новые — только под конкретный заказ, не «на всякий случай».
- Help gallery — это **ассет-генератор**, а не ручной контент. Автогенерация из существующих 30/7/10/45.

**Paid/cloud:**
- Cloud upscale on pack — только opt-in, budget/egress APPROVE.
- Vendor schema labs — документация, не трата.
- Никаких новых paid-путей без APPROVE.

**Docs/DX:**
- Help gallery — главный DX-рычаг.
- MCP profile discoverability — второй.
- Binary C2PA refuse honesty — строка в манифесте + help.
- Vendor schema labs — machine + human readable.

---

## 7. Top-10 «стоит добавить»

1. Vendor schema labs (Kling/Luma/Veo) honesty packs — P0.
2. Binary C2PA refuse honesty — P0 (закрывает P2 заранее).
3. Mid-keyframes в cinema_oneshot — P1, провайдерский слой.
4. Multi-ref identity lock — P1, провайдерский слой.
5. FLF preference с честным fallback — P1.
6. Cloud upscale on pack как opt-in paid с APPROVE — P1.
7. Help gallery (автогенерация из 30/7/10/45) — P2, высокий ROI.
8. Deeper NLE preview (таймлайн декларативного deck, не монтаж) — P2.
9. ASR realign productize (CLI/MCP + fail-closed синхрон) — P2.
10. MCP profile discoverability (core vs full, зачем) — P2, DX-рычаг.

---

## 8. «Не трогать»

- HyperFrames / второй рендерер (конфликт с non-goals).
- Global deck.camera / city FPV (конфликт с non-goals).
- CapCut clone / marketplace шаблонов.
- Multi-agent as default.
- Photoreal hosts по умолчанию / unpaid Imagine без ask.
- C2PA embed, Eleven Avatars, SCORM suite, more langs — до заказа.
- 31-й slide type без критерия «пример + тест + строка в галерее».
- Любые PASS/soak/mainnet клейма.
- Расширение mood packs/themes «на всякий случай» — только под заказ.

---

**Итог одной строкой:** Presenter 0.1.50 — зрелое ядро с честным fail-closed контуром; главный потолок — cinema fidelity и discoverability, главный риск — расползание в сторону второго рендерера и CapCut-клона. Фокус следующих версий: P0 honesty packs → P1 провайдерский cinema fidelity → P2 help gallery и NLE-превью. Всё остальное — по заказу.