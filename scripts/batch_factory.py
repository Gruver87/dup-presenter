"""Multi-Lang Batch Factory for DUP Presenter (Wave 6C, fail-closed).

Takes ONE validated source deck JSON and produces a reproducible multi-language,
multi-format release pack under ``work/batch/<slug>/`` (plus ``decks/<slug>-short.json``
when requested):

  1. Source validation (``build_deck.validate_deck`` + ``deck_doctor.diagnose_deck``).
  2. Target languages (e.g. ``["ru", "en"]``): uses source deck for its native language,
     reuses an existing validated sibling ``decks/<base>-<lang>.json`` when present,
     optionally translates via ``translate_deck.translate_deck`` (fail-closed on missing
     LLM key), or honestly reports ``missing_translation`` without faking content.
  3. 9:16 vertical Short cutdown per ready language via ``make_cutdown.build_short_cutdown``.
  4. OpenTimelineIO (``.otio``) NLE timeline export per ready variant via ``export_otio``.
  5. Deterministic offline PNG cover cards (1280x720 + 1080x1920 via Pillow) alongside
     validated Remotion ``thumbnail_props.json`` (``thumbnail_studio.build_thumbnail_props``).
  6. Optional full MP4 render + Publish Pack (``render=True``, off by default).
  7. SHA-256 manifest at ``work/batch/<slug>/batch_manifest.json`` covering every artifact
     actually written to disk.

CLI:
    python scripts/batch_factory.py decks/cinema-stage-demo.json --langs en,ru --dry-run
    python scripts/batch_factory.py decks/radar-pro.json --langs ru,en --write
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from build_deck import DeckValidationError, validate_deck  # noqa: E402
from deck_doctor import diagnose_deck  # noqa: E402
from export_otio import OTIOExportError, export_otio  # noqa: E402
from make_cutdown import build_short_cutdown  # noqa: E402
from theme_catalog import THEME_CATALOG  # noqa: E402
from thumbnail_studio import ThumbnailError, build_thumbnail_props  # noqa: E402
from translate_deck import DeckTranslationError, translate_deck  # noqa: E402

DECKS_DIR = ROOT / "decks"
WORK_BATCH_DIR = ROOT / "work" / "batch"
ALLOWED_LANGS = frozenset({"ru", "en"})

_DARK_THEME_ACCENTS: dict[str, tuple[str, str]] = {
    "neon_cyber": ("#38bdf8", "#a855f7"),
    "cosmic_radar": ("#22d3ee", "#f43f5e"),
    "terminal_green": ("#22c55e", "#10b981"),
    "deep_ocean": ("#38bdf8", "#0ea5e9"),
    "sunset_orange": ("#fb923c", "#f43f5e"),
    "cyber_magenta": ("#f472b6", "#22d3ee"),
    "aurora_purple": ("#c084fc", "#38bdf8"),
    "mono_graphite": ("#e2e8f0", "#94a3b8"),
    "quantum_ledger": ("#38bdf8", "#c084fc"),
}
_LIGHT_THEMES = {t["id"] for t in THEME_CATALOG if t.get("mode") == "light"}


def _cover_palette(theme_id: str) -> dict[str, str]:
    tid = str(theme_id or "quantum_ledger")
    if tid in _LIGHT_THEMES:
        return {
            "bg_deep": "#f8fafc",
            "bg_mid": "#e2e8f0",
            "accent": "#0284c7" if tid == "corporate_blue" else "#0f172a",
            "accent_secondary": "#64748b",
            "fg": "#0f172a",
            "muted": "#475569",
        }
    acc, acc2 = _DARK_THEME_ACCENTS.get(tid, ("#38bdf8", "#a855f7"))
    return {
        "bg_deep": "#060916",
        "bg_mid": "#0f1b38",
        "accent": acc,
        "accent_secondary": acc2,
        "fg": "#f8fafc",
        "muted": "#94a3b8",
    }


class BatchFactoryError(RuntimeError):
    """Fail-closed error during Multi-Lang Batch Factory execution."""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _hex_to_rgb(color: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    c = str(color or "").strip().lstrip("#")
    if len(c) == 6:
        try:
            return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
        except ValueError:
            return fallback
    return fallback


def _require_pillow() -> tuple[Any, Any, Any]:
    """Import Pillow lazily so non-cover workflows (and MCP startup) do not crash without PIL."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise BatchFactoryError(
            "Pillow (PIL) is required to render offline PNG cover cards. Install it with: pip install pillow"
        ) from exc
    return Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = False) -> Any:
    _, _, ImageFont = _require_pillow()
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(draw: Any, text: str, font: Any, max_width: int, max_lines: int) -> list[str]:
    words = str(text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        box = draw.textbbox((0, 0), cand, font=font)
        if (box[2] - box[0]) <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    lines.append(cur)
    return lines[:max_lines]


def render_cover_card_png(props: dict[str, str], out_path: Path, *, size: tuple[int, int] = (1280, 720)) -> Path:
    """Render a deterministic offline broadcast cover PNG (16:9 or 9:16) with Pillow."""
    Image, ImageDraw, _ = _require_pillow()
    w, h = size
    pal = _cover_palette(props.get("theme") or "quantum_ledger")
    bg_a = _hex_to_rgb(pal.get("bg_deep", "#060916"), (6, 9, 22))
    bg_b = _hex_to_rgb(pal.get("bg_mid", "#0d1630"), (13, 22, 48))
    accent = _hex_to_rgb(pal.get("accent", "#38bdf8"), (56, 189, 248))
    accent2 = _hex_to_rgb(pal.get("accent_secondary", "#a855f7"), (168, 85, 247))
    fg = _hex_to_rgb(pal.get("fg", "#f8fafc"), (248, 250, 252))
    muted = _hex_to_rgb(pal.get("muted", "#94a3b8"), (148, 163, 184))

    img = Image.new("RGB", (w, h), bg_a)
    draw = ImageDraw.Draw(img)

    # Smooth vertical gradient background
    for y in range(0, h, 4):
        t = y / max(1, h - 1)
        r = int(bg_a[0] + (bg_b[0] - bg_a[0]) * t)
        g = int(bg_a[1] + (bg_b[1] - bg_a[1]) * t)
        b = int(bg_a[2] + (bg_b[2] - bg_a[2]) * t)
        draw.rectangle([(0, y), (w, min(h, y + 4))], fill=(r, g, b))

    # Subtle framing border & top accent bar
    pad = max(48, int(w * 0.06))
    draw.rectangle([(0, 0), (w, 10)], fill=accent)
    draw.rectangle([(pad, pad), (w - pad, h - pad)], outline=accent2, width=2)

    is_vertical = h > w
    title_sz = 64 if is_vertical else 72
    sub_sz = 32 if is_vertical else 30
    tag_sz = 24 if is_vertical else 22

    f_title = _load_font(title_sz, bold=True)
    f_sub = _load_font(sub_sz, bold=False)
    f_tag = _load_font(tag_sz, bold=True)

    # Kicker pill
    kicker = (props.get("kicker") or "DUP PRESENTER").upper()
    kb = draw.textbbox((0, 0), kicker, font=f_tag)
    kx, ky = pad + 36, pad + 42
    draw.rounded_rectangle([(kx - 16, ky - 10), (kx + (kb[2] - kb[0]) + 16, ky + (kb[3] - kb[1]) + 14)], radius=10, fill=accent)
    draw.text((kx, ky), kicker, fill=(5, 8, 18), font=f_tag)

    # Title
    max_tw = w - 2 * (pad + 36)
    title_lines = _wrap_text(draw, props.get("title") or "", f_title, max_tw, max_lines=4 if is_vertical else 3)
    ty = ky + 76
    for ln in title_lines:
        draw.text((kx, ty), ln, fill=fg, font=f_title)
        ty += int(title_sz * 1.18)

    # Subtitle
    sub = props.get("subtitle") or ""
    if sub:
        ty += 18
        for ln in _wrap_text(draw, sub, f_sub, max_tw, max_lines=4 if is_vertical else 2):
            draw.text((kx, ty), ln, fill=muted, font=f_sub)
            ty += int(sub_sz * 1.32)

    # Footer brand + badge
    fy = h - pad - 56
    draw.line([(kx, fy - 18), (w - pad - 36, fy - 18)], fill=accent2, width=2)
    draw.text((kx, fy), props.get("brand") or "DUP LABS", fill=fg, font=f_tag)
    badge = props.get("accentBadge") or ""
    if badge:
        bb = draw.textbbox((0, 0), badge, font=f_tag)
        draw.text((w - pad - 36 - (bb[2] - bb[0]), fy), badge, fill=accent, font=f_tag)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.png")
    img.save(tmp, format="PNG", optimize=True)
    tmp.replace(out_path)
    return out_path


def _normalize_langs(langs: list[str] | tuple[str, ...] | None, source_lang: str) -> list[str]:
    if not langs:
        return [source_lang]
    out: list[str] = []
    for raw in langs:
        code = str(raw or "").strip().lower()
        if not code:
            continue
        if code not in ALLOWED_LANGS:
            raise BatchFactoryError(f"Unsupported language {code!r}; allowed: {sorted(ALLOWED_LANGS)}")
        if code not in out:
            out.append(code)
    if not out:
        out.append(source_lang)
    return out


def _sibling_deck_path(deck_path: Path, slug: str, target_lang: str, decks_dir: Path) -> Path:
    base_slug = re.sub(r"-(en|ru)$", "", slug)
    return decks_dir / f"{base_slug}-{target_lang}.json"


def run_batch_factory(
    deck_path: str | Path,
    *,
    langs: list[str] | tuple[str, ...] | None = None,
    include_short: bool = True,
    include_otio: bool = True,
    include_thumbnails: bool = True,
    translate: bool = False,
    offline_only: bool = False,
    render: bool = False,
    dry_run: bool = True,
    overwrite: bool = True,
    out_root: Path | None = None,
    decks_dir: Path | None = None,
) -> dict[str, Any]:
    """Run or plan the Multi-Lang Batch Factory for one source deck (fail-closed)."""
    src_path = Path(deck_path).resolve()
    if not src_path.is_file():
        raise BatchFactoryError(f"Source deck not found: {src_path}")

    try:
        src_deck = json.loads(src_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BatchFactoryError(f"Cannot parse source deck JSON {src_path}: {exc}") from exc

    try:
        validate_deck(src_deck, check_assets=False)
    except DeckValidationError as exc:
        raise BatchFactoryError(f"Source deck failed validation: {exc}") from exc

    diag = diagnose_deck(src_deck, overwrite=bool(overwrite or not render))
    if diag.get("errors"):
        raise BatchFactoryError(f"Source deck failed deck_doctor with {len(diag['errors'])} error(s): {diag['errors'][0]}")

    slug = str(src_deck["slug"])
    src_lang = str(src_deck.get("lang") or "ru").lower()
    if src_lang not in ALLOWED_LANGS:
        src_lang = "ru"
    target_langs = _normalize_langs(langs, src_lang)

    d_dir = Path(decks_dir) if decks_dir is not None else DECKS_DIR
    b_dir = (Path(out_root) if out_root is not None else (WORK_BATCH_DIR / slug)).resolve()

    if render and dry_run:
        raise BatchFactoryError("Cannot combine render=True with dry_run=True; set dry_run=False to execute renders.")

    variants: list[dict[str, Any]] = []
    artifacts: list[dict[str, Any]] = []

    def _record_artifact(kind: str, path: Path, lang_code: str, aspect: str) -> None:
        if path.is_file():
            artifacts.append({
                "kind": kind,
                "lang": lang_code,
                "aspect": aspect,
                "path": str(path),
                "bytes": path.stat().st_size,
                "sha256": _sha256_file(path),
            })

    for lang_code in target_langs:
        v_entry: dict[str, Any] = {
            "lang": lang_code,
            "source_status": "unknown",
            "deck_path": None,
            "slug": None,
            "short_9x16": {"status": "disabled"},
            "otio_main": {"status": "disabled"},
            "otio_short": {"status": "disabled"},
            "thumbnails": {"status": "disabled"},
            "render": {"status": "disabled"},
        }

        cur_deck: dict[str, Any] | None = None
        cur_deck_path: Path | None = None

        if lang_code == src_lang:
            cur_deck = src_deck
            cur_deck_path = src_path
            v_entry["source_status"] = "source"
        else:
            sib = _sibling_deck_path(src_path, slug, lang_code, d_dir)
            if sib.is_file():
                try:
                    sib_deck = json.loads(sib.read_text(encoding="utf-8"))
                    validate_deck(sib_deck, check_assets=False)
                    cur_deck = sib_deck
                    cur_deck_path = sib.resolve()
                    v_entry["source_status"] = "reused_sibling"
                except (OSError, json.JSONDecodeError, DeckValidationError) as exc:
                    raise BatchFactoryError(f"Existing sibling deck {sib} is invalid: {exc}") from exc
            elif translate and not dry_run:
                try:
                    cur_deck = translate_deck(src_deck, lang_code, offline_only=offline_only)
                    cur_deck_path = sib.resolve()
                    cur_deck_path.parent.mkdir(parents=True, exist_ok=True)
                    cur_deck_path.write_text(json.dumps(cur_deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    _record_artifact("translated_deck", cur_deck_path, lang_code, str(cur_deck.get("aspect", "16:9")))
                    v_entry["source_status"] = "translated"
                except DeckTranslationError as exc:
                    raise BatchFactoryError(f"Translation to {lang_code!r} failed: {exc}") from exc
            elif translate and dry_run:
                v_entry["source_status"] = "planned_translation"
                v_entry["deck_path"] = str(sib)
                v_entry["slug"] = sib.stem
            else:
                v_entry["source_status"] = "missing_translation"
                v_entry["hint"] = f"python scripts/translate_deck.py {src_path} --to {lang_code} --out {sib}"

        if cur_deck is None or cur_deck_path is None:
            variants.append(v_entry)
            continue

        cur_slug = str(cur_deck["slug"])
        cur_aspect = str(cur_deck.get("aspect") or "16:9")
        v_entry["deck_path"] = str(cur_deck_path)
        v_entry["slug"] = cur_slug

        # 1. 9:16 Short cutdown
        short_deck: dict[str, Any] | None = None
        short_path: Path | None = None
        if include_short:
            slides = cur_deck.get("slides") or []
            if len(slides) < 2:
                v_entry["short_9x16"] = {"status": "skipped", "reason": "requires >= 2 slides for 9:16 cutdown"}
            else:
                short_deck = build_short_cutdown(cur_deck)
                short_path = (b_dir / f"{cur_slug}-short.json").resolve()
                if dry_run:
                    v_entry["short_9x16"] = {
                        "status": "planned",
                        "path": str(short_path),
                        "slides_count": len(short_deck["slides"]),
                        "aspect": "9:16",
                    }
                else:
                    short_path.parent.mkdir(parents=True, exist_ok=True)
                    short_path.write_text(json.dumps(short_deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    _record_artifact("short_deck", short_path, lang_code, "9:16")
                    v_entry["short_9x16"] = {
                        "status": "done",
                        "path": str(short_path),
                        "slides_count": len(short_deck["slides"]),
                        "aspect": "9:16",
                    }

        # 2. OpenTimelineIO (.otio) exports (main + short)
        if include_otio:
            otio_main_path = (b_dir / f"{cur_slug}.otio").resolve()
            if dry_run:
                v_entry["otio_main"] = {"status": "planned", "path": str(otio_main_path)}
            else:
                try:
                    res_o = export_otio(cur_deck_path, out_path=otio_main_path, overwrite=overwrite)
                    _record_artifact("otio_main", otio_main_path, lang_code, cur_aspect)
                    v_entry["otio_main"] = {
                        "status": "done",
                        "path": str(otio_main_path),
                        "timing_source": res_o["timing_source"],
                        "total_seconds": res_o["total_seconds"],
                    }
                except OTIOExportError as exc:
                    raise BatchFactoryError(f"OTIO export failed for {cur_slug}: {exc}") from exc

            if short_path is not None:
                otio_short_path = (b_dir / f"{cur_slug}-short.otio").resolve()
                if dry_run:
                    v_entry["otio_short"] = {"status": "planned", "path": str(otio_short_path)}
                else:
                    res_os = export_otio(short_path, out_path=otio_short_path, overwrite=overwrite)
                    _record_artifact("otio_short", otio_short_path, lang_code, "9:16")
                    v_entry["otio_short"] = {
                        "status": "done",
                        "path": str(otio_short_path),
                        "timing_source": res_os["timing_source"],
                        "total_seconds": res_os["total_seconds"],
                    }

        # 3. Deterministic offline Cover Cards (1280x720 + 1080x1920) & Remotion Thumbnail Props
        if include_thumbnails:
            try:
                props = build_thumbnail_props(deck=cur_deck)
            except ThumbnailError as exc:
                raise BatchFactoryError(f"Thumbnail props failed for {cur_slug}: {exc}") from exc
            t_props_path = (b_dir / f"{cur_slug}_thumbnail_props.json").resolve()
            t_16x9_path = (b_dir / f"{cur_slug}_cover_16x9.png").resolve()
            t_9x16_path = (b_dir / f"{cur_slug}_cover_9x16.png").resolve()
            if dry_run:
                v_entry["thumbnails"] = {
                    "status": "planned",
                    "props_path": str(t_props_path),
                    "cover_16x9": str(t_16x9_path),
                    "cover_9x16": str(t_9x16_path),
                }
            else:
                b_dir.mkdir(parents=True, exist_ok=True)
                t_props_path.write_text(json.dumps(props, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                render_cover_card_png(props, t_16x9_path, size=(1280, 720))
                render_cover_card_png(props, t_9x16_path, size=(1080, 1920))
                _record_artifact("thumbnail_props", t_props_path, lang_code, cur_aspect)
                _record_artifact("cover_16x9", t_16x9_path, lang_code, "16:9")
                _record_artifact("cover_9x16", t_9x16_path, lang_code, "9:16")
                v_entry["thumbnails"] = {
                    "status": "done",
                    "props_path": str(t_props_path),
                    "cover_16x9": str(t_16x9_path),
                    "cover_9x16": str(t_9x16_path),
                }

        # 4. Optional full MP4 render + Publish Pack (explicit opt-in)
        if render:
            cmd = [sys.executable, str(SCRIPTS_DIR / "build_deck.py"), str(cur_deck_path)]
            proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                tail = (proc.stderr or proc.stdout or "").strip()[-800:]
                raise BatchFactoryError(f"build_deck.py failed for {cur_slug} (exit {proc.returncode}): {tail}")
            v_entry["render"] = {"status": "done", "exit_code": 0}
        else:
            v_entry["render"] = {"status": "skipped", "reason": "render=False (opt-in)"}

        variants.append(v_entry)

    manifest_path = (b_dir / "batch_manifest.json").resolve()
    result: dict[str, Any] = {
        "ok": True,
        "dry_run": bool(dry_run),
        "source_slug": slug,
        "source_lang": src_lang,
        "source_deck": str(src_path),
        "requested_langs": target_langs,
        "batch_dir": str(b_dir),
        "manifest_path": str(manifest_path),
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "variants": variants,
        "artifacts": artifacts,
        "artifacts_count": len(artifacts),
    }

    if not dry_run:
        b_dir.mkdir(parents=True, exist_ok=True)
        tmp = manifest_path.with_suffix(".tmp.json")
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(manifest_path)

    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="DUP Presenter Multi-Lang Batch Factory (RU/EN + 9:16 Short + OTIO + Covers)")
    ap.add_argument("deck", help="Path to source deck JSON (e.g. decks/radar-pro.json)")
    ap.add_argument("--langs", default="", help="Comma-separated target languages (e.g. ru,en)")
    ap.add_argument("--no-short", action="store_true", help="Skip 9:16 Short cutdown generation")
    ap.add_argument("--no-otio", action="store_true", help="Skip OpenTimelineIO (.otio) export")
    ap.add_argument("--no-thumbnails", action="store_true", help="Skip offline PNG cover & thumbnail props")
    ap.add_argument("--translate", action="store_true", help="Auto-translate missing target languages via translate_deck.py")
    ap.add_argument("--offline-only", action="store_true", help="Force local Ollama only when --translate is enabled")
    ap.add_argument("--render", action="store_true", help="Also run full build_deck.py MP4 render per ready variant")
    ap.add_argument("--write", action="store_true", help="Execute and write artifacts + batch_manifest.json (default: dry-run)")
    ap.add_argument("--out-dir", default="", help="Optional custom output directory")
    args = ap.parse_args(argv)

    langs = [x.strip() for x in args.langs.split(",") if x.strip()] if args.langs else None
    try:
        res = run_batch_factory(
            args.deck,
            langs=langs,
            include_short=not args.no_short,
            include_otio=not args.no_otio,
            include_thumbnails=not args.no_thumbnails,
            translate=bool(args.translate),
            offline_only=bool(args.offline_only),
            render=bool(args.render),
            dry_run=not args.write,
            out_root=Path(args.out_dir) if args.out_dir else None,
        )
    except BatchFactoryError as exc:
        print(f"[batch_factory] ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
