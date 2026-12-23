# Skynet: index for any AI agent
Python 3.9+ and plain JavaScript, no dependencies, no build. Find the file here, open only that one; use `grep -n "def name"` for the rest. READMEs are for people: skip them unless you change them.

server/
- `core.py`: settings, limits, `Refused`, database (tables in `open_db`; helpers `sql`, `one`, `insert`)
- `team.py`: the AIs and their providers (connect, add, enable). `costs.py`: spending, cap, price of an answer, use per AI
- `orchestrator.py`: `choose` picks the AI, `guess_level`, `checker`, `locator`, `plan`, `reassess`
- `tasks.py`: create, cancel, `full_prompt`, `finish`. `schedules.py`: daily and weekly
- `quality.py`: after an answer: check (`judge`), correction (`again`), question and `recall` of past work
- `talk.py`: `say` records what each AI said to whom. `waiting.py`: why a queued task has not started
- `providers.py`: `PRESETS`, key check, the HTTP call. `api.py`: runs a task stage on an API AI. `workers.py`: what the computers call
- `mcp.py`: optional assistant connector (`TOOLS`). `routes.py`: HTTP, `/api/*`, login
- `central.py`: start, engine loop, commands. `install.sh`: systemd. `demo.py`: the page with invented data

server/web/ (new files are served automatically; link them in `index.html`)
- `text.js`: every text in English|Portuguese|Spanish. `ui.js`: helpers. `lists.js`: draws the state. `live.js`, `live.css`: live costs and AI conversation. `check.js`: texts and outcome of the quality check. `connect.js`: connects an AI. `app.js`: refresh, forms, login. `style.css`

computer/ (runs on the user's computer)
- `worker.py`: loop, config, runs a task. `commands.py`: prompts and permissions of Claude Code and Codex. `edits.py`: applies edits written by AIs that cannot open files. `project.py`: project map, excerpts, secret removal. `checks.py`: free checks after an edit (what changed, syntax, project tests)

tests/: one file per area, `common.py` is the base. Run all: `python3 -m unittest discover tests`. Run one: `python3 -m unittest discover tests -p test_tasks.py`

Rules
- No AI is mandatory: everything must work with any single one.
- Port 8787 serves only `/mcp`; port 8788 stays private. The server can never widen a computer's permissions.
- Page content goes in through `textContent`; no inline scripts or styles (blocked by CSP).
- Text in `TOOLS` and in prompts costs tokens in every use: keep it short.
- New source file: add it here (a test checks). Keep files under 16 KB; split by subject.
