"""Laptop hardware profile for build_deck: Intel Quick Sync encode + Remotion worker cap.

Two independent decisions, both made once per build and printed to the log:

1. Video encoder for the ffmpeg broadcast pass (``--hw-accel auto|qsv|cpu``).
   ``auto`` uses ``h264_qsv`` only when the encoder ffmpeg lists it AND a one-frame test encode succeeds;
   otherwise libx264 is used without failing the build (CI Linux has no Intel GPU). ``qsv`` is an explicit
   request and fails closed when Quick Sync is unavailable. Quick Sync runs QVBR (quality target = CRF)
   with the same ``-maxrate``/``-bufsize`` ceiling as libx264, so the Media QA bitrate gate sees the same cap.

2. Remotion ``concurrency`` from free RAM and the absence of a discrete GPU. Each Remotion worker is a
   Chromium tab; 3D slides (WebGL on an integrated GPU) cost far more memory per tab, and an iGPU shares
   system RAM. The cap keeps a laptop out of swap; ``DUP_REMOTION_CONCURRENCY`` still overrides it inside
   remotion_runner.mjs.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path

HW_ACCEL_MODES = ("auto", "qsv", "cpu")
HW_ACCEL_ENV = "DUP_HW_ACCEL"
QSV_ENCODER = "h264_qsv"
CPU_ENCODER = "libx264"

# Slide types whose Remotion frames are WebGL / heavy compositing.
HEAVY_3D_TYPES = frozenset({
    "brain_graph_3d", "cinema_stage", "hero_3d", "model_3d", "outro_3d",
    "radar_heart_3d", "silicon_inside_3d", "universe_inside_3d",
})
RAM_RESERVE_GB = 2.5  # OS + ffmpeg + node bundler headroom
# Measured: cinema_stage 1080p, 8 workers on Intel Graphics took ~0.8 GB per worker; 3D keeps ~2x margin.
GB_PER_WORKER_2D = 0.75
GB_PER_WORKER_3D = 1.5
IGPU_MAX_WORKERS_3D = 6  # an iGPU shares RAM bandwidth with every WebGL tab
IGPU_MAX_WORKERS_2D = 8

# Discrete adapters by name; "Radeon(TM) Graphics" / "Radeon Vega" are APU iGPUs and stay excluded.
_DISCRETE_MARKERS = ("nvidia", "geforce", "quadro", "rtx", "radeon rx", "radeon pro", "intel(r) arc a", "arc(tm) a")

_QSV_CACHE: dict[str, dict] = {}
_DGPU_CACHE: list[bool] = []


class HwAccelError(RuntimeError):
    """Raised when ``--hw-accel qsv`` is requested but Quick Sync cannot encode."""


def default_hw_accel_mode() -> str:
    raw = str(os.environ.get(HW_ACCEL_ENV) or "").strip().lower()
    return raw if raw in HW_ACCEL_MODES else "auto"


def probe_qsv(ffmpeg: str) -> dict:
    """``{"ok": bool, "reason": str}``: encoder listed + one-frame test encode. Cached per ffmpeg path."""
    key = str(ffmpeg)
    if key in _QSV_CACHE:
        return _QSV_CACHE[key]
    result = {"ok": False, "reason": ""}
    try:
        enc = subprocess.run([key, "-hide_banner", "-encoders"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=20)
        if QSV_ENCODER not in (enc.stdout + enc.stderr):
            result["reason"] = f"{QSV_ENCODER} not in ffmpeg -encoders"
        else:
            test = subprocess.run(
                [key, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=256x144:r=30",
                 "-frames:v", "1", "-vf", "format=nv12", "-c:v", QSV_ENCODER,
                 "-global_quality", "20", "-b:v", "1M", "-maxrate", "2M", "-bufsize", "4M", "-f", "null", "-"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            )
            if test.returncode == 0:
                result = {"ok": True, "reason": "1-frame h264_qsv test encode ok"}
            else:
                tail = (test.stderr or "").strip().splitlines()[-1:] or ["no stderr"]
                result["reason"] = f"h264_qsv test encode failed (exit={test.returncode}): {tail[0][:160]}"
    except (OSError, subprocess.SubprocessError) as exc:
        result["reason"] = f"ffmpeg probe failed: {exc}"
    _QSV_CACHE[key] = result
    return result


def resolve_video_encoder(mode: str, ffmpeg: str) -> dict:
    """Pick the broadcast-pass encoder. Returns ``{"mode", "encoder", "reason"}``."""
    m = str(mode or "auto").strip().lower()
    if m not in HW_ACCEL_MODES:
        raise HwAccelError(f"--hw-accel must be one of {HW_ACCEL_MODES}, got {mode!r}")
    if m == "cpu":
        return {"mode": m, "encoder": CPU_ENCODER, "reason": "--hw-accel cpu"}
    probe = probe_qsv(ffmpeg)
    if probe["ok"]:
        return {"mode": m, "encoder": QSV_ENCODER, "reason": probe["reason"]}
    if m == "qsv":
        raise HwAccelError(f"--hw-accel qsv requested but Intel Quick Sync is unavailable: {probe['reason']}")
    return {"mode": m, "encoder": CPU_ENCODER, "reason": f"Quick Sync unavailable ({probe['reason']})"}


def _rate_to_bits(rate: str) -> int:
    s = str(rate).strip().upper()
    mult = {"K": 1_000, "M": 1_000_000}.get(s[-1:], 1)
    num = s[:-1] if s[-1:] in ("K", "M") else s
    return int(float(num) * mult)


def qsv_target_bitrate(maxrate: str) -> str:
    """QVBR bitrate hint: 70% of the ceiling; ``-global_quality`` drives size, ``-maxrate`` caps peaks."""
    return f"{max(1, _rate_to_bits(maxrate) * 7 // 10_000)}k"


def qsv_preset(x264_preset: str) -> str:
    """h264_qsv has no ultrafast/superfast; map them to its fastest preset."""
    return "veryfast" if x264_preset in ("ultrafast", "superfast") else x264_preset


def qsv_level(h264_level: str) -> str:
    """h264_qsv takes the numeric level form (``41``); ``4.1`` would be parsed as level 4."""
    return str(h264_level).replace(".", "")


def _free_ram_gb() -> float | None:
    try:
        import psutil  # type: ignore[import-not-found]

        return float(psutil.virtual_memory().available) / 1024 ** 3
    except (ImportError, OSError, RuntimeError):
        pass  # psutil optional; OS fallbacks below
    if sys.platform == "win32":
        import ctypes

        class _MemStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        st = _MemStatus()
        st.dwLength = ctypes.sizeof(_MemStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return float(st.ullAvailPhys) / 1024 ** 3
        return None
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MemAvailable:"):
                return float(line.split()[1]) / 1024 ** 2
    return None


def _gpu_names() -> list[str]:
    try:
        if sys.platform == "win32":
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
            )
            return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
        if platform.system() == "Linux":
            res = subprocess.run(["lspci"], capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=10)
            return [ln for ln in res.stdout.splitlines() if "VGA" in ln or "3D controller" in ln]
    except (OSError, subprocess.SubprocessError):
        return []
    return []


def has_discrete_gpu(names: list[str] | None = None) -> bool:
    if names is None:
        if _DGPU_CACHE:
            return _DGPU_CACHE[0]
        names = _gpu_names()
        found = any(m in n.lower() for n in names for m in _DISCRETE_MARKERS)
        _DGPU_CACHE.append(found)
        return found
    return any(m in n.lower() for n in names for m in _DISCRETE_MARKERS)


def deck_has_heavy_3d(slides: list[dict]) -> bool:
    return any(str(s.get("type") or "") in HEAVY_3D_TYPES for s in slides or [])


def remotion_concurrency(
    *,
    heavy_3d: bool,
    free_ram_gb: float | None,
    cpu_count: int | None,
    discrete_gpu: bool,
) -> dict:
    """``{"concurrency": int | None, "reason": str}``; ``None`` keeps Remotion's own default.

    With a discrete GPU only a RAM floor applies. Without one, workers are capped by free RAM
    (1.5 GB per 3D tab, 0.75 GB per 2D tab, after a 2.5 GB reserve), by half the logical CPUs
    (Remotion's own default) and by an iGPU ceiling.
    """
    cpus = max(1, int(cpu_count or 1))
    per = GB_PER_WORKER_3D if heavy_3d else GB_PER_WORKER_2D
    kind = "3D" if heavy_3d else "2D"
    if free_ram_gb is None:
        if discrete_gpu:
            return {"concurrency": None, "reason": "free RAM unknown; discrete GPU -> Remotion default"}
        safe = 1 if heavy_3d else 2
        return {"concurrency": safe, "reason": f"free RAM unknown; iGPU {kind} -> conservative {safe}"}
    by_ram = max(1, int((free_ram_gb - RAM_RESERVE_GB) // per))
    if discrete_gpu:
        if by_ram >= max(1, cpus // 2):
            return {"concurrency": None, "reason": f"discrete GPU, {free_ram_gb:.1f} GB free -> Remotion default"}
        return {"concurrency": by_ram, "reason": f"discrete GPU, {free_ram_gb:.1f} GB free -> RAM cap {by_ram}"}
    ceiling = min(IGPU_MAX_WORKERS_3D if heavy_3d else IGPU_MAX_WORKERS_2D, max(1, cpus // 2))
    n = max(1, min(by_ram, ceiling))
    return {
        "concurrency": n,
        "reason": f"no discrete GPU, {kind} deck, {free_ram_gb:.1f} GB free RAM, {cpus} CPUs -> {n} worker(s)",
    }


def auto_remotion_concurrency(slides: list[dict]) -> dict:
    return remotion_concurrency(
        heavy_3d=deck_has_heavy_3d(slides),
        free_ram_gb=_free_ram_gb(),
        cpu_count=os.cpu_count(),
        discrete_gpu=has_discrete_gpu(),
    )
