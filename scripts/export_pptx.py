"""Deck JSON → editable PPTX twin (stdlib zip/XML, fail-closed).

Complements ``office_deck.deck_from_pptx`` (import). Export is text-first:
title / subtitle / bullets on the slide; ``voice_text`` in speaker notes.
Not a pixel-perfect Remotion port — an office twin for review / handoff.

Usage:
  python scripts/export_pptx.py decks/saas-product-demo.json
  python scripts/export_pptx.py decks/saas-product-demo.json --out out/saas-product-demo.pptx
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from build_deck import validate_deck  # noqa: E402

NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"


class PptxExportError(ValueError):
    """Fail-closed PPTX export error."""


def _slide_lines(slide: dict[str, Any]) -> tuple[str, list[str], str]:
    title = str(slide.get("title") or slide.get("tag") or "Slide").strip() or "Slide"
    body: list[str] = []
    sub = str(slide.get("subtitle") or "").strip()
    if sub:
        body.append(sub)
    for b in slide.get("bullets") or []:
        if isinstance(b, dict):
            t = str(b.get("title") or "").strip()
            d = str(b.get("desc") or "").strip()
            line = f"{t} — {d}".strip(" —") if t or d else ""
        else:
            line = str(b).strip()
        if line:
            body.append(line)
    for k in slide.get("kpis") or []:
        if isinstance(k, dict):
            line = f"{k.get('value', '')} · {k.get('label', '')}".strip(" ·")
            if line:
                body.append(line)
    voice = str(slide.get("voice_text") or "").strip()
    return title[:200], body[:12], voice[:4000]


def _tx_body(paragraphs: list[tuple[str, bool]], *, sz: int = 2800) -> str:
    """Build ``a:txBody`` with bold first line optional."""
    parts: list[str] = []
    for text, bold in paragraphs:
        b_attr = ' b="1"' if bold else ""
        parts.append(
            f'<a:p><a:pPr marL="0" indent="0"/><a:r><a:rPr lang="en-US" sz="{sz}"{b_attr} dirty="0"/>'
            f"<a:t>{escape(text)}</a:t></a:r></a:p>"
        )
    if not parts:
        parts.append("<a:p><a:endParaRPr lang=\"en-US\"/></a:p>")
    return (
        f'<p:txBody xmlns:a="{NS_A}" xmlns:p="{NS_P}">'
        f'<a:bodyPr wrap="square" lIns="91440" tIns="45720" rIns="91440" bIns="45720"/>'
        f"<a:lstStyle/>{''.join(parts)}</p:txBody>"
    )


def _slide_xml(title: str, body: list[str]) -> str:
    paras: list[tuple[str, bool]] = [(title, True)]
    for line in body:
        paras.append((line, False))
    # Two shapes: title box + body box (title only in first shape for clearer editing).
    title_body = _tx_body([(title, True)], sz=3200)
    body_paras = [(line, False) for line in body] or [(" ", False)]
    content_body = _tx_body(body_paras, sz=1800)
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">
  <p:cSld>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>
      <a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>
        <p:spPr>
          <a:xfrm><a:off x="457200" y="274638"/><a:ext cx="8229600" cy="1143000"/></a:xfrm>
          <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
        </p:spPr>
        {title_body}
      </p:sp>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="3" name="Content"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>
        <p:spPr>
          <a:xfrm><a:off x="457200" y="1600200"/><a:ext cx="8229600" cy="4572000"/></a:xfrm>
          <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
        </p:spPr>
        {content_body}
      </p:sp>
    </p:spTree>
  </p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sld>
"""


def _notes_xml(voice: str) -> str:
    text = voice or "(no voice_text)"
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:notes xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">
  <p:cSld>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="2" name="Notes"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>
        <p:spPr/>
        <p:txBody><a:bodyPr/><a:lstStyle/>
          <a:p><a:r><a:rPr lang="en-US" sz="1200"/><a:t>{escape(text)}</a:t></a:r></a:p>
        </p:txBody>
      </p:sp>
    </p:spTree>
  </p:cSld>
