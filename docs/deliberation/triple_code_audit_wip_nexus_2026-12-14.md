# Triple — WIP code audit synthesis

Date: 2026-12-14. Principal synthesis after **real** DeepSeek + Ollama Qwen.

| Runner | Result |
|--------|--------|
| DeepSeek | `deepseek-chat @ https://api.deepseek.com/v1` · **21152** chars |
| Qwen | `Ollama qwen2.5:14b @ http://127.0.0.1:11434/api/generate` · **4746** chars |

Not PASS / not soak.

## Media vs GitHub (confirmed)

Already gitignored — **не для GitHub**, только на компе:

- `public/uploads/`
- `out/`
- `public/cinema/`
- `public/models3d/`

## Sources

- Brief: `docs/deliberation/code_audit_wip_nexus_2026-12-14_brief.md`
- DeepSeek: `docs/deliberation/deepseek_code_audit_wip_nexus_2026-12-14.md`
- Qwen: `docs/deliberation/qwen_code_audit_wip_nexus_2026-12-14.md`

## Principal take (honest)

DeepSeek дал конкретный разбор; Qwen — более общий чеклист. Опираться в первую очередь на DeepSeek.

Согласованные темы (не «зелёный гейт»):

1. **`/api/art/restyle`** — усилить path allowlist для `input`/`out`, не fail-open по `offline_only`/`provider` по умолчанию; CSRF/Origin в духе остальной console.
2. Tooling (`art_restyler`, blender_*, nexus_*, comfy bridge) ок как `scripts/` WIP; не тащить в runtime `build_deck` без нужды.
3. До коммита: тесты на console route + path traversal; не коммитить медиа (и так ignore).
4. Premium GLB materials / `types.ts` / model3d — более «продуктовый» кусок для возможного отдельного коммита.

Полные findings — в двух файлах моделей выше. Не считать этот header PASS.
