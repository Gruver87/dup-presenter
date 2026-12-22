"""Deck-wide constant tables shared by build_deck and deck_validation.

Pure data (plus the compiled UI-recording path regex); moved out of build_deck.py
so validators no longer need to import build_deck itself.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from theme_catalog import THEME_IDS  # noqa: E402
from tts_engines import (  # noqa: E402
    KOKORO_DEFAULT,
    KOKORO_PARTNERS,
    KOKORO_VOICE_IDS,
    SILERO_EN_VOICE_IDS,
)


ALLOWED_TYPES = {
    "hero_3d",
    "code_split",
    "screen_split",
    "ui_recording",
    "arch_flow",
    "outro_3d",
    "timeline",
    "terminal",
    "kpi",
    "quote",
    "ledger_layers",
    "tx_journey",
    "mesh_network",
    "protocol_cosmos",
    "versus_split",
    "chart_story",
    "stat_burst",
    "broll_cinematic",
    "cinema_clip",
    "radar_arena",
    "radar_heart_3d",
    "model_3d",
    "bento_grid",
    "device_showcase",
    "animated_chart",
    "cinema_stage",
    "before_after",
    "universe_inside_3d",
    "brain_graph_3d",
    "silicon_inside_3d",
}
ALLOWED_UNIVERSE_3D_SCENES = frozenset({
    "u0_genesis_universe",
    "u1_protocol_l1",
    "u2_presenter_studio",
    "u3_market_radar",
    "u4_trust_plane",
    "u5_dup_lab",
    "u6_policy_gate",
    "u7_experimental_lab",
    "u8_evidence_graph",
    "u9_convergence",
    "u10_constellation_15",
    "u11_presenter_finale",
})
ALLOWED_DECK_FLOOR_STYLES = frozenset({
    "obsidian_plinth",
    "glass_deck",
    "techno_circuit",
    "reactor_pit",
    "cinema_live",
})
ALLOWED_RADAR_ARENA_MODES = frozenset({"core_army", "live_candles", "trap_gauntlet", "integer_vault"})
ALLOWED_RADAR_HEART_SCENES = frozenset({
    "core_birth",
    "emblem_ingest",
    "emblem_mtf_score",
    "emblem_runners",
    "emblem_stop_cut",
    "emblem_traps",
    "emblem_integer",
    "emblem_recovery",
    "constellation_radar",
    "presenter_core",
})
QUOTE_MAX_CHARS = 220
# ui_recording clips come from scripts/record_ui.py and live in public/ui_recordings/ (gitignored).
UI_RECORDING_SRC_RE = re.compile(r"ui_recordings/[a-z0-9][a-z0-9_-]{0,60}\.mp4")

ALLOWED_CINEMA_VIDEO_EXTS = frozenset({".mp4", ".webm", ".mov"})
ALLOWED_CINEMA_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
ALLOWED_SFX_EXTS = frozenset({".wav", ".mp3", ".ogg", ".m4a", ".flac"})
ALLOWED_CINEMA_GRADES = frozenset({"none", "cinema_warm", "cinema_cold", "noir", "vivid"})
ALLOWED_AUDIO_VIZ = frozenset({"off", "bars"})

ALLOWED_THEMES = set(THEME_IDS)
ALLOWED_TRANSITIONS = {"fade", "slide", "wipe", "none", "whip-pan", "light-leak", "zoom-blur", "flash-cut", "glitch-cut"}
CINEMATIC_TRANSITION_SFX: dict[str, str] = {
    "whip-pan": "whoosh",
    "zoom-blur": "whoosh",
    "light-leak": "riser",
    "flash-cut": "impact",
    "glitch-cut": "impact",
}
# box: boxed cue; karaoke: word glow; bold: large no-box; minimal: clean strip; highlight: viral active-word pill.
ALLOWED_CAPTION_STYLES = {"box", "karaoke", "bold", "minimal", "highlight"}
ALLOWED_MEDIA_ENGINES = frozenset({"offthread", "media"})
ASPECT_DIMS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}
_EDGE_BY_LANG = {
    "ru": {"dmitry", "svetlana"},
    "de": {"de_conrad", "de_katja"},
    "es": {"es_alonso", "es_elvira"},
    "fr": {"fr_henri", "fr_denise"},
    "pt": {"pt_duarte", "pt_fernanda"},
    "zh": {"zh_yunxi", "zh_xiaoxiao"},
}
ALLOWED_SPEAKERS_BY_LANG = {
    "ru": {"xenia", "eugene", "aidar", "baya", "kseniya"} | _EDGE_BY_LANG["ru"],
    "en": set(SILERO_EN_VOICE_IDS) | set(KOKORO_VOICE_IDS),
    "de": set(_EDGE_BY_LANG["de"]),
    "es": set(_EDGE_BY_LANG["es"]),
    "fr": set(_EDGE_BY_LANG["fr"]),
    "pt": set(_EDGE_BY_LANG["pt"]),
    "zh": set(_EDGE_BY_LANG["zh"]),
}
ALLOWED_SPEAKERS = set().union(*ALLOWED_SPEAKERS_BY_LANG.values())
DEFAULT_PARTNER = {
    "eugene": "xenia", "xenia": "eugene", "aidar": "xenia", "baya": "eugene", "kseniya": "eugene",
    "dmitry": "eugene", "svetlana": "eugene",
    "de_conrad": "de_katja", "de_katja": "de_conrad",
    "es_alonso": "es_elvira", "es_elvira": "es_alonso",
    "fr_henri": "fr_denise", "fr_denise": "fr_henri",
    "pt_duarte": "pt_fernanda", "pt_fernanda": "pt_duarte",
    "zh_yunxi": "zh_xiaoxiao", "zh_xiaoxiao": "zh_yunxi",
    "en_1": "en_0", "en_0": "en_1", "en_5": "en_2", "en_2": "en_5", "en_10": "en_21", "en_21": "en_10",
    **KOKORO_PARTNERS,
}
DEFAULT_SPEAKER_BY_LANG = {
    "ru": "dmitry",
    "en": KOKORO_DEFAULT,
    "de": "de_conrad",
    "es": "es_alonso",
    "fr": "fr_henri",
    "pt": "pt_duarte",
    "zh": "zh_yunxi",
}
# Offline voice used for the whole deck when the online voice is unavailable (no internet / Edge error).
# Non-RU Edge langs have no offline Silero twin — Privacy Lock / Edge failure refuses the deck.
OFFLINE_FALLBACK_BY_LANG = {"ru": "eugene"}
EDGE_DECK_RETRY_PAUSE_SEC = 20

MAX_STAGE_PROPS = 8
_PROP_DIRS = ("models3d/", "actors/", "stages/")

CHART_RENDER_MODES = frozenset({"2d", "3d"})
