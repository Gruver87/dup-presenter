# For companies / procurement

Short buyer pack for **DUP Presenter** ([`Gruver87/dup-presenter`](https://github.com/Gruver87/dup-presenter)). Not a sales SaaS pitch.

## What you are buying (technically)

A **local-first** open-source studio: decks on disk → render on your machines (or your Docker/`full` image) → MP4 + captions + Media QA reports under `out/`. Optional MCP for agentic workflows inside your IDE.

It is **not**:

- A multi-tenant hosted video SaaS  
- A substitute for your LMS / SCORM platform (minimal SCORM zip exists; not a full LMS)  
- DUP Protocol mainnet / L1 evidence (different product)

## Privacy & egress

| Control | Behavior |
|---------|----------|
| **Privacy Lock** | `build_deck.py --offline-only` — no network TTS, no stock fetches |
| **Console bind** | `127.0.0.1` only by default; DNS-rebinding / CSRF guards |
| **Secrets** | Never commit `.env` / `secrets/`; use env + local store |
| **Egress APPROVE** | Selected cloud cinema / stock paths require explicit operator approval |
| **Budget ledger** | Cinema daily credits (default 150); keep-reservation on ambiguous post-submit |

Details: [SECURITY.md](../SECURITY.md), [GLOSSARY.md](GLOSSARY.md).

## Keys & vendors

Cloud cinema / Coverr / other adapters need **your** API keys. Vendor schema evidence may be marked `verified_live=false` until live labs — do not treat stubs as production vendor SLAs.

## Remotion license

Presenter embeds / drives **Remotion**. Remotion’s own [license / commercial terms](https://www.remotion.dev/docs/license) apply to **your** use case (company size, revenue, etc.). MIT on this repo does **not** replace Remotion’s commercial license. Budget for Remotion compliance separately.

## Evidence honesty

- CI + unit/lab tests and released demo MP4s are real artifacts.  
- **Do not** accept invented “48h soak”, “mainnet ready”, or Glama “5.0” claims without a current public scan screenshot/number.  
- Marketing decks about other DUP products are not diligence packs for those products.

## Install postures

| Posture | Path |
|---------|------|
| Operator laptop (Windows) | [GETTING_STARTED.md](GETTING_STARTED.md) · `scripts/first_run.ps1` |
| Air-ish / offline render | `--offline-only` + local TTS pins |
| MCP-only agent box | `uvx dup-presenter` / Docker `lite` (no Remotion render) |
| Full render in CI/CD | Docker `full` · [ONE_CLICK.md](ONE_CLICK.md) |

## Contact / security

Vulnerability reporting: [SECURITY.md](../SECURITY.md). Maintainer: `@Gruver87` on GitHub.
