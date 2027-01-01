"""One-line / document → validated deck + doctor estimate (fail-closed).

World-parity draft UX (Gamma / SlideStream pattern): enter a prompt or paste a
doc, get a Presenter deck plus duration/render estimates before any Remotion run.

Default mode is offline ``template`` (deterministic). Explicit cloud LLM modes
fail closed. Local ``ollama`` mode uses ``dup-presenter`` and falls back to
templates only when the Ollama API is unreachable, with ``source="template"``.

Usage:
  python scripts/draft_from_prompt.py "SaaS launch in 90 seconds"
  python scripts/draft_from_prompt.py --file brief.md --lang en --write
  python scripts/draft_from_prompt.py "Radar paper mode" --mode template --genre short_60s
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from deck_doctor import DeckDoctorError, diagnose_deck  # noqa: E402
from idea_engine import (  # noqa: E402
    DEFAULT_OLLAMA_HOST,
    DEFAULT_OLLAMA_MODEL,
    IdeaDeckExistsError,
    IdeaEngineError,
    generate_ideas,
    idea_to_deck,
    ollama_api_available,
    write_idea_deck,
)

DECKS_DIR = ROOT / "decks"
MAX_PROMPT_CHARS = 12_000
MAX_FILE_BYTES = 200_000


class DraftFromPromptError(ValueError):
    """Fail-closed draft error."""


def _load_prompt(prompt: str, file_path: str | None) -> str:
    if file_path:
        p = Path(file_path)
        if not p.is_absolute():
            p = (ROOT / p).resolve()
        if not p.is_file():
            raise DraftFromPromptError(f"file not found: {p}")
        if p.stat().st_size > MAX_FILE_BYTES:
            raise DraftFromPromptError(f"file too large (>{MAX_FILE_BYTES} bytes): {p.name}")
        suf = p.suffix.lower()
        if suf not in {".md", ".txt", ".markdown", ".rst"}:
            raise DraftFromPromptError(
                f"unsupported file type {suf!r}; use .md/.txt (Office → import_office)"
            )
        text = p.read_text(encoding="utf-8").strip()
        if not text:
            raise DraftFromPromptError("file is empty")
        return text[:MAX_PROMPT_CHARS]
    text = (prompt or "").strip()
    if not text:
        raise DraftFromPromptError("prompt or --file is required")
    if len(text) > MAX_PROMPT_CHARS:
        raise DraftFromPromptError(f"prompt exceeds {MAX_PROMPT_CHARS} characters")
    return text


def draft_from_prompt(
    prompt: str = "",
    *,
    file_path: str | None = None,
    lang: str = "en",
    genre: str = "investor_pitch",
    mode: str = "template",
    model: str = "",
    slug: str = "",
    brand: str = "DUP LABS",
    write: bool = False,
    overwrite: bool = False,
    count: int = 1,
    director_archetype: str = "",
    aspect: str = "",
    speaker: str = "",
    host: str = "",
) -> dict[str, Any]:
    """Generate idea(s) → first deck + doctor estimates. Optional write to decks/."""
    topic = _load_prompt(prompt, file_path)
    lang_l = str(lang or "en").strip().lower()
    if lang_l not in {"en", "ru"}:
        raise DraftFromPromptError(f"lang must be en|ru, got {lang_l!r}")
    mode_l = str(mode or "template").strip().lower()
    if mode_l not in {"template", "ollama", "cloud", "deepseek"}:
        raise DraftFromPromptError(f"unsupported mode {mode_l!r}")
    n = int(count)
    if not (1 <= n <= 5):
        raise DraftFromPromptError("count must be in 1..5")

    ollama_host = str(host or DEFAULT_OLLAMA_HOST).strip() or DEFAULT_OLLAMA_HOST
    fallback_reason = ""
    if mode_l == "ollama":
        if not str(model or "").strip():
            model = DEFAULT_OLLAMA_MODEL
        if not ollama_api_available(ollama_host):
            fallback_reason = (
                f"Ollama недоступна по {ollama_host}; черновик собран офлайн-шаблоном, "
                "это не ответ локальной модели."
            )
            mode_l = "template"

    if director_archetype:
        from director_engine import ARCHETYPES, DirectorEngineError, direct_idea

        if director_archetype not in ARCHETYPES:
            raise DraftFromPromptError(f"director_archetype must be one of: {', '.join(ARCHETYPES)}")
        if not genre or genre == "investor_pitch":
            genre = str(ARCHETYPES[director_archetype]["genre"])

    try:
        ideas_payload = generate_ideas(
            topic,
            lang=lang_l,
            genre=str(genre or "investor_pitch"),
            count=n,
            mode=mode_l,
            model=model or "",
            host=ollama_host,
        )
    except IdeaEngineError as exc:
        raise DraftFromPromptError(str(exc)) from exc

    ideas = ideas_payload.get("ideas") or []
    if not ideas:
        raise DraftFromPromptError("idea engine returned zero ideas")

    if director_archetype:
        try:
            ideas[0] = direct_idea(ideas[0], director_archetype, aspect=aspect or None)
        except DirectorEngineError as exc:
            raise DraftFromPromptError(str(exc)) from exc
    if speaker:
        ideas[0]["speaker"] = speaker

    try:
        deck = idea_to_deck(ideas[0], slug=slug, brand=brand)
    except IdeaEngineError as exc:
        raise DraftFromPromptError(str(exc)) from exc

    try:
        # Asset presence checked on real render; draft UX estimates schema/timing first.
        doctor = diagnose_deck(
            deck,
            overwrite=True,
            draft=True,
            quality="standard",
            check_assets=False,
        )
    except DeckDoctorError as exc:
        raise DraftFromPromptError(f"deck_doctor failed: {exc}") from exc

    written = False
    path = ""
    if write:
        try:
            deck, target = write_idea_deck(
                ideas[0],
                DECKS_DIR,
                slug=slug or str(deck.get("slug") or ""),
                brand=brand,
                overwrite=overwrite,
            )
        except (IdeaEngineError, IdeaDeckExistsError) as exc:
            raise DraftFromPromptError(str(exc)) from exc
        written = True
        path = str(target.relative_to(ROOT)).replace("\\", "/")

    estimates = doctor.get("estimates") or {}
    return {
        "ok": True,
        "schema": "dup-draft-from-prompt/1",
        "source": ideas_payload.get("source") or mode_l,
        "fallback": bool(fallback_reason),
        "fallback_reason": fallback_reason,
        "model": model if not fallback_reason and mode_l == "ollama" else "",
        "topic": topic[:240],
        "slug": deck.get("slug"),
        "slides": len(deck.get("slides") or []),
        "written": written,
        "path": path,
        "idea": {
            "title": ideas[0].get("title"),
            "genre": ideas[0].get("genre"),
            "hook": ideas[0].get("hook"),
            "director_archetype": ideas[0].get("director_archetype", ""),
        },
        "doctor": {
            "errors": doctor.get("errors") or [],
            "warnings": doctor.get("warnings") or [],
            "estimates": estimates,
        },
        "honesty": (
            fallback_reason
            or (
                "template ideas are offline/deterministic; "
                "explicit LLM mode fails closed if the provider answers with an error; "
                "offline template fallback happens only when the local Ollama API is unreachable"
            )
        ),
        "next": [
            "Review doctor.errors (must be empty before master render)",
            "Optional: python scripts/export_pptx.py decks/<slug>.json",
            "Render: python scripts/build_deck.py decks/<slug>.json --render",
        ],
        "deck": deck if not write else None,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Draft Presenter deck from one-line prompt or text file")
    ap.add_argument("prompt", nargs="?", default="", help="One-line brief / topic")
    ap.add_argument("--file", default="", help="Optional .md/.txt brief (instead of prompt)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en")
    ap.add_argument("--genre", default="investor_pitch")
    ap.add_argument("--mode", choices=["template", "ollama", "cloud", "deepseek"], default="template")
    ap.add_argument("--model", default="")
    ap.add_argument("--slug", default="")
    ap.add_argument("--brand", default="DUP LABS")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--director-archetype", choices=["shorts_hook", "analytical_doc", "product_keynote", "storytelling"], default="")
    ap.add_argument("--aspect", choices=["16:9", "9:16", "1:1"], default="")
    ap.add_argument("--speaker", default="", help="Optional voice id, validated against the deck language")
    ap.add_argument("--write", action="store_true", help="Write decks/<slug>.json")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--include-deck", action="store_true", help="Print full deck JSON in stdout")
    args = ap.parse_args(argv)
    try:
        res = draft_from_prompt(
            args.prompt,
            file_path=args.file or None,
            lang=args.lang,
            genre=args.genre,
            mode=args.mode,
            model=args.model,
            slug=args.slug,
            brand=args.brand,
            write=bool(args.write),
            overwrite=bool(args.overwrite),
            count=int(args.count),
            director_archetype=args.director_archetype,
            aspect=args.aspect,
            speaker=args.speaker,
        )
    except DraftFromPromptError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    out = dict(res)
    if not args.include_deck:
        out.pop("deck", None)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    errors = (res.get("doctor") or {}).get("errors") or []
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
