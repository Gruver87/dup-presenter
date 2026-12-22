"""Fail-closed cinema preflight. Refuse before any paid or long GPU render.

Cinema profile (docs/VISUAL_CONTRACT.md) needs native 1920x1080 footage.
LTX 768x512 and SVD 1024x576 are draft only. Wan 2.2 I2V A14B needs about
80 GB VRAM without offload; FP8, CPU offload, or a smaller card is a refuse,
not a workaround.

Usage:
    python scripts/cinema_preflight.py --profile cinema --model ltx --width 768 --height 512
    python scripts/cinema_preflight.py --profile cinema --model wan22-a14b --vram-gb 48 --ram-gb 50 --precision fp8
"""
from __future__ import annotations

import argparse
import json
from typing import Any

CINEMA_WIDTH = 1920
CINEMA_HEIGHT = 1080
WAN_A14B_MIN_VRAM_GB = 80.0
WAN_A14B_MIN_RAM_GB = 80.0

DRAFT_SIZES = {
    "ltx": (768, 512),
    "svd": (1024, 576),
    "wan22-a14b": (1280, 720),
}


class CinemaPreflightError(RuntimeError):
    """Raised when a cinema render must not start."""


def estimate_cost_usd(hourly: float, hours: float) -> float:
    if hourly < 0 or hours < 0:
        raise CinemaPreflightError("hourly and hours must be >= 0")
    return round(float(hourly) * float(hours), 4)


def preflight(
    *,
    profile: str,
    model: str,
    width: int,
    height: int,
    vram_gb: float | None = None,
    ram_gb: float | None = None,
    precision: str = "bf16",
    hourly_usd: float | None = None,
    hours: float | None = None,
    budget_usd: float | None = None,
) -> dict[str, Any]:
    profile = profile.strip().lower()
    model = model.strip().lower()
    precision = precision.strip().lower()
    reasons: list[str] = []

    if profile not in ("draft", "cinema"):
        raise CinemaPreflightError("profile: draft или cinema")
    if model not in DRAFT_SIZES and model != "native":
        raise CinemaPreflightError("model: ltx, svd, wan22-a14b или native")
    if width <= 0 or height <= 0:
        raise CinemaPreflightError("width and height must be positive")

    if profile == "cinema":
        if width < CINEMA_WIDTH or height < CINEMA_HEIGHT:
            reasons.append(
                f"cinema требует native {CINEMA_WIDTH}x{CINEMA_HEIGHT}, запрошено {width}x{height}"
            )
        if model in DRAFT_SIZES:
            dw, dh = DRAFT_SIZES[model]
            reasons.append(
                f"{model} на этом воркере отдаёт {dw}x{dh}, это не cinema 1920x1080"
            )
        if model == "wan22-a14b":
            if precision != "bf16":
                reasons.append(
                    f"cinema Wan 2.2 A14B только bf16, запрошено {precision}"
                )
            if vram_gb is None:
                reasons.append("для wan22-a14b нужен --vram-gb")
            elif vram_gb < WAN_A14B_MIN_VRAM_GB:
                reasons.append(
                    f"wan22-a14b без offload нужно {WAN_A14B_MIN_VRAM_GB:.0f} GB VRAM, есть {vram_gb:g}"
                )
            if ram_gb is None:
                reasons.append("для wan22-a14b нужен --ram-gb")
            elif ram_gb < WAN_A14B_MIN_RAM_GB:
                reasons.append(
                    f"wan22-a14b загрузка упирается в RAM, нужно >= {WAN_A14B_MIN_RAM_GB:.0f} GB, есть {ram_gb:g}"
                )

    cost = None
    if hourly_usd is not None or hours is not None or budget_usd is not None:
        if hourly_usd is None or hours is None or budget_usd is None:
            reasons.append("оценка цены требует hourly, hours и budget вместе")
        else:
            cost = estimate_cost_usd(hourly_usd, hours)
            if cost > float(budget_usd):
                reasons.append(f"оценка ${cost:.2f} выше бюджета ${float(budget_usd):.2f}")

    verdict = "refuse" if reasons else "allow"
    return {
        "ok": verdict == "allow",
        "verdict": verdict,
        "profile": profile,
        "model": model,
        "width": width,
        "height": height,
        "precision": precision,
        "vram_gb": vram_gb,
        "ram_gb": ram_gb,
        "estimate_usd": cost,
        "budget_usd": budget_usd,
        "reasons": reasons,
        "ready": False,
    }


def require_allow(report: dict[str, Any]) -> dict[str, Any]:
    if not report.get("ok"):
        joined = "; ".join(report.get("reasons") or ["refused"])
        raise CinemaPreflightError(joined)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cinema preflight, fail-closed")
    ap.add_argument("--profile", default="cinema", choices=("draft", "cinema"))
    ap.add_argument("--model", required=True)
    ap.add_argument("--width", type=int, required=True)
    ap.add_argument("--height", type=int, required=True)
    ap.add_argument("--vram-gb", type=float, default=None)
    ap.add_argument("--ram-gb", type=float, default=None)
    ap.add_argument("--precision", default="bf16")
    ap.add_argument("--hourly", type=float, default=None)
    ap.add_argument("--hours", type=float, default=None)
    ap.add_argument("--budget", type=float, default=None)
    args = ap.parse_args(argv)
    try:
        report = preflight(
            profile=args.profile,
            model=args.model,
            width=args.width,
            height=args.height,
            vram_gb=args.vram_gb,
            ram_gb=args.ram_gb,
            precision=args.precision,
            hourly_usd=args.hourly,
            hours=args.hours,
            budget_usd=args.budget,
        )
    except CinemaPreflightError as exc:
        print(json.dumps({"ok": False, "verdict": "refuse", "reasons": [str(exc)]}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
