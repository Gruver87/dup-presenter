#!/usr/bin/env python3
"""PyInstaller / portable entry for DUP Presenter (Windows).

No Chromium/Node inside the .exe - only Python orchestrator + console/CLI.
Full Remotion renders need host Node.js + npm deps + FFmpeg (doctor explains).

Usage (frozen or ``python scripts/portable_launcher.py``):
  (no args)              -> local web console (--open)
  console [...]          -> console_server
  mcp [...]              -> mcp_server
  build <deck.json> [...] -> build_deck
  draft [...]            -> draft_from_prompt
  doctor [deck.json]     -> host toolchain + optional deck_doctor
  selftest               -> load MCP tool catalog and exit
  --help / help          -> this help
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

VERSION_MARKER = ".portable_bundle_version"
CODE_DIRS = ("scripts", "skills", "schemas", "config")
CODE_FILES = ("docs/DECK_SCHEMA.md",)
DATA_DIRS = ("decks",)
WRITABLE = ("out", "work", "public")


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")


def _meipass() -> Path:
    return Path(getattr(sys, "_MEIPASS", ""))


def _exe_dir() -> Path:
    if _frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _bundle_src() -> Path:
    if _frozen():
        return _meipass()
    return Path(__file__).resolve().parent.parent


def _read_pkg_version() -> str:
    try:
        from dup_presenter import __version__

        return str(__version__)
    except Exception:
        return "0.0.0-dev"


def ensure_home() -> Path:
    """Writable checkout-shaped home next to the .exe (or repo root when not frozen)."""
    home = _exe_dir() / "home" if _frozen() else _bundle_src()
    if not _frozen():
        os.environ.setdefault("DUP_PRESENTER_HOME", str(home.resolve()))
        return home.resolve()

    src = _bundle_src()
    home.mkdir(parents=True, exist_ok=True)
    marker = home / VERSION_MARKER
    ver = _read_pkg_version()
    current = marker.read_text(encoding="utf-8").strip() if marker.is_file() else ""
    if current != ver or not (home / "scripts" / "mcp_server.py").is_file():
        for rel in CODE_DIRS:
            s = src / rel
            if not s.is_dir():
                continue
            d = home / rel
            if d.exists():
                shutil.rmtree(d)
            shutil.copytree(s, d)
        for rel in CODE_FILES:
            s = src / rel
            if not s.is_file():
                continue
            d = home / rel
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)
        for rel in DATA_DIRS:
            s = src / rel
            if not s.is_dir():
                continue
            for f in sorted(s.rglob("*")):
                if not f.is_file():
                    continue
                dst = home / rel / f.relative_to(s)
                if not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dst)
        marker.write_text(ver + "\n", encoding="utf-8")
    for rel in WRITABLE:
        (home / rel).mkdir(parents=True, exist_ok=True)
    os.environ["DUP_PRESENTER_HOME"] = str(home.resolve())
    return home.resolve()


def _scripts_on_path(home: Path) -> None:
    sdir = str(home / "scripts")
    if sdir not in sys.path:
        sys.path.insert(0, sdir)
    os.chdir(home)


def _which(cmd: str) -> str | None:
    from shutil import which

    return which(cmd)


def host_doctor() -> dict:
    """Host toolchain probe - not PASS / soak. No Node/Chromium inside the .exe."""
    node = _which("node")
    npm = _which("npm")
    ffmpeg = _which("ffmpeg")
    ffprobe = _which("ffprobe")
    home = Path(os.environ.get("DUP_PRESENTER_HOME") or ".")
    nm = (home / "node_modules").is_dir() or (_exe_dir() / "node_modules").is_dir()
    report = {
        "ok": True,
        "ready": False,
        "python": sys.version.split()[0],
        "frozen": _frozen(),
        "home": str(home),
        "node": node or "",
        "npm": npm or "",
        "ffmpeg": ffmpeg or "",
        "ffprobe": ffprobe or "",
        "node_modules": nm,
        "hints": [],
        "honesty": "Portable .exe is orchestrator+console only - Remotion/Chromium stay on the host. Not PASS.",
    }
    if not node:
        report["hints"].append("Install Node.js 22 LTS for Remotion renders (preview_stills / --render).")
        report["ok"] = False
    if node and not nm:
        report["hints"].append(
            "Node found but node_modules missing - clone the repo and run npm ci, "
            "or use Docker ghcr.io/gruver87/dup-presenter:full for renders."
        )
    if not ffmpeg:
        report["hints"].append("Install FFmpeg on PATH for encode / loudnorm / Media QA.")
    return report


def _print_host_doctor(rep: dict) -> None:
    print("DUP Presenter portable doctor (host toolchain)")
    print(f"  python={rep['python']} frozen={rep['frozen']}")
    print(f"  home={rep['home']}")
    print(f"  node={rep['node'] or 'MISSING'}")
    print(f"  npm={rep['npm'] or 'MISSING'}")
    print(f"  ffmpeg={rep['ffmpeg'] or 'MISSING'}")
    print(f"  ffprobe={rep['ffprobe'] or 'MISSING'}")
    print(f"  node_modules={'yes' if rep['node_modules'] else 'no'}")
    for h in rep.get("hints") or []:
        print(f"  hint: {h}")
    print(f"  honesty: {rep.get('honesty')}")
    print(f"  ready={rep.get('ready')} ok_host={rep.get('ok')}")


def cmd_help() -> int:
    print(__doc__ or "")
    print("Examples:")
    print("  dup-presenter.exe")
    print("  dup-presenter.exe doctor")
    print("  dup-presenter.exe doctor decks/windows-quickstart.json")
    print("  dup-presenter.exe draft \"SaaS launch in 90s\" --lang en --mode template --write")
    print("  dup-presenter.exe build decks/windows-quickstart.json --preview-stills --offline-only")
    print("  dup-presenter.exe build decks/windows-quickstart.json --render --draft --offline-only")
    print("  dup-presenter.exe mcp --selftest")
    print("  dup-presenter.exe console --open --port 8790")
    return 0


def _run_module_main(main_fn, argv: list[str]) -> int:
    """Call mains that read ``sys.argv`` (console_server / build_deck)."""
    old = sys.argv[:]
    try:
        sys.argv = [old[0] if old else "dup-presenter", *argv]
        return int(main_fn() or 0)
    finally:
        sys.argv = old


def cmd_console(argv: list[str]) -> int:
    import console_server

    # Default: open browser when launched with no extra flags from double-click path.
    if not argv:
        argv = ["--open"]
    return _run_module_main(console_server.main, argv)


def cmd_mcp(argv: list[str]) -> int:
    import mcp_server

    return int(mcp_server.main(argv) or 0)


def cmd_build(argv: list[str]) -> int:
    import build_deck

    return _run_module_main(build_deck.main, argv)


def cmd_draft(argv: list[str]) -> int:
    import draft_from_prompt

    return int(draft_from_prompt.main(argv) or 0)


def cmd_doctor(argv: list[str]) -> int:
    rep = host_doctor()
    _print_host_doctor(rep)
    deck = ""
    overwrite = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in {"--overwrite", "-o"}:
            overwrite = True
        elif not a.startswith("-") and not deck:
            deck = a
        i += 1
    if not deck:
        return 0 if rep.get("ok") else 1
    from deck_doctor import load_and_diagnose

    path = Path(deck)
    if not path.is_file():
        alt = Path(os.environ["DUP_PRESENTER_HOME"]) / deck
        path = alt if alt.is_file() else path
    report = load_and_diagnose(path, overwrite=overwrite)
    print("")
    print(f"deck_doctor: {path}")
    print(f"  ok={report.get('ok')} errors={len(report.get('errors') or [])} warnings={len(report.get('warnings') or [])}")
    for e in (report.get("errors") or [])[:12]:
        print(f"  error: {e}")
    for w in (report.get("warnings") or [])[:8]:
        print(f"  warn: {w}")
    est = report.get("estimates") or {}
    if est:
        print(f"  estimates: {est}")
    return 0 if report.get("ok") else 1


def cmd_selftest(argv: list[str]) -> int:
    # Prefer mcp --selftest; also allow bare selftest.
    return cmd_mcp(["--selftest", *argv])


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    home = ensure_home()
    _scripts_on_path(home)

    if not args or args[0] in {"--help", "-h", "help"}:
        if args and args[0] in {"--help", "-h", "help"}:
            return cmd_help()
        # Double-click -> console
        _print_host_doctor(host_doctor())
        print("")
        print("Starting local console (Remotion not required for UI)...")
        return cmd_console([])

    cmd = args[0]
    rest = args[1:]
    if cmd in {"console", "ui", "studio"}:
        return cmd_console(rest)
    if cmd in {"mcp", "server"}:
        return cmd_mcp(rest)
    if cmd in {"build", "build_deck", "render"}:
        return cmd_build(rest)
    if cmd in {"draft", "draft_from_prompt"}:
        return cmd_draft(rest)
    if cmd in {"doctor", "host-doctor"}:
        return cmd_doctor(rest)
    if cmd in {"selftest", "self-test"}:
        return cmd_selftest(rest)

    # Unknown first token: if it looks like a flag for console, pass through;
    # if it looks like a deck path, treat as build.
    if cmd.endswith(".json") or cmd.startswith("decks/"):
        return cmd_build(args)
    if cmd.startswith("-"):
        return cmd_console(args)
    print(f"Unknown command: {cmd!r}", file=sys.stderr)
    cmd_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
