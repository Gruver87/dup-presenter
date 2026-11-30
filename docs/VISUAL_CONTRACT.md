# Visual contract (Art Direction Lock)

This document fixes what a finished film may contain. It exists because mixing visual languages in one
film was the main reason earlier drafts were rejected.

## Two profiles, never mixed in one deck

**Cinema profile** (`cinema_clip` slides, 1080p footage and dark obsidian 3D):
- Source footage: native 1920×1080 at roughly 20–34 Mbit/s. Not 720p AI output mixed into 1080p.
- 3D inside the engine: black gloss, rounded bevels (`RoundedBoxGeometry`), narrow neon, mirror floor,
  no fog that washes out the black. Lighting is a hard studio rim light.
- Grade `vivid`, dark background, one visual world per deck.

**Presentation profile** (2D slides, code, tables, Bento, UI, VRM characters, Blender scenes):
- Used only in decks built for that profile. Not inserted into a cinema deck.

## Rules before any render

1. A 3D change is checked on **one frame in about 5 seconds** (still render), not on the full video.
2. Clips with a lower source resolution or bitrate than the rest of the deck are not added. They are
   re-sourced or left out.
3. Obsolete scenes that were rejected (skeleton geometry, striped placeholder cylinders, bare VRM
   mannequins, flat code/Bento slides inside a cinema deck) are not reused.
4. Standard stays the default. `--hq` is used for final masters of cinema decks.

## Reference

`out/dup-presenter-director-cut.mp4` (2 min 34.5 s, 19.1 Mbit/s `--hq` master / 12.4 Mbit/s standard baseline, QA PASS) is the reference for the
cinema profile. Its footage is native 1080p; its look is the target for new cinema decks.

## Dynamic Media QA ceiling & upscaler status

- Media QA Gate uses a dynamic video bitrate ceiling: **16 Mbps** for `render.quality == "standard"`
  (default, `maxrate 14M`) and **24 Mbps** for `render.quality == "high"` (`--hq`, `maxrate 22M` /
  `bufsize 44M`). Unknown quality values fail closed (`MediaQAError`).
- Real-ESRGAN (`xinntao/Real-ESRGAN` `v0.2.5.0` official Windows bundle with `realesrgan-x4plus`
  models) is installed in `tools/realesrgan/` and verified on Intel iGPU Vulkan. See `docs/UPSCALE.md`.
