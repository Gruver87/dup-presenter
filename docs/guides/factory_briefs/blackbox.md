# BlackBox product pitch brief

Pitch for **DUP BlackBox** (DUP Labs): local flight recorder for multi-MCP agent runs.

Audience: operators / agent builders who need sealed observation timelines without inventing readiness.

Must cover:
1. Problem — multi-MCP runs leave chat residue; no hash chain, seal, or hole map.
2. Approach — append-only JSONL journal → hole map / capture.gap → seal/verify → soft policy refuse; `ready` always false.
3. Traction — public repo `Gruver87/dup-blackbox`, local UI + MCP shim (sibling catalogs stay separate).
4. Demo — init → tool call/result → seal → verify (digests only).
5. Ask — record real agent runs locally; refuse PASS/soak theatre from a recorder.
6. Outro — real GitHub URL; seal ≠ PASS / ≠ soak / ≠ authentic.

Cinema decks: `decks/dup-blackbox-cinema-en.json`, `decks/dup-blackbox-cinema-ru.json`.  
Assets on disk (local / gitignored cinema binaries):
- Card: `public/cinema/product_emblems/card-dup-blackbox.png` (Grok)
- Emblem crop: `public/cinema/product_emblems/emblem_crops/dup-blackbox.png` (Grok)
- HD orbits: `public/cinema/dup_11_blackbox_hd.mp4`, `dup_11_blackbox_b_hd.mp4` (Grok Imagine)
- Tripo GLB: `public/cinema/product_emblems/capture/dup-blackbox.glb` (sha `223f4d2367b0…`, ~5.6 MB, `tripo_card_emblem_v1`)

Media release: `media-dup-blackbox-cinema` (EN MP4; Media QA `hard_fails=0`, `95.3 s`). RU MP4 not in this tag. Trailer ≠ PASS / ≠ soak.
