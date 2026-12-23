# AI Central: index for agents
Read only the file you will change. Python 3.9+, no dependencies.
- `server/central.py`: server, in sections marked `# ----`: database, AIs, orchestrator (`choose`, `guess_level`), tasks, schedules, workers, API AIs, MCP connector (`TOOLS`), HTTP, commands.
- `server/index.html`: web interface in one file. `TEXT` holds English, Portuguese and Spanish.
- `server/install.sh`: systemd install.
- `computer/worker.py`: runs Claude Code and Codex. `claude_command` and `codex_command` set permissions; `project_map` and `excerpts` build the index.
- `tests/`: `python3 -m unittest discover tests`

Rules: no AI is mandatory: everything must work with any single one. port 8787 serves only `/mcp`; port 8788 must stay private. The server can never widen a computer's permissions. Page content goes in through `textContent`. Text in `TOOLS` costs tokens in every chat: keep it short.
