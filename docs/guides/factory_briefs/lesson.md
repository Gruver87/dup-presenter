# Lesson / tutorial brief

Teach a beginner operator to run **Agent Video Factory** on Windows:

1. Install / open Presenter checkout (or Docker `full` for render).
2. Dry-run: `python scripts/agent_video_factory.py --use-sample-brief --profile product`.
3. Review JSON plan (`doctor_ok`, `mcp_steps`).
4. Write deck with `--write`, then MCP/CLI: doctor → stills → draft render → Media QA.
5. Stop if Media QA fails — fix, do not publish.

No invented UI clicks. Prefer real command names from the repo docs.
