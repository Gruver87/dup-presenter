# ProofPack bridge (optional sibling)

After Presenter Media QA and publish pack, you may **seal** render artifacts with
[DUP ProofPack](https://github.com/Gruver87/dup-proofpack) so recipients get an
honest hole map. This is **optional** and **not** part of Media QA.

| Layer | Owns | Does not own |
|-------|------|----------------|
| Presenter Media QA | LUFS, bitrate, hard_fails on MP4 | Authorship / PASS / soak |
| ProofPack seal | Bytes + `still_attackable[]` | Overriding Media QA |

## Rules

1. Do **not** merge Presenter MCP and ProofPack MCP into one server.
2. Do **not** treat `proofpack verify` ok as “video is authentic”.
3. Residuals after seal are **expected** — they are not a Presenter CI failure.
4. Marketing decks still need honest language (`docs/guides/factory_briefs/`).

## Cursor

Example dual config (copy into `.cursor/mcp.json`):

See ProofPack  
https://github.com/Gruver87/dup-proofpack/blob/master/examples/cursor-mcp.dup-labs.example.json

## CLI (soft dependency)

Requires `proofpack` on PATH (`pip install dup-proofpack` or `uvx`).

```powershell
# After: build_deck … --render  and Media QA on out/<slug>.mp4
python scripts/seal_render_with_proofpack.py --slug studio-universal-demo-v2
python scripts/seal_render_with_proofpack.py --mp4 out/studio-universal-demo-v2.mp4 --also-qa
```

Writes `.proofpack` beside sealed files and prints scorecard text. Exit codes:

- `0` — seals completed (residuals may still be listed)
- `2` — `proofpack` missing or refuse
- `1` — integrity/seal error on an artifact

## Related

- ProofPack bridge doc: `docs/PRESENTER_BRIDGE.md` in `dup-proofpack`
- Presenter MCP map: [`MCP_TOOL_MAP.md`](MCP_TOOL_MAP.md)
