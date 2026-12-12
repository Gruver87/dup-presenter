"""Shared catalog: chapter heroes with on-disk HD films → Tripo/capture bake targets.

Honesty: the Nov‑27 `dup_*_hd.mp4` library was born as Cursor GenerateVideo / Grok Imagine
(plus ffmpeg HD polish), not Runway. Optional later Runway I2V refine lives in
`hero_capture_runway.py` — do not relabel the original plate provenance as Runway.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CINEMA = ROOT / "public" / "cinema"
FRAMES = CINEMA / "universe3d_frames"

# Chapter center heroes that already have HD mp4 on disk (Grok Imagine lineage).
CHAPTER_HEROES: dict[str, dict[str, str | float]] = {
    "dup-protocol": {
        "hd": "dup_01_protocol_hd.mp4",
        "frame": "u1_0.jpg",
        "displace": 0.55,
        "armature": "cyan",
        "motion": (
            "Slow deliberate camera orbit around the chrome sapphire mechanical core, "
            "subject stays centered, subtle plasma shimmer across crystal facets, "
            "volumetric cyan rim light, no text, no logos, no cuts"
        ),
    },
    "dup-presenter": {
        "hd": "dup_02_presenter_hd.mp4",
        "frame": "u2_0.jpg",
        "displace": 0.5,
        "armature": "gold",
        "motion": (
            "Slow deliberate camera orbit around the amber crystalline camera-gear emblem, "
            "subject stays centered, glass lens reflections drift, magenta plasma ribbons swirl gently, "
            "cinematic rim light, no text, no logos, no cuts"
        ),
    },
    "dup-market-radar": {
        "hd": "dup_03_market_radar_hd.mp4",
        "frame": "u3_0.jpg",
        "displace": 0.52,
        "armature": "cyan",
        "motion": (
            "Slow deliberate camera orbit around the market-radar emblem core, "
            "subject stays centered, cyan scan beams pulse gently across chrome facets, "
            "volumetric teal rim light, no text, no logos, no cuts"
        ),
    },
    "dup-skill-trust-plane": {
        "hd": "dup_04_trust_plane_hd.mp4",
        "frame": "u4_0.jpg",
        "displace": 0.48,
        "armature": "gold",
        "motion": (
            "Slow deliberate camera orbit around the trust-plane crystalline shield, "
            "subject stays centered, soft gold light sweeps across glass planes, "
            "cinematic rim light, no text, no logos, no cuts"
        ),
    },
    "dup-lab": {
        "hd": "dup_05_dup_lab_hd.mp4",
        "frame": "u5_0.jpg",
        "displace": 0.5,
        "armature": "cyan",
        "motion": (
            "Slow deliberate camera orbit around the DUP Lab instrument core, "
            "subject stays centered, laboratory plasma glow flickers across metal ribs, "
            "volumetric cyan rim light, no text, no logos, no cuts"
        ),
    },
    "dup-policy-gate": {
        "hd": "dup_06_policy_gate_hd.mp4",
        "frame": "u6_0.jpg",
        "displace": 0.5,
        "armature": "gold",
        "motion": (
            "Slow deliberate camera orbit around the policy-gate vault emblem, "
            "subject stays centered, gate petals shift slightly with amber highlights, "
            "cinematic rim light, no text, no logos, no cuts"
        ),
    },
    "dup-protocol-experimental": {
        "hd": "dup_07_experimental_hd.mp4",
        "frame": "u7_0.jpg",
        "displace": 0.55,
        "armature": "cyan",
        "motion": (
            "Slow deliberate camera orbit around the experimental protocol core, "
            "subject stays centered, indigo plasma filaments drift across chrome lattice, "
            "volumetric rim light, no text, no logos, no cuts"
        ),
    },
    "dup-evidence-graph": {
        "hd": "dup_08_evidence_graph_hd.mp4",
        "frame": "u8_0.jpg",
        "displace": 0.48,
        "armature": "gold",
        "motion": (
            "Slow deliberate camera orbit around the evidence-graph node cluster, "
            "subject stays centered, graph edges pulse with soft gold light, "
            "cinematic rim light, no text, no logos, no cuts"
        ),
    },
    "dup-proofpack": {
        "hd": "dup_09_proofpack_hd.mp4",
        "frame": "u9_0.jpg",
        "displace": 0.52,
        "armature": "gold",
        "motion": (
            "Slow deliberate camera orbit around the ice-amber cryptographic seal emblem, "
            "subject stays centered, holographic crack lines shimmer with residual energy, "
            "volumetric rim light, no text, no logos, no cuts"
        ),
    },
    "dup-agent-roomba": {
        "hd": "dup_10_agent_roomba_hd.mp4",
        "frame": "u10_0.jpg",
        "displace": 0.5,
        "armature": "cyan",
        "motion": (
            "Slow deliberate camera orbit around the lime-copper orbital sweeper disc, "
            "subject stays centered, concentric cleaning rings pulse gently, "
            "volumetric rim light, no text, no logos, no cuts"
        ),
    },
    "dup-blackbox": {
        "hd": "dup_11_blackbox_hd.mp4",
        "frame": "u11_0.jpg",
        "displace": 0.5,
        "armature": "cyan",
        "motion": (
            "Slow deliberate camera orbit around the matte black flight-recorder cube "
            "with cyan hash-chain ring, subject stays centered, crystalline lattice core "
            "shimmers, volumetric cyan rim light, no text, no logos, no cuts"
        ),
    },
}

CHAPTER_IDS: tuple[str, ...] = tuple(CHAPTER_HEROES.keys())


def hd_path(emblem_id: str) -> Path:
    return CINEMA / str(CHAPTER_HEROES[emblem_id]["hd"])


def frame_path(emblem_id: str) -> Path:
    return FRAMES / str(CHAPTER_HEROES[emblem_id]["frame"])
