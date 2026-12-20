"""Ask DeepSeek for Presenter-inside-silicon storyboard (free LLM path)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from llm_client import LLMError, chat_completion, strip_code_fences  # noqa: E402
OUT = ROOT / "work" / "silicon_inside_storyboard.json"

PROMPT = """
We co-direct a Remotion+Blender FREE offline promo: Presenter from INSIDE the machine.
Metaphor: idea enters as electrons on a motherboard; chips are real Presenter stages.
NO Runway/Kling/Fal/paid gen. Only Blender+Three.js+Silero+local music.

Return ONLY JSON:
{
  "film_title_ru": str,
  "logline_ru": str,
  "acts": [{"id":str,"title_ru":str,"vo_ru":str,"visual":str,"chip_label":str,"duration_hint_sec":int}],
  "pcb_palette_hex": [5 hex strings],
  "trace_speed": float,
  "camera_moves": [str],
  "blender_props": [{"name":str,"role":str}],
  "ticker_lines_ru": [6 str],
  "unique_hook_ru": str
}
Need 8 acts: cold boot / idea load / JSON etched / Deck Doctor gate / TTS crystal / Remotion fab / Media QA / MP4 eject.
Unprecedented: macroscopic electronics + living data, not cosmos cubes.
VO Russian, short punchy lines (max ~18 words each).
""".strip()


def main() -> None:
    key = os.environ.get("DUP_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
    if not key:
        raise SystemExit("missing DEEPSEEK_API_KEY / DUP_LLM_API_KEY")
    base = (
        os.environ.get("DEEPSEEK_BASE_URL")
        or os.environ.get("DUP_LLM_BASE_URL")
        or "https://api.deepseek.com/v1"
    ).rstrip("/")
    model = os.environ.get("DEEPSEEK_MODEL") or os.environ.get("DUP_LLM_MODEL") or "deepseek-chat"
    try:
        res = chat_completion(
            base_url=base,
            api_key=key,
            model=model,
            messages=[
                {"role": "system", "content": "Return only a JSON object. No markdown."},
                {"role": "user", "content": PROMPT},
            ],
            temperature=0.85,
            max_tokens=2200,
            timeout=120,
        )
    except LLMError as exc:
        raise SystemExit(f"DeepSeek request failed: {exc}") from None
    try:
        obj = json.loads(strip_code_fences(res.content))
    except ValueError:
        raise SystemExit("DeepSeek returned text that is not a JSON object") from None
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    print("title", obj.get("film_title_ru"))
    print("acts", len(obj.get("acts") or []))
    print("hook", obj.get("unique_hook_ru"))


if __name__ == "__main__":
    main()