</p:notes>
"""


def _theme_xml() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="{NS_A}" name="DUP Presenter">
  <a:themeElements>
    <a:clrScheme name="DUP">
      <a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>
      <a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="1E293B"/></a:dk2>
      <a:lt2><a:srgbClr val="F8FAFC"/></a:lt2>
      <a:accent1><a:srgbClr val="2563EB"/></a:accent1>
      <a:accent2><a:srgbClr val="0EA5E9"/></a:accent2>
      <a:accent3><a:srgbClr val="10B981"/></a:accent3>
      <a:accent4><a:srgbClr val="F59E0B"/></a:accent4>
      <a:accent5><a:srgbClr val="8B5CF6"/></a:accent5>
      <a:accent6><a:srgbClr val="EC4899"/></a:accent6>
      <a:hlink><a:srgbClr val="2563EB"/></a:hlink>
      <a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="DUP">
      <a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>
      <a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>
    </a:fontScheme>
    <a:fmtScheme name="DUP">
      <a:fillStyleLst>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
      </a:fillStyleLst>
      <a:lnStyleLst>
        <a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
        <a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
        <a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>
      </a:lnStyleLst>
      <a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle>
        <a:effectStyle><a:effectLst/></a:effectStyle>
        <a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>
      <a:bgFillStyleLst>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
        <a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
      </a:bgFillStyleLst>
    </a:fmtScheme>
  </a:themeElements>
</a:theme>
"""


def _master_xml() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">
  <p:cSld>
    <p:bg><p:bgPr><a:solidFill><a:schemeClr val="lt1"/></a:solidFill></p:bgPr></p:bg>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
    </p:spTree>
  </p:cSld>
  <p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2"
    accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
  <p:sldLayoutIdLst>
    <p:sldLayoutId id="2147483649" r:id="rId1"/>
  </p:sldLayoutIdLst>
</p:sldMaster>
"""


def _layout_xml() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}" type="blank" preserve="1">
  <p:cSld name="Blank">
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
    </p:spTree>
  </p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>
"""


def deck_to_pptx(deck: dict[str, Any], out_path: Path | str) -> dict[str, Any]:
    """Write an editable PPTX twin for ``deck``. Validates schema (no asset check)."""
    if not isinstance(deck, dict):
        raise PptxExportError("deck must be a JSON object")
    validate_deck(deck, check_assets=False)
    slides = deck.get("slides")
    if not isinstance(slides, list) or not slides:
        raise PptxExportError("deck.slides must be a non-empty list")
    out = Path(out_path)
    if out.suffix.lower() != ".pptx":
        raise PptxExportError(f"out path must end with .pptx, got {out.suffix!r}")
    out.parent.mkdir(parents=True, exist_ok=True)

    n = len(slides)
    ct_overrides = [
        '<Override PartName="/ppt/presentation.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
    ]
    for i in range(1, n + 1):
        ct_overrides.append(
            f'<Override PartName="/ppt/slides/slide{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        )
        ct_overrides.append(
            f'<Override PartName="/ppt/notesSlides/notesSlide{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>'
        )
    content_types = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Types xmlns="{NS_CT}">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        + "".join(ct_overrides)
        + "</Types>"
    )

    sld_id_lst = "".join(
        f'<p:sldId id="{256 + i}" r:id="rId{i}"/>' for i in range(1, n + 1)
    )
    presentation = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"
  saveSubsetFonts="1" autoCompressPictures="0">
  <p:sldMasterIdLst>
    <p:sldMasterId id="2147483648" r:id="rId{n + 1}"/>
  </p:sldMasterIdLst>
  <p:sldIdLst>{sld_id_lst}</p:sldIdLst>
  <p:sldSz cx="9144000" cy="6858000" type="screen4x3"/>
  <p:notesSz cx="6858000" cy="9144000"/>
