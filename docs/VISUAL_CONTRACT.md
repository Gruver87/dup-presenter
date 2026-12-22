# Visual contract (Art Direction Lock)

This document fixes what a finished film may contain. It exists because mixing visual languages in one
film was the main reason earlier drafts were rejected.

## Two profiles, never mixed in one deck

**Cinema profile** (`cinema_clip` slides, 1080p footage and dark obsidian 3D):
- Source footage: native 1920×1080 at roughly 20–34 Mbit/s. Not 720p AI output mixed into 1080p.
- Fail-closed gates before spend or registration: `scripts/cinema_preflight.py`,
  `scripts/still_brief_gate.py` (size only; bead/groove counts are not claimed),
  `scripts/clip_identity_gate.py`. Studio `fx_gpu` / `studio_graph.plan` refuse
  `profile=cinema` before a worker call. The product GPU worker stays draft
  (LTX 768×512 / SVD 1024×576) and returns 409 for `profile=cinema`.
- Living plates under `cinema_cosmos`: ≥1 video shot per hero (`PLATE_CONTRACT.md`). Still-only Ken Burns is not Universe-class.
- 3D inside the engine: black gloss, rounded bevels (`RoundedBoxGeometry`), narrow neon, mirror floor,
  no fog that washes out the black. Lighting is a hard studio rim light.
- Grade `vivid`, dark background, one visual world per deck.

**Presentation profile** (2D slides, code, tables, Bento, UI, VRM characters, Blender scenes):
- Used only in decks built for that profile. Not inserted into a cinema deck.

## Anti-Reuse Rule (Clean Slate for Every New Film)

- **Strictly forbidden:** copying ready-made video clips, slides, or visual templates from old decks
  (`decks/archive/`, past showreels, or earlier renders) into a new film.
- Every new film must invent its script, visual metaphors, color direction, and scene prompts from a
  clean slate tailored to its specific topic.

## Pre-Production Visual Research (Mandatory Before Scripting)

Before writing a script or choosing visuals, run fresh visual research for compositions, palettes,
and camera angles:
- Web / design references (Unreal Engine 5 cinematics, Pixar-style staging, sci-fi / cyberpunk
  lighting, cosmic and scientific visualization).
- Keyless CC0 / CC BY archives (Openverse, Wikimedia Commons, NASA Images) for native 1080p+ footage
  and reference imagery.

## 3-Act Cinematic Dramaturgy & Scene Diversity

Every film follows a 3-act narrative arc instead of a flat bullet list:
1. **Act 1 — Hook + Conflict (first 3 seconds):** drop the viewer immediately into a high-stakes 3D
   scene or problem (`stat_burst` / `cinema_stage` / `broll_cinematic`).
2. **Act 2 — Escalation + Climax with Musical Drop:** escalate pace and camera variety with living
   3D metaphors (reactors, verification crystals, 3D actors in motion) and a mandatory dramatic turn
   driven by `music_cue` (`mute` before the key takeaway → `boost` or `switch` at the climax).
3. **Act 3 — Epic Finale:** wide establishing payoff, clear conclusion, and memorable closing visual.

**Scene diversity & quality target:**
- **Never place two slides of the same `type` back-to-back.** Alternate large-scale 3D scenes,
  `cinema_stage` 3D character animation, dynamic infographics, and native 1080p+ cinema footage.
- Default to reference quality: 1080p+ sources only (no low-res blur), native 3D or headless
  Blender Cycles/EEVEE for complex scenes, and `--hq` final mastering.

## Rules before any render

1. A 3D change is checked on **one frame in about 5 seconds** (still render), not on the full video.
2. Clips with a lower source resolution or bitrate than the rest of the deck are not added. They are
   re-sourced or left out.
3. Obsolete scenes that were rejected (skeleton geometry, striped placeholder cylinders, bare VRM
   mannequins, flat code/Bento slides inside a cinema deck) are not reused.
4. Standard stays the default. `--hq` is used for final masters of cinema decks.

## Full Raytracing & Physical Optics Core (Photorealism Standard)

Every 3D scene built in DUP Presenter (Blender 5.3+ Cycles/EEVEE and Three.js PBR) MUST obey the
**Full Raytracing & Physical Optics Core** standard:

1. **Master Render Engine (Blender 5.3+ Cycles):**
   - `use_adaptive_sampling = True`, `adaptive_threshold = 0.015`.
   - Full physical light transport: `max_bounces = 12`, `diffuse_bounces = 4`, `glossy_bounces = 4`,
     `transmission_bounces = 8`, `volume_bounces = 2`, `sample_clamp_indirect = 10.0`,
     `volume_step_rate = 1.5`.
   - Neural denoising: `OPENIMAGEDENOISE` (`denoising_input_passes = "RGB_ALBEDO_NORMAL"`).
   - Interactive preview engine: `BLENDER_EEVEE_NEXT` / `BLENDER_EEVEE` (5.x) with forced Raytracing
     (`use_raytracing = True`, `use_fast_gi = True`, `use_shadows = True`).
