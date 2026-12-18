"""Image Studio operations catalog + job resolver (any creative task).

Industry model: InvokeAI / Canva Magic Studio / Ideogram / Fooocus / BFL Kontext.
Job-first. Domain examples (dashboard, postcard) must NOT own the router.

ready=false always — not PASS / soak.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

STUDIO_JOBS = frozenset(
    {"generate", "edit", "ui_redesign", "compose", "upscale", "auto"}
)

_FROM_SOURCE = re.compile(
    r"(?i)("
    r"из\s+(него|неё|этого|этой)|исходн|этого\s+изображ|эту\s+картин|"
    r"from\s+this|this\s+image|based\s+on\s+this|переделай\s+(это|её|его)|"
    r"сделай\s+из\s+(него|этого)|same\s+layout|тот\s+же\s+layout"
    r")"
)
_GENERATE_VERB = re.compile(
    r"(?i)("
    r"нарисуй|сгенерируй|generate|создай\s+(новую|новый|красив)|"
    r"сделай\s+(красив\w*\s+)?(открыт|постер|иллюстрац|картин|сцен|обложк)|"
    r"открытк|postcard|greeting\s*card|постер|плакат|иллюстрац|обложк|"
    r"from\s+scratch|с\s+нуля|новый\s+кадр"
    r")"
)
_UI_REDESIGN = re.compile(
    r"(?i)("
    r"console|dashboard|дашборд|интерфейс|\bui\b|консол|saas|"
    r"редизайн(\s+ui|\s+консол|\s+дашборд)?|restyle|layout-safe|скин\b|skin\s+only|"
    r"дизайн\s+(консол|дашборд|интерфейс|ui)"
    r")"
)
_COMPOSE = re.compile(
    r"(?i)("
    r"собери|сборк|compose|композ|в\s+одну\s+(картин|сцен)|multi.?ref|"
    r"персонаж\s*\+|character\s*\+"
    r")"
)
_UPSCALE = re.compile(
    r"(?i)("
    r"upscale|чётче|четче|увеличить\s+разреш|4k|hi.?res|sharpen\s+only"
    r")"
)

OPERATIONS: tuple[dict[str, str], ...] = (
    {
        "id": "generate",
        "title_ru": "Создать",
        "title_en": "Generate",
        "hint": "Любая новая картинка по тексту (открытка, постер, продукт, сцена…)",
    },
    {
        "id": "edit",
        "title_ru": "Править",
        "title_en": "Edit",
        "hint": "Любое изменение загруженного PNG (добавить/убрать/перекрасить…)",
    },
    {
        "id": "ui_redesign",
        "title_ru": "UI редизайн",
        "title_en": "UI redesign",
        "hint": "Скрин консоли/дашборда → новый дизайн (full) или скин",
    },
    {
        "id": "compose",
        "title_ru": "Сборка",
        "title_en": "Compose",
        "hint": "Персонаж + рефы (меч/шляпа) → одна сцена (Fal Multi)",
    },
    {
        "id": "upscale",
        "title_ru": "Чётче",
        "title_en": "Upscale",
        "hint": "Увеличить резкость / разрешение",
    },
    {
        "id": "auto",
        "title_ru": "Авто",
        "title_en": "Auto",
        "hint": "Выбрать операцию по тексту + наличию исходника",
    },
)

# Bridges we actually wire (or probe). GitHub URLs are documentation anchors.
BRIDGES: tuple[dict[str, str], ...] = (
    {
        "id": "comfyui",
        "title": "ComfyUI",
        "role": "Local T2I + img2img (no Pollinations watermark)",
        "github": "https://github.com/comfyanonymous/ComfyUI",
        "module": "comfyui_adapter / comfyui_bridge / art_studio.edit_image_comfy",
    },
    {
        "id": "fal_kontext",
        "title": "Fal FLUX Kontext",
        "role": "Instruction edit + multi-ref compose",
        "github": "https://fal.ai/flux-kontext",
        "module": "art_studio.edit_image_fal / compose_images_fal",
    },
    {
        "id": "pollinations",
        "title": "Pollinations",
        "role": "Free T2I + free edit attempt",
        "github": "https://github.com/pollinations/pollinations",
        "module": "art_restyler / art_studio",
    },
    {
        "id": "instructdesign_pattern",
        "title": "InstructDesign-style UI steps",
        "role": "Iterative UI redesign prompts (not a mandatory clone)",
        "github": "https://github.com/tercumantanumut/InstructDesign-Flow",
        "module": "art_studio.restyle_ui_iterative_fal",
    },
    {
        "id": "openai_images",
        "title": "OpenAI Images",
        "role": "Paid edits when key present",
        "github": "https://github.com/openai/openai-python",
        "module": "art_studio.edit_image_openai",
    },
)


def normalize_studio_job(raw: str | None) -> str:
    job = (raw or "").strip().lower()
    if job in {"prompt_only", "create", "t2i", "txt2img"}:
        return "generate"
    if job in {"from_image", "img2img", "local_edit"}:
        return "edit"
    if job in {"ui", "restyle_ui", "redesign"}:
        return "ui_redesign"
    if job in STUDIO_JOBS:
        return job
    return "auto"


def resolve_studio_job(
    instruction: str,
    *,
    source: Path | None = None,
    studio_job: str | None = None,
    has_compose_refs: bool = False,
) -> str:
    """Pick one studio operation. Explicit job wins; auto is source+verb based."""
    job = normalize_studio_job(studio_job)
    if job != "auto":
        return job

    text = " ".join((instruction or "").split())
    has_src = source is not None and source.is_file()

    if has_compose_refs or _COMPOSE.search(text):
        return "compose" if has_src else "generate"

    if has_src and _UPSCALE.search(text) and len(text) < 48 and not _GENERATE_VERB.search(text):
        return "upscale"

    # New plate verbs without «из этого» → generate even if a leftover PNG is loaded.
    if _GENERATE_VERB.search(text) and not _FROM_SOURCE.search(text):
        return "generate"

    if not has_src:
        return "generate"

    if _FROM_SOURCE.search(text) and _UI_REDESIGN.search(text):
        return "ui_redesign"
    if _UI_REDESIGN.search(text):
        return "ui_redesign"

    # Default with a source: edit THAT image for any modification task.
    return "edit"


def job_to_task_kind(job: str, instruction: str = "") -> str:
    """Map studio job → task_router TASK_KINDS."""
    text = " ".join((instruction or "").split())
    if job == "generate":
        return "rebuild"
    if job == "ui_redesign":
        return "restyle"
    if job == "compose":
        return "local_edit"
    if job == "upscale":
        return "local_edit"
    if job == "edit":
        if re.search(
            r"(?i)fantasy|фэнтез|фэнтэз|насыщенн|epic|дракон|доспех",
            text,
        ):
            return "fantasy_2d"
        return "local_edit"
    return "local_edit"


# Pollinations / many free T2I endpoints follow English far better than Cyrillic.
# Keep user words, but lead with an English subject line so the model does not
# fall back to a random portrait (common failure on RU-only prompts).
_RU_EN_SUBJECTS: tuple[tuple[str, str], ...] = (
    (r"вертол[её]т|helicopter", "a fantasy helicopter aircraft flying"),
    (r"самол[её]т|airplane|aircraft", "a cinematic airplane flying"),
    (r"корабл|spaceship|звезд[оё]л[её]т", "a fantasy spaceship"),
    (r"дракон|dragon", "a fantasy dragon"),
    (r"танк|tank\b", "a futuristic tank"),
    (r"машин|car\b|авто", "a cinematic car"),
    (r"замок|castle", "a fantasy castle"),
    (r"город|city", "a cinematic cityscape"),
    (r"гор[аые]|mountain", "snowy mountains"),
    (r"открытк|postcard|новогодн|new\s*year", "a fantasy New Year greeting card"),
    (r"постер|плакат|poster", "a cinematic poster"),
)


def _wants_person(instruction: str) -> bool:
    return bool(
        re.search(
            r"(?i)девушк|женщин|мужчин|человек|люди|портрет|лицо|face|person|"
            r"girl|woman|man\b|character|герой|персонаж|бабушк|дед\b",
            instruction or "",
        )
    )


def build_any_generate_brief(instruction: str) -> str:
    """Generic T2I brief — English-led so free T2I does not ignore RU and invent a face."""
    user = " ".join((instruction or "").split())
    if len(user) < 3:
        return (
            "High-quality cinematic still illustration, coherent scene, "
            "sharp detail, dramatic lighting, no watermark, no people, no face"
        )

    bits: list[str] = []
    for pattern, eng in _RU_EN_SUBJECTS:
        if re.search(pattern, user, flags=re.IGNORECASE):
            bits.append(eng)
    subject = ", ".join(dict.fromkeys(bits))  # unique, preserve order
    if not subject:
        # Keep original text but force English framing so Cyrillic-only does not drift.
        subject = f"cinematic scene: {user}"

    if re.search(r"(?i)dashboard|дашборд|console|консол|saas|\bui\b|интерфейс", user):
        return (
            f"{user}. Photoreal modern product UI screenshot, {subject}, "
            "clean layout, charts and cards, sharp typography, no people, no watermark"
        )

    no_people = ""
    if not _wants_person(user):
        no_people = (
            ", NO people, NO person, NO human, NO face, NO portrait, "
            "NO woman, NO girl — only the requested subject"
        )

    return (
        f"{subject}. User request: {user}. "
        f"High-quality cinematic still, coherent composition, sharp detail, "
        f"dramatic lighting{no_people}, no watermark, no UI chrome"
    )


def list_studio_catalog(*, caps: dict[str, Any] | None = None) -> dict[str, Any]:
    """Catalog for GET /api/art/studio."""
    caps = caps if isinstance(caps, dict) else {}
    keys = caps.get("keys") if isinstance(caps.get("keys"), dict) else {}
    comfy = caps.get("comfyui") if isinstance(caps.get("comfyui"), dict) else {}
    bridges = []
    for b in BRIDGES:
        item = dict(b)
        if b["id"] == "comfyui":
            item["available"] = bool(comfy.get("available"))
        elif b["id"] == "fal_kontext":
            item["available"] = bool(keys.get("FAL_KEY"))
        elif b["id"] == "openai_images":
            item["available"] = bool(keys.get("OPENAI_API_KEY"))
        elif b["id"] == "pollinations":
            item["available"] = True
        else:
            item["available"] = True
        bridges.append(item)
    return {
        "ok": True,
        "ready": False,
        "operations": [dict(o) for o in OPERATIONS],
        "bridges": bridges,
        "auto_rules": [
            "no source → generate",
            "generate verbs without «из этого» → generate",
            "UI redesign words + source → ui_redesign",
            "compose refs / «собери» → compose",
            "else with source → edit (any modification)",
        ],
        "honesty": "Studio catalog only — not PASS / soak. See docs/IMAGE_STUDIO.md.",
    }