</p:presentation>
"""

    pres_rels = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Relationships xmlns="{NS_REL}">'
        + "".join(
            f'<Relationship Id="rId{i}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
            f'Target="slides/slide{i}.xml"/>'
            for i in range(1, n + 1)
        )
        + f'<Relationship Id="rId{n + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" '
        'Target="slideMasters/slideMaster1.xml"/>'
        + f'<Relationship Id="rId{n + 2}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" '
        'Target="theme/theme1.xml"/>'
        + "</Relationships>"
    )

    root_rels = f"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="{NS_REL}">
  <Relationship Id="rId1"
    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    Target="ppt/presentation.xml"/>
</Relationships>
"""

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("ppt/presentation.xml", presentation)
        z.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        z.writestr("ppt/theme/theme1.xml", _theme_xml())
        z.writestr("ppt/slideMasters/slideMaster1.xml", _master_xml())
        z.writestr(
            "ppt/slideMasters/_rels/slideMaster1.xml.rels",
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<Relationships xmlns="{NS_REL}">'
            f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" '
            f'Target="../slideLayouts/slideLayout1.xml"/>'
            f'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" '
            f'Target="../theme/theme1.xml"/>'
            f"</Relationships>",
        )
        z.writestr("ppt/slideLayouts/slideLayout1.xml", _layout_xml())
        z.writestr(
            "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<Relationships xmlns="{NS_REL}">'
            f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" '
            f'Target="../slideMasters/slideMaster1.xml"/>'
            f"</Relationships>",
        )
        for i, slide in enumerate(slides, start=1):
            if not isinstance(slide, dict):
                raise PptxExportError(f"slides[{i - 1}] must be an object")
            title, body, voice = _slide_lines(slide)
            z.writestr(f"ppt/slides/slide{i}.xml", _slide_xml(title, body))
            z.writestr(
                f"ppt/slides/_rels/slide{i}.xml.rels",
                f'<?xml version="1.0" encoding="UTF-8"?>'
                f'<Relationships xmlns="{NS_REL}">'
                f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" '
                f'Target="../slideLayouts/slideLayout1.xml"/>'
                f'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" '
                f'Target="../notesSlides/notesSlide{i}.xml"/>'
                f"</Relationships>",
            )
            z.writestr(f"ppt/notesSlides/notesSlide{i}.xml", _notes_xml(voice))
            z.writestr(
                f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels",
                f'<?xml version="1.0" encoding="UTF-8"?>'
                f'<Relationships xmlns="{NS_REL}">'
                f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
                f'Target="../slides/slide{i}.xml"/>'
                f"</Relationships>",
            )

    return {
        "ok": True,
        "slug": str(deck.get("slug") or out.stem),
        "slides": n,
        "path": str(out).replace("\\", "/"),
        "bytes": out.stat().st_size,
        "schema": "dup-pptx-export/1",
        "honesty": "text twin — not Remotion layout parity",
    }


def export_deck_pptx(
    deck_path: Path | str,
    *,
    out: Path | str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    p = Path(deck_path)
    if not p.is_absolute():
        p = (ROOT / p).resolve()
    if not p.is_file():
        raise PptxExportError(f"deck not found: {p}")
    try:
        deck = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PptxExportError(f"cannot read deck: {exc}") from exc
    slug = str(deck.get("slug") or p.stem)
    dest = Path(out) if out else (ROOT / "out" / f"{slug}.pptx")
    if not dest.is_absolute():
        dest = (ROOT / dest).resolve()
    if dest.is_file() and not overwrite:
        raise PptxExportError(f"exists: {dest}; pass overwrite=true")
    return deck_to_pptx(deck, dest)


def main() -> int:
    ap = argparse.ArgumentParser(description="Export Presenter deck → editable PPTX twin")
    ap.add_argument("deck", help="Path to decks/<slug>.json")
    ap.add_argument("--out", default="", help="Output .pptx (default out/<slug>.pptx)")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    try:
        res = export_deck_pptx(args.deck, out=args.out or None, overwrite=bool(args.overwrite))
    except PptxExportError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
