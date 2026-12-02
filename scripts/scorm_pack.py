"""Minimal SCORM 1.2 content package around a Presenter master MP4 (training vertical).

Writes ``imsmanifest.xml`` + an HTML wrapper that plays the MP4. Fail-closed if the
source MP4 is missing. Not a full LMS authoring suite — honest minimal embed pack.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent


class ScormPackError(RuntimeError):
    """Fail-closed SCORM pack error."""


def _html_player(title: str, mp4_name: str) -> str:
    safe_title = escape(title)
    safe_mp4 = escape(mp4_name)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>{safe_title}</title>
  <style>
    body {{ margin:0; background:#0b0f14; color:#e8eef5; font-family: system-ui, sans-serif; }}
    main {{ max-width: 1100px; margin: 0 auto; padding: 24px; }}
    video {{ width: 100%; background: #000; border-radius: 8px; }}
    h1 {{ font-size: 1.25rem; font-weight: 600; }}
  </style>
</head>
<body>
  <main>
    <h1>{safe_title}</h1>
    <video controls playsinline src="{safe_mp4}"></video>
  </main>
  <script>
    // SCORM 1.2 LMS API discovery (best-effort; silent if no LMS)
    function findAPI(win) {{
      var attempts = 0;
      while (win && attempts < 10) {{
        if (win.API) return win.API;
        if (win.parent && win.parent === win) break;
        win = win.parent;
        attempts++;
      }}
      return null;
    }}
    var api = findAPI(window);
    var video = document.querySelector("video");
    if (api) {{
      try {{ api.LMSInitialize(""); api.LMSSetValue("cmi.core.lesson_status", "incomplete"); api.LMSCommit(""); }} catch (e) {{}}
      // Complete only when the learner finishes the video — not on tab close after 1s.
      if (video) {{
        video.addEventListener("ended", function () {{
          try {{
            api.LMSSetValue("cmi.core.lesson_status", "completed");
            api.LMSCommit("");
            api.LMSFinish("");
          }} catch (e) {{}}
        }});
      }}
      window.addEventListener("beforeunload", function () {{
        try {{ api.LMSCommit(""); api.LMSFinish(""); }} catch (e) {{}}
      }});
    }}
  </script>
</body>
</html>
"""


def _manifest(title: str, org_id: str = "ORG-DUP") -> str:
    safe = escape(title)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<manifest identifier="MANIFEST-DUP-PRESENTER" version="1.0"
  xmlns="http://www.imsproject.org/xsd/imscp_rootv1p1p2"
  xmlns:adlcp="http://www.adlnet.org/xsd/adlcp_rootv1p2"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xsi:schemaLocation="http://www.imsproject.org/xsd/imscp_rootv1p1p2 imscp_rootv1p1p2.xsd
    http://www.adlnet.org/xsd/adlcp_rootv1p2 adlcp_rootv1p2.xsd">
  <metadata>
    <schema>ADL SCORM</schema>
    <schemaversion>1.2</schemaversion>
  </metadata>
  <organizations default="{org_id}">
    <organization identifier="{org_id}">
      <title>{safe}</title>
      <item identifier="ITEM-1" identifierref="RES-1">
        <title>{safe}</title>
      </item>
    </organization>
  </organizations>
  <resources>
    <resource identifier="RES-1" type="webcontent" adlcp:scormtype="sco" href="index.html">
      <file href="index.html"/>
      <file href="content.mp4"/>
    </resource>
  </resources>
</manifest>
"""


def build_scorm_pack(
    mp4_path: Path,
    *,
    title: str,
    out_dir: Path | None = None,
    zip_pack: bool = True,
) -> dict[str, Any]:
    """Create a SCORM 1.2 folder (and optional zip) embedding ``mp4_path`` as content.mp4."""
    src = Path(mp4_path)
    if not src.is_file() or src.stat().st_size < 10_000:
        raise ScormPackError(f"master mp4 missing or too small: {src}")
    clean_title = " ".join(str(title or "").split()).strip() or src.stem
    dest = Path(out_dir) if out_dir else (ROOT / "out" / "scorm" / src.stem)
    dest = dest.resolve()
    # Refuse deleting arbitrary trees outside out/scorm (caller-supplied out_dir).
    scorm_root = (ROOT / "out" / "scorm").resolve()
    try:
        dest.relative_to(scorm_root)
    except ValueError as exc:
        raise ScormPackError(
            f"out_dir must be under {scorm_root}; refusing rmtree outside pack root: {dest}"
        ) from exc
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    shutil.copy2(src, dest / "content.mp4")
    (dest / "index.html").write_text(_html_player(clean_title, "content.mp4"), encoding="utf-8")
    (dest / "imsmanifest.xml").write_text(_manifest(clean_title), encoding="utf-8")
    meta = {
        "ok": True,
        "schema": "dup-scorm-pack/1",
        "title": clean_title,
        "scorm": "1.2",
        "honesty": "minimal SCORM 1.2 SCO; XSD schemas not packaged; completion on video ended",
        "dir": str(dest.relative_to(ROOT)).replace("\\", "/") if dest.is_relative_to(ROOT) else str(dest),
        "files": ["imsmanifest.xml", "index.html", "content.mp4"],
    }
    (dest / "pack_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    zip_path = None
    if zip_pack:
        # Stems with dots (foo.bar) must not become foo.zip — use explicit .zip suffix.
        zip_path = dest.parent / f"{dest.name}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name in ("imsmanifest.xml", "index.html", "content.mp4", "pack_meta.json"):
                zf.write(dest / name, arcname=name)
        meta["zip"] = (
            str(zip_path.relative_to(ROOT)).replace("\\", "/")
            if zip_path.is_relative_to(ROOT)
            else str(zip_path)
        )
    return meta
