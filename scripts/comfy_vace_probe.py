"""Probe local ComfyUI and print Wan VACE free-path readiness (no silent queue).

Usage:
  python scripts/comfy_vace_probe.py
  python scripts/comfy_vace_probe.py --handoff
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from comfyui_adapter import probe_comfyui  # noqa: E402

HANDOFF = ROOT / "work" / "comfy_vace_handoff.json"
STUB = ROOT / "workflows" / "comfy_wan_vace_control_stub.json"
CONTROL_MP4 = ROOT / "public" / "cinema" / "generated" / "skeleton_wrap" / "control_depth_16fps.mp4"
L4 = ROOT / "public" / "cinema" / "silicon_inside" / "layers" / "L4_beauty.png"


def main() -> int:
    ap = argparse.ArgumentParser(description="ComfyUI Wan VACE readiness probe")
    ap.add_argument("--handoff", action="store_true", help="Pretty-print work/comfy_vace_handoff.json")
    args = ap.parse_args()

    st = probe_comfyui()
    assets = {
        "L4_beauty": L4.is_file(),
        "control_depth_mp4": CONTROL_MP4.is_file(),
        "handoff_json": HANDOFF.is_file(),
        "workflow_stub": STUB.is_file(),
    }
    # Honest: workflow stub + assets ≠ verified live Wan run (needs CUDA Comfy + real queue).
    verified_live = False
    report = {
        "schema": "dup-comfy-vace-probe/1",
        "verified_live": verified_live,
        "comfy": st,
        "assets": assets,
        "workflow_stub": str(STUB.relative_to(ROOT)).replace("\\", "/") if STUB.is_file() else None,
        "honesty": (
            "Handoff/stub/assets can be ready while verified_live=false. "
            "Do not claim Wan VACE PASS until a real MP4 is queued on CUDA ComfyUI."
        ),
        "next": (
            "Start ComfyUI :8188 on NVIDIA → Load Template Wan2.1 VACE Control Video "
            "→ wire L4 + control_depth_16fps.mp4 → paste positive from handoff → save MP4 to public/cinema/generated/"
            if not st.get("available")
            else "Comfy up — load workflows/comfy_wan_vace_control_stub.json or official VACE template; verified_live stays false until operator confirms output MP4"
        ),
        "cost": "$0 local GPU after one-time Wan-2.1 weight download; Intel-only is not a VACE SLA",
    }
    status_path = ROOT / "work" / "comfy_vace_status.json"
    status_path.parent.mkdir(parents=True, exist_ok=True)
    status_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("status →", status_path)
    if args.handoff and HANDOFF.is_file():
        print("--- handoff ---")
        print(HANDOFF.read_text(encoding="utf-8"))
    ready_assets = all(assets.values())
    # Exit 0 when assets+stub exist (operator can work offline); 1 only if assets incomplete AND Comfy down.
    if not st.get("available") and not ready_assets:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
