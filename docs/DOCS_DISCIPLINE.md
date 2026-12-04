# Памятка: как вести документацию DUP Presenter

Рабочая дисциплина для людей и агентов. Цель — Remotion-класс IA + Glama TDQS + fail-closed honesty DUP Labs. Не Docusaurus в каждой итерации: markdown-first, пока не закажете сайт.

## Кому пишем (три коридора)

| Коридор | Вход | Не смешивать с |
|---------|------|----------------|
| **Operator** (новичок) | `docs/GETTING_STARTED.md` → `first_run.ps1` → console → demo MP4 | Полным `DECK_SCHEMA` / expert audit |
| **Agent** (MCP) | `docs/MCP_TOOL_MAP.md` + Skill + tool descriptions | Рекрутерским one-pager |
| **Org** (recruiter / company) | `FOR_RECRUITERS.md` / `FOR_COMPANIES.md` | Soak / mainnet / L1 evidence |

Оглавление всегда через **`docs/README.md`**. Индекс для LLM/агентов — корневой **`llms.txt`**.

## Порядок работ при любом doc-change

```text
1) Инвариант / аудитория    что меняем и для кого
2) Диск (код/схема)         docs не впереди факта на диске
3) Коридор + hub + llms     ссылки живые
4) Синхрон счётчиков        tools / version / tag
5) Gate-тесты               unittest docs + TDQS hygiene
6) CHANGELOG Unreleased     честно, без Glama 5.0 без скана
7) Commit / push            только по «залей» / явному запросу
```

## Обязательная синхронизация (drift = баг)

При добавлении/удалении MCP tool или смене версии:

| Поверхность | Что держать вровень |
|-------------|---------------------|
| `len(TOOLS)` в `scripts/mcp_server.py` | Истина |
| README.md / README.ru.md | «41 tools» / список + ссылка на tool map |
| `skills/dup-presenter/SKILL.md` frontmatter + workflow | Тот же count; маршрутизация siblings |
| `docs/MCP_TOOL_MAP.md` | when / when-not |
| `docs/README.md`, `llms.txt`, `.github/REPO_PROFILE.md` | count + tag |
| Showcase decks (metric «N tools») | Не оставлять старый N |
| `CHANGELOG.md` | Unreleased → ship note |

**Не переименовывать** tool names ради TDQS (ломает агентов). Поднимать score через descriptions, disambiguation («Use X not Y»), prompts/Skill, tool map.

## Glama / TDQS

- Методология: [glama.ai/mcp/methodology](https://glama.ai/mcp/methodology) + [TDQS](https://github.com/glama-ai/tool-definition-quality-score).
- Descriptions: длинные, when / when-not, annotations; без тавтологий и пустых строк.
- Локальный gate: `python scripts/check_mcp_tdqs_hygiene.py` + `tests/test_mcp_tdqs_hygiene.py`.
- После push на default branch — maintainer **rescan** на Glama.  
  **Запрещено** писать «Glama 5.0 / A+» без актуальной публичной цифры/скрина со скана.
- Tool-count штраф («слишком много tools») **не** лечится сжатием 40→15 без отдельного breaking product decision.

## Beginner DX

- README сверху: блок «First 10 minutes» → ссылка на GETTING_STARTED; Quick start не раздувать.
- `scripts/first_run.ps1`: fail-closed (Node/Python/`npm ci`/`pip`/`deck_doctor` на demo).
- Demo slug по умолчанию: `decks/studio-universal-demo-v2.json` → `out/…mp4`.
- Ошибки — в `TROUBLESHOOTING.md`; термины — в `GLOSSARY.md`.
- Новые фичи после релиза: короткий guide в `docs/guides/`, ссылка из hub + `llms.txt`.

## Honesty (fail-closed claims)

- Нет выдуманного **48h soak**, **mainnet ready**, PASS без артефакта на диске.
- Presenter ≠ DUP Protocol L1 ≠ Market Radar — не мешать evidence packs.
- Privacy Lock / egress APPROVE / Remotion commercial license — в company pack, не прятать в README-хвосте.
- Vendor / OptiX / FLF: только то, что подтверждено кодом или `verified_live` evidence; иначе soft-omit / явный stub.
- Исторические CHANGELOG-строки со старым tool count **не** переписывать; текущие поверхности — да.

## Тесты, которые нельзя игнорировать

```powershell
python scripts/check_mcp_tdqs_hygiene.py
python -m unittest discover -s tests -p "test_mcp_tdqs_hygiene.py" -q
python -m unittest discover -s tests -p "test_docs_hub_drift.py" -q
python -m unittest discover -s tests -p "test_mcp_schema_quality.py" -q
python -m unittest discover -s tests -p "test_version_alignment.py" -q
```

`test_docs_hub_drift` проверяет: файлы коридоров существуют, tool count в ключевых md, ссылки из `docs/README.md` резолвятся, `llms.txt` указывает на hub.

## Стиль письма

- Прямо и коротко; один job на секцию.
- Таблицы when/when-not вместо простыней.
- EN канон для hub/guides; RU — минимум GETTING_STARTED (+ README.ru).
- Бренд/URL только `Gruver87/dup-presenter` (и соседние DUP Labs репо по правилам бренда).
- Не клонировать UI CapCut/Synthesia в docs; эталон IA — Remotion (workflow + `llms.txt`) + наша honesty.

## Вне скоупа (пока явно не заказано)

- Полный Docusaurus/Mintlify сайт  
- Breaking rename/сжатие MCP tools  
- Новые deck CRUD tools «для Completeness Glama» без product order  
- Claim soak / mainnet / Glama 5.0 без доказательства  

## Чеклист перед merge docs

- [ ] Аудитория ясна; hub обновлён  
- [ ] `llms.txt` / Skill / README count синхронны с `len(TOOLS)`  
- [ ] Siblings с путаницей имеют «Use X not Y»  
- [ ] Hygiene + docs drift tests зелёные  
- [ ] CHANGELOG Unreleased без ложных score/soak  
- [ ] Company/security затронуты, если речь о keys/egress/license  
