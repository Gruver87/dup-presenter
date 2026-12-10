# VRM / Ready Player Me / Avaturn import (local Stage hosts)

Cinema Stage already loads `.glb` / `.vrm` via `GLTFLoader` + **`@pixiv/three-vrm`** (`VRMLoaderPlugin`) for expression/lookAt metadata when present. Morph lip-sync and humanoid bone heuristics remain the fail-closed default for starter hosts and plain GLBs.

**This is not HeyGen.** Photoreal BYO stays [AVATAR_HEYGEN.md](AVATAR_HEYGEN.md).

## One-liner — Ready Player Me

1. Create a look at [Ready Player Me](https://readyplayer.me/) → download **VRM** (or GLB).
2. From the presenter checkout:

```powershell
python scripts/import_rpm_actor.py path\to\your-avatar.vrm --id rpm-host --label "RPM Host"
```

3. Use the id in a `cinema_stage` slide:

```json
{ "id": "rpm-host", "slot": "left", "voice": "af_bella", "scale": 1.0 }
```

Or upload via Console **Actor Library** (`.vrm` / `.glb` accepted) — same catalog: `config/actor_catalog.json` + `public/actors/`.

## Avaturn / Mixamo

- **Avaturn:** export GLB → `python scripts/import_rpm_actor.py avatar.glb --id avaturn-host`
- **Mixamo:** FBX → convert to GLB (Blender), then same import. Catalog detects `mixamorig:*` bones.

## What three-vrm adds

| Path | Behavior |
|------|----------|
| Starter `nova-host` / `atlas-cohost` | Procedural GLB + morph map (unchanged) |
| `.vrm` with VRMC_vrm / VRM extension | `VRMLoaderPlugin` parses expressions/lookAt; Stage still drives mouth via morph/viseme envelope |
| Plain GLB humanoid | Bone + morph heuristics in `actor_catalog.inspect_glb_bytes` |

## Honesty

- Imported avatars are **local Stage hosts**, not a SaaS talking-head product.
- Spring-bone bake / pinned VRM samples remain lab (`scripts/fetch_vrm_samples.py`); do not claim photoreal parity with HeyGen from an RPM import.
