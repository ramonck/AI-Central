# Skynet: index for any AI agent
Python 3.9+ and plain JavaScript, no dependencies, no build. Find the file here, open only that one; use `grep -n "def name"` for the rest. READMEs are for people: skip them unless you change them.

server/
- `core.py`: settings, limits, `Refused`, one database per person: `sql`, `one`, `insert` act on whoever `acting(id)` set for this thread (tables in `prepare`; `home()` for files; `SECRET` lists the encrypted columns). `vault.py`: AES-256-GCM and the key
- `team.py`: the AIs and their providers (connect, add, enable). `costs.py`: spending, cap, `reserve`, use and quota per AI. `rates.py`: dollar rate, to show costs in reais
- `orchestrator.py`: `choose` picks the AI, `guess_level`, `checker`, `locator`, `plan`, `reassess`
- `tasks.py`: create, cancel, `full_prompt`, `finish`. `schedules.py`: daily and weekly
- `quality.py`: after an answer: check (`judge`), correction (`again`), `question`: history first, then the owner
- `projects.py`: project folders, `context_for`. `spec.py`: `request` is the door for the owner's requests; `advance` turns a finished spec draft into the request it was for. `history.py`: permanent record, `recall`
- `optimize.py`: each repository is measured (free) and optimized before other work. `parallel.py`: divides a request among AIs; `held`: why a task must wait for another
- Creations, from the request to the tested result (rules in `docs/creation.md`): `creation.py`: flow. `stages.py`: prompts. `created.py`: evals, reads. `pages.py`: runs a page with its tests
- `talk.py`: `say` records what each AI said to whom. `waiting.py`: why a queued task has not started
- `github.py`: access per person, repositories, and the server acting as a computer: reads a repository, delivers edits as a pull request
- `providers.py`: `PRESETS`, key check, the HTTP call. `api.py`: runs a task stage on an API AI. `workers.py`: what the computers call
- Channels that post by themselves: `channels.py`: create, change, state. `posts.py`: each post, plan > write > make > publish. `script.py`: prompts and rules of the scripts. `studio.py`: pictures and voice. `video.py`: ffmpeg. `networks.py`: YouTube, Instagram, TikTok. `media.py`: public port of the files being posted. `fetch.py`: HTTP call to a service
- `people.py`: accounts, invitations, tokens (`people.db`). `signin.py`: login, sessions
- `mcp.py`: optional assistant connector (`TOOLS`). `routes.py`: HTTP, `/api/*`
- `central.py`: start, `LOOPS` (one thread per person each), commands. `install.sh`: systemd. `demo.py`: the page with invented data (`demo_creation.py`)

server/web/ (new files are served automatically; link them in `index.html`, scripts in `scripts.html`)
- `text.js`: every text in English|Portuguese|Spanish. `ui.js`: helpers. `lists.js`: draws the state. `live.js`, `live.css`: live costs and AI conversation. `check.js`: texts and outcome of the quality check. `connect.js`: connects an AI. `projects.js`, `projects.css`: folders, spec, history, chat (texts in `text_projects.js`), `ready.js`: is the repository ready for AI. `channels.js`, `channels.css`: channels (texts in `text-channels.js`). `create.html`, `create.js`, `create.css`: creations (texts in `text_create.js`). `app.js`: refresh, forms. `people.js`, `people.css`, `account.html`: sign-in, account, invitations (texts in `text_people.js`). `style.css`

computer/ (runs on the user's computer)
- `worker.py`: loop, config. `job.py`: one task: copy, work, checks, delivery. `run.py`: runs Claude Code or Codex. `copies.py`: a copy of the project per task, `undo`. `readiness.py`: is a repository ready for AI? `rules.py`: free checks of an optimization. `commands.py`: prompts and permissions of Claude Code and Codex. `browser.py`: page tests in the browser. `edits.py`: applies edits written by AIs that cannot open files. `project.py`: project map, excerpts, secret removal. `checks.py`: free checks after an edit (what changed, syntax, project tests)
- `install.py`: installer, menu. `background.py`: hidden process, start at login. `install_text.py`: its texts

tests/: one file per area, `common.py` is the base. Run: `python3 -m unittest discover tests` (one: add `-p test_tasks.py`)

Rules
- No AI is mandatory: everything must work with any single one.
- Port 8787 serves only `/mcp`; port 8788 stays private; port 8789 serves only files being posted. A post must never go out twice. The server can never widen a computer's permissions.
- Page content goes in through `textContent`; no inline scripts or styles (blocked by CSP).
- One person must never reach another's data: no caches by id (ids repeat between people), files only in `core.home()`, threads inside `core.acting`. A new endpoint needs a line in `tests/test_people.py`.
- New column or table with private text: add it to `core.SECRET`. Never use it in SQL conditions.
- Text in `TOOLS` and in prompts costs tokens in every use: keep it short.
- New source file: add it here (a test checks). Keep files under 16 KB; split by subject.
