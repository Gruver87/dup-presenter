"""PPTX (and optional PDF) → Presenter deck JSON (fail-closed).

PPTX is parsed with the Python standard library (zipfile + XML).
PDF requires optional ``pypdf``; without it the importer refuses with an install hint.

Each non-empty slide becomes ``hero_3d`` (title = first text block, voice = joined body).
Unknown / empty decks are refused. This is a conversion aid — not a pixel-perfect layout port.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
DECKS_DIR = ROOT / "decks"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
A_NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
R_NS = {"r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


class OfficeDeckError(ValueError):
    """Fail-closed office import error."""


def _slugify(stem: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")
    if not s or not SLUG_RE.match(s):
        raise OfficeDeckError(f"cannot derive valid slug from {stem!r}")
    return s[:60]


def _pptx_slide_texts(z: zipfile.ZipFile, slide_path: str) -> list[str]:
    raw = z.read(slide_path)
    root = ET.fromstring(raw)
    blocks: list[str] = []
    for t_el in root.findall(".//a:t", A_NS):
        text = (t_el.text or "").strip()
        if text:
            blocks.append(text)
    return blocks


def _pptx_slide_paths(z: zipfile.ZipFile) -> list[str]:
    names = [
        n
        for n in z.namelist()
        if n.startswith("ppt/slides/slide") and n.endswith(".xml") and "/_rels/" not in n
    ]

    def _key(n: str) -> int:
        m = re.search(r"slide(\d+)\.xml$", n)
        return int(m.group(1)) if m else 0

    return sorted(names, key=_key)


def deck_from_pptx(
    path: Path | str,
    *,
    slug: str | None = None,
    lang: str = "en",
    theme: str = "corporate_blue",
    director_preset: str = "saas_product",
) -> dict[str, Any]:
    """Convert a ``.pptx`` file into a Presenter deck dict (not written)."""
    p = Path(path)
    if not p.is_file():
        raise OfficeDeckError(f"pptx not found: {p}")
    if p.suffix.lower() != ".pptx":
        raise OfficeDeckError(f"expected .pptx, got {p.suffix!r}")
    try:
        z = zipfile.ZipFile(p)
    except zipfile.BadZipFile as exc:
        raise OfficeDeckError(f"not a valid pptx zip: {exc}") from exc

    with z:
        slides_out: list[dict[str, Any]] = []
        for i, sp in enumerate(_pptx_slide_paths(z), start=1):
            blocks = _pptx_slide_texts(z, sp)
            if not blocks:
                continue
            title = blocks[0][:120]
            body = " ".join(blocks[1:]).strip() if len(blocks) > 1 else title
            voice = body if body else title
            if len(voice) < 8:
                voice = f"{title}. {body}".strip()
            sid = f"s{i}"
            slides_out.append(
                {
                    "id": sid,
                    "tag": f"{i:02d}",
                    "type": "hero_3d",
                    "title": title,
                    "subtitle": (blocks[1][:160] if len(blocks) > 1 else "Imported from PPTX"),
                    "voice_text": voice[:800],
                    "pills": [],
                    "cube_faces": ["DECK", "PPTX", "IMPORT", "QA", "MP4", "LIGHT"],
                }
            )

    if len(slides_out) < 1:
        raise OfficeDeckError("pptx produced zero text slides")
    if len(slides_out) > 40:
        raise OfficeDeckError(f"too many slides ({len(slides_out)}); max 40 for import")

    out_slug = slug or _slugify(p.stem)
    if not SLUG_RE.match(out_slug):
        raise OfficeDeckError(f"invalid slug {out_slug!r}")
    lang_l = "en" if str(lang).lower() != "ru" else "ru"
    voice = (
        {"engine": "kokoro_v1", "lang": "en", "speaker": "bm_george", "rate": "98%", "ambient_volume": 0.08, "mode": "single"}
        if lang_l == "en"
        else {
            "engine": "edge_tts",
            "lang": "ru",
            "speaker": "dmitry",
            "rate": "98%",
            "ambient_volume": 0.10,
            "mode": "single",
            "fallback_speaker": "eugene",
        }
    )
    # Close with outro
    slides_out.append(
        {
            "id": f"s{len(slides_out) + 1}",
            "tag": "END",
            "type": "outro_3d",
            "title": out_slug,
            "subtitle": "Imported from PowerPoint",
            "url": "github.com/Gruver87/dup-presenter",
            "tagline": "office_deck import · review before render",
            "badges": [{"name": "pptx", "color": "#2563eb"}],
            "cube_faces": ["PPTX", "DECK", "REVIEW", "RENDER", "QA", "DONE"],
            "voice_text": "Import complete. Review the deck, then render locally.",
        }
    )
    return {
        "slug": out_slug,
        "lang": lang_l,
        "brand": "PRODUCT",
        "director_preset": director_preset,
        "theme": theme,
        "aspect": "16:9",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "burn_captions": True,
        "caption_style": "box",
        "voice": voice,
        "music": {"enabled": False},
        "background": {"enabled": False, "provider": "pixabay"},
        "slides": slides_out,
        "import_meta": {"source": str(p.name), "format": "pptx", "slide_count": len(slides_out) - 1},
    }


def deck_from_pdf(
    path: Path | str,
    *,
    slug: str | None = None,
    lang: str = "en",
    theme: str = "corporate_blue",
    director_preset: str = "saas_product",
) -> dict[str, Any]:
    """Convert PDF pages to a deck when ``pypdf`` is installed."""
    p = Path(path)
    if not p.is_file():
        raise OfficeDeckError(f"pdf not found: {p}")
    if p.suffix.lower() != ".pdf":
        raise OfficeDeckError(f"expected .pdf, got {p.suffix!r}")
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise OfficeDeckError(
            "PDF import requires optional dependency pypdf; install with: python -m pip install pypdf"
        ) from exc
    reader = PdfReader(str(p))
    slides_out: list[dict[str, Any]] = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if not text:
            continue
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        title = (lines[0] if lines else f"Page {i}")[:120]
        body = " ".join(lines[1:] if len(lines) > 1 else lines)[:800]
        slides_out.append(
            {
                "id": f"s{i}",
                "tag": f"{i:02d}",
                "type": "hero_3d",
                "title": title,
                "subtitle": "Imported from PDF",
                "voice_text": body if len(body) >= 8 else title,
                "pills": [],
                "cube_faces": ["DECK", "PDF", "IMPORT", "QA", "MP4", "LIGHT"],
            }
        )
    if not slides_out:
        raise OfficeDeckError("pdf produced zero text pages")
    # Reuse pptx wrapper by writing a fake structure via deck_from fields
    tmp = {
        "slug": slug or _slugify(p.stem),
        "lang": "en" if str(lang).lower() != "ru" else "ru",
        "brand": "PRODUCT",
        "director_preset": director_preset,
        "theme": theme,
        "aspect": "16:9",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "burn_captions": True,
        "caption_style": "box",
        "voice": {
            "engine": "kokoro_v1",
            "lang": "en",
            "speaker": "bm_george",
            "rate": "98%",
            "ambient_volume": 0.08,
            "mode": "single",
        },
        "music": {"enabled": False},
        "background": {"enabled": False, "provider": "pixabay"},
        "slides": slides_out
        + [
            {
                "id": f"s{len(slides_out) + 1}",
                "tag": "END",
                "type": "outro_3d",
                "title": slug or _slugify(p.stem),
                "subtitle": "Imported from PDF",
                "url": "github.com/Gruver87/dup-presenter",
                "tagline": "office_deck import · review before render",
                "badges": [{"name": "pdf", "color": "#2563eb"}],
                "cube_faces": ["PDF", "DECK", "REVIEW", "RENDER", "QA", "DONE"],
                "voice_text": "Import complete. Review the deck, then render locally.",
            }
        ],
        "import_meta": {"source": p.name, "format": "pdf", "slide_count": len(slides_out)},
    }
    if tmp["lang"] == "ru":
        tmp["voice"] = {
            "engine": "edge_tts",
            "lang": "ru",
            "speaker": "dmitry",
            "rate": "98%",
            "ambient_volume": 0.10,
            "mode": "single",
            "fallback_speaker": "eugene",
        }
    return tmp


def import_office_file(
    path: Path | str,
    *,
    slug: str | None = None,
    lang: str = "en",
    write: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Import ``.pptx`` or ``.pdf`` into a deck; optionally write ``decks/<slug>.json``."""
    p = Path(path)
    if not p.is_absolute():
        p = (ROOT / p).resolve()
    suf = p.suffix.lower()
    if suf == ".pptx":
        deck = deck_from_pptx(p, slug=slug, lang=lang)
    elif suf == ".pdf":
        deck = deck_from_pdf(p, slug=slug, lang=lang)
    else:
        raise OfficeDeckError(f"unsupported office format {suf!r}; use .pptx or .pdf")

    from build_deck import validate_deck

    validate_deck(deck, check_assets=False)
    written = False
    out_path = DECKS_DIR / f"{deck['slug']}.json"
    if write:
        if out_path.is_file() and not overwrite:
            raise OfficeDeckError(f"exists: {out_path.name}; pass overwrite=true")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written = True
    return {
        "ok": True,
        "written": written,
        "slug": deck["slug"],
        "slides": len(deck["slides"]),
        "path": str(out_path.relative_to(ROOT)).replace("\\", "/") if written else "",
        "deck": deck,
        "import_meta": deck.get("import_meta"),
    }


def main() -> int:
    import argparse
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    parser = argparse.ArgumentParser(description="Import PPTX/PDF into a Presenter deck")
    parser.add_argument("source", help="Path to .pptx or .pdf")
    parser.add_argument("--slug", default="")
    parser.add_argument("--lang", default="en", choices=["en", "ru"])
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        res = import_office_file(
            args.source,
            slug=args.slug or None,
            lang=args.lang,
            write=bool(args.write),
            overwrite=bool(args.overwrite),
        )
    except OfficeDeckError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(json.dumps({k: v for k, v in res.items() if k != "deck"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