2. **Physical Sky, Atmosphere & Cinema Optics:**
   - Physical sky (`ShaderNodeTexSky`, `NISHITA`) paired with Poly Haven CC0 HDRI + bounded
     atmospheric `Principled Volume` (`Density = 0.012`, `Anisotropy = 0.65`) for real God Rays and
     street-lamp light cones.
   - Color management: **AgX** (`AgX - Medium High Contrast`) for filmic highlight roll-off.
   - Optical camera: Depth of Field (`dof.use_dof = True`, `aperture_fstop = 2.8`, autofocused on
     hero subject) + natural Motion Blur (`motion_blur_shutter = 0.5`).
   - Compositor post-processing: `CompositorNodeGlare` (`Fog Glow`) + `CompositorNodeLensdist`
     (`dispersion = 0.004`, `fit = True`).
3. **Zero Flat Stickers (Real 3D Geometry & Physical PBR — Infinigen / ArchViz Practice):**
   - **Forbidden:** building facades, windows, road markings, or interiors made from flat uniform
     colored rectangles.
   - Every window MUST have real 3D frame depth (recessed jambs/mullions/cornices) and physical glass
     (`Principled BSDF`: `Transmission Weight = 0.95`, `Roughness = 0.03`, `IOR = 1.52`).
   - Walls, asphalt, and wood MUST carry real Normal/Bump/Displacement + Roughness maps (Poly Haven
     CC0) with surface imperfections (rain puddles, tire wear, bevelled edges, baseboards/plinths).
   - 3D actor skin materials MUST use Subsurface Scattering (`Subsurface Weight = 0.35`).
   - Real-time Three.js (`src/composition/`) MUST use `THREE.MeshPhysicalMaterial` (`clearcoat`,
     `transmission`, `roughnessMap`, `normalMap`), `ACESFilmicToneMapping`, `PCFShadowMap`, and
     `PMREMGenerator` HDRI reflections.
4. **Multi-Angle Look (Mandatory Pre-Render Gate):**
   - Before launching any long final MP4 for 3D scenes (`cinema_stage`, `universe_inside_3d`,
     Blender Cycles/EEVEE, FPV-style flythrough), the agent **must** first render and inspect with
     their own eyes **at least 2–3 key angles** via `--preview-stills` / MCP `preview_stills` or a
     Blender still frame (`wide`, `eye_level`, `closeup` on materials). Confirm geometry, light,
     zero floating objects, zero flat primitives / sticker textures, and no clipped highlights.
   - Photoreal Cycles pass (Infinigen / Blender 5.3): `sample_clamp_indirect=10`,
     `volume_step_rate=1.5`, compositor Fog Glow (`mix=-0.6`) + lens dispersion `0.004`, Nishita
     sky as HDRI complement — see `scripts/blender_fpv_scene.py` / `blender_stage_export.py`.

## Reference

`out/dup-presenter-director-cut.mp4` (2 min 34.5 s, 19.1 Mbit/s `--hq` master / 12.4 Mbit/s standard baseline, QA PASS) is the reference for the
cinema profile. Its footage is native 1080p; its look is the target for new cinema decks.

## Art Director's Human-Vision Filter & Open Source Matrix (Fail-Closed)

Every photo, video, 3D scan, or audio asset ingested into a production film MUST pass the
**Human-Vision Director Filter**:
- **Zero stock junk or 1:1 squares in 16:9**: Reject low-contrast thumbnails, 1:1 square images in
  16:9 slots (`aspect` must be `1.50..2.45` for 16:9, `0.45..0.70` for 9:16 Shorts), white-background
  clipart, watermarks, and `< 1920×1080` sources in cinema decks.
- **Direct original files + HTTP 200 + MIME verification**: Always request `raw`/`full`/`original`
  URLs (never `thumb`/`small`), verify `HTTP 200`, allowed MIME (`image/jpeg`, `image/png`,
  `image/webp`, `video/mp4`, `model/gltf-binary`), and magic bytes before placement.
- **Strict source separation**:
  - **Production Cinema (allowed)**: NASA Image & Video Library, Wikimedia Commons, Openverse,
    Unsplash API (free key, `w=2560`), Pexels/Pixabay APIs, Poly Haven (CC0 HDRI/PBR/3D), NASA 3D
    Resources (Public Domain `.glb`), ambientCG v3 (CC0 PBR), Smithsonian 3D (CC0 `.glb`),
    Freesound API (CC0 real foley/ambience), Avaturn/VRM + Mixamo actors.
  - **Dev / Unit-Test Only (NEVER in production decks)**: Lorem Picsum, AI Horde.
  - **CV / ML Training Only (NEVER as cinema backgrounds)**: Open Images V7, MS COCO, Hugging Face
    Datasets, Roboflow Universe.
- **Highest-realism Hero Workflow**: For flagship shots requiring cinema-grade GI, glass, and
  volumetrics, render via **Blender 5.3 Cycles (`AgX - Medium High Contrast` + `OPENIMAGEDENOISE` +
  `DOF f/2.2` + `CompositorNodeGlare`)** and assemble in Remotion as native 1080p/4K `cinema_clip`.

## Dynamic Media QA ceiling & upscaler status

- Media QA Gate uses a dynamic video bitrate ceiling: **16 Mbps** for `render.quality == "standard"`
  (default, `maxrate 14M`) and **24 Mbps** for `render.quality == "high"` (`--hq`, `maxrate 22M` /
  `bufsize 44M`). Unknown quality values fail closed (`MediaQAError`).
- Real-ESRGAN (`xinntao/Real-ESRGAN` `v0.2.5.0` official Windows bundle with `realesrgan-x4plus`
  models) is installed in `tools/realesrgan/` and verified on Intel iGPU Vulkan. See `docs/UPSCALE.md`.
