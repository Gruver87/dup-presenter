# Remotion Agent Skills (optional alignment)

**Status:** documented ops path — not a required Presenter build dependency.  
**Honesty:** DUP Presenter already ships `skills/dup-presenter/` (our MCP Skill). Remotion’s first-party Agent Skills are complementary; we do **not** copy WebMCP wholesale.

## Install (operator machine)

From the Presenter repo root (Node toolchain already required for Remotion renders):

```bash
npx remotion skills add
```

Or follow the current Remotion docs for “Agent Skills” / Studio plugins for your installed Remotion major version.

## What stays ours

| Surface | Owner |
|---------|--------|
| Deck schema, Media QA, cinema router, Privacy Lock | DUP Presenter |
| MCP 35 tools + `skills/dup-presenter/` | DUP Presenter |
| Remotion compositions / stitcher | Presenter `src/` |
| Remotion Agent Skills / Studio WebMCP | Optional Remotion-side DX |

## Policy

- Do not claim Remotion Agent Skills are installed unless `npx remotion skills` (or equivalent) was actually run on the machine.
- Do not replace Presenter MCP tools with Remotion plugins for fail-closed cinema/budget paths.
- After upgrading Remotion packages, re-check Agent Skills compatibility; pin notes belong in CHANGELOG when bumped.
