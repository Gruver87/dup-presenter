"""Presentation export pack — script / chapters / caption QA (free/CPU).

Builds speaker script + caption metrics from deck or deck_resolved.
Chapters reuse publish_pack logic when resolved is available.

Usage:
    python scripts/present_pack.py decks/showcase-before-after.json
    python scripts/present_pack.py --resolved src/generated/deck_resolved.json --write
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

SCHEMA = "dup-presenter.present_pack.v1"
CPS_SOFT = 18.0


def caption_qa_from_slides(slides: list[dict[str, Any]]) -> dict[str, Any]:
    issues: list[str] = []
    rows: list[dict[str, Any]] = []
    for idx, s in enumerate(slides):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or f"s{idx}")
        text = str(s.get("voice_text") or "").strip()
        dur = s.get("duration_sec")
        cps = None
        if text and isinstance(dur, (int, float)) and float(dur) > 0:
            cps = round(len(text) / float(dur), 2)
            if cps > CPS_SOFT:
                issues.append(f"{sid}: CPS {cps} > {CPS_SOFT}")
        # line length heuristic for burned captions
        if text and len(text) > 120 and " " in text:
            longest = max(len(p) for p in text.replace(". ", ".\n").split("\n"))
            if longest > 72:
                issues.append(f"{sid}: long caption run ~{longest} chars")
        rows.append({"id": sid, "chars": len(text), "duration_sec": dur, "cps": cps})
    return {"ok": len(issues) == 0, "issues": issues, "slides": rows}


def build_script(deck: dict[str, Any]) -> str:
    lines = [
        f"# Speaker script — {deck.get('slug')}",
        "",
        f"Lang: {deck.get('lang')} · Theme: {deck.get('theme')} · Aspect: {deck.get('aspect') or '16:9'}",
        "",
        "_Auto-generated. Not Media QA. ready=false._",
        "",
    ]
    for idx, s in enumerate(deck.get("slides") or []):
        if not isinstance(s, dict):
            continue
        sid = s.get("id") or f"s{idx}"
        lines.append(f"## {sid} — {s.get('title') or sid}")
        lines.append("")
        lines.append(f"*Type:* `{s.get('type')}`")
        lines.append("")
        voice = str(s.get("voice_text") or "").strip()
        if not voice and s.get("type") == "cinema_stage":
            turns = (s.get("cinema_stage") or {}).get("turns") or []
            for t in turns:
                if isinstance(t, dict):
                    lines.append(f"- **{t.get('actor')}:** {t.get('text')}")
            lines.append("")
        else:
            lines.append(voice or "_(no voice_text)_")
            lines.append("")
    return "\n".join(lines)


def _chapters_from_slides(slides: list[Any]) -> list[dict[str, Any]]:
    chapters: list[dict[str, Any]] = []
    running = 0.0
    for idx, s in enumerate(slides):
        if not isinstance(s, dict):
            continue
        start_s = 0.0 if idx == 0 else float(s.get("start_sec", running))
        title = " ".join(str(s.get("title") or s.get("tag") or s.get("id") or f"s{idx}").split())
        chapters.append(
            {
                "id": s.get("id"),
                "title": title,
                "start_sec": round(start_s, 2),
            }
        )
        running = start_s + float(s.get("duration_sec") or 0.0)
    return chapters


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_pdf(deck: dict[str, Any], dest: Path) -> dict[str, Any]:
    """Deterministic text PDF (stdlib only — no reportlab). Fail-closed if no titles."""
    slides = [s for s in (deck.get("slides") or []) if isinstance(s, dict)]
    if not slides:
        return {"ok": False, "reason_codes": ["present.pdf_frames_missing"], "error": "no slides"}
    if any(not str(s.get("title") or "").strip() for s in slides):
        return {"ok": False, "reason_codes": ["present.pdf_frames_missing"], "error": "slide missing title"}
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Minimal PDF 1.4: one page per slide, Helvetica, fixed metadata (no wall-clock).
    page_w, page_h = 595, 842  # A4 points
    objects: list[bytes] = []

    def add_obj(payload: bytes) -> int:
        objects.append(payload)
        return len(objects)

    # 1: catalog, 2: pages tree filled later, 3: font
    add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    pages_obj_idx = add_obj(b"")  # placeholder
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids: list[int] = []
    for idx, s in enumerate(slides):
        title = str(s.get("title") or s.get("id"))
        meta = f"slide {s.get('id')} · type {s.get('type')} · {idx + 1}/{len(slides)}"
        voice = str(s.get("voice_text") or "").strip()
        if not voice and s.get("type") == "cinema_stage":
            turns = (s.get("cinema_stage") or {}).get("turns") or []
            voice = " | ".join(
                f"{t.get('actor')}: {t.get('text')}" for t in turns if isinstance(t, dict)
            )
        lines = [title, meta, ""] + _wrap(voice or "(no voice_text)", 80)
        # Build content stream (y from top)
        y = page_h - 72
        cmds = ["BT", "/F1 16 Tf", f"50 {y} Td", f"({_pdf_escape(lines[0][:120])}) Tj"]
        y_delta = 22
        cmds += ["0 -22 Td", "/F1 11 Tf"]
        for line in lines[1:]:
            cmds.append(f"({_pdf_escape(line[:120])}) Tj")
            cmds.append("0 -14 Td")
            y_delta += 14
            if y_delta > page_h - 120:
                break
        cmds.append("ET")
        stream = "\n".join(cmds).encode("latin-1", errors="replace")
        content_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
        page_id = add_obj(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w} {page_h}] "
                f"/Contents {content_id} 0 R /Resources << /Font << /F1 3 0 R >> >> >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_obj_idx - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    )
    # Assemble file with xref
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    dest.write_bytes(bytes(out))
    return {"ok": True, "path": str(dest), "pages": len(slides), "bytes": dest.stat().st_size}


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        trial = (" ".join(cur + [w])).strip()
        if len(trial) <= width:
            cur.append(w)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines or [""]


def build_present_pack(deck: dict[str, Any], *, resolved: dict[str, Any] | None = None) -> dict[str, Any]:
    slides = (resolved or deck).get("slides") or deck.get("slides") or []
    if not isinstance(slides, list):
        slides = []
    cap = caption_qa_from_slides(slides)
    chapters = _chapters_from_slides(slides)
    return {
        "schema": SCHEMA,
        "ok": bool(cap["ok"]),
        "ready": False,
        "slug": deck.get("slug") or (resolved or {}).get("slug"),
        "script_md": build_script(deck),
        "caption_qa": cap,
        "chapters": chapters,
        "honesty": "Present pack is docs/export aid — not PASS/soak",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("deck", nargs="?", type=Path, default=None)
    parser.add_argument("--resolved", type=Path, default=None)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--pdf", action="store_true", help="Also write out/<slug>_present.pdf via reportlab")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    deck: dict[str, Any] = {}
    resolved = None
    if args.resolved:
        rp = args.resolved if args.resolved.is_absolute() else ROOT / args.resolved
        resolved = json.loads(rp.read_text(encoding="utf-8"))
        deck = {"slug": resolved.get("slug"), "lang": resolved.get("lang"), "theme": resolved.get("theme"), "slides": resolved.get("slides")}
    if args.deck:
        dp = args.deck if args.deck.is_absolute() else ROOT / args.deck
        deck = json.loads(dp.read_text(encoding="utf-8"))
    if not deck:
        print("FAIL: provide deck and/or --resolved", file=sys.stderr)
        return 2
    pack = build_present_pack(deck, resolved=resolved)
    slug = pack.get("slug") or "deck"
    if args.write or args.pdf:
        out = ROOT / "out"
        out.mkdir(parents=True, exist_ok=True)
        if args.write:
            script_p = out / f"{slug}_speaker_script.md"
            meta_p = out / f"{slug}_present_pack.json"
            script_p.write_text(pack["script_md"], encoding="utf-8")
            meta = {k: v for k, v in pack.items() if k != "script_md"}
            meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {script_p.name} {meta_p.name}")
        if args.pdf:
            pdf_rep = write_pdf(deck, out / f"{slug}_present.pdf")
            pack["pdf"] = pdf_rep
            if not pdf_rep.get("ok"):
                print(f"FAIL pdf: {pdf_rep}", file=sys.stderr)
                return 1
            print(f"wrote {Path(pdf_rep['path']).name} pages={pdf_rep['pages']}")
    if args.json:
        print(json.dumps({k: v for k, v in pack.items() if k != "script_md"}, ensure_ascii=False, indent=2))
    else:
        print(
            f"present_pack ok={pack['ok']} caption_issues={len(pack['caption_qa']['issues'])} "
            f"chapters={len(pack['chapters'])}"
        )
        for iss in pack["caption_qa"]["issues"][:8]:
            print(f"  soft {iss}")
    return 0 if pack["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
