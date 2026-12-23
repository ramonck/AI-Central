# Skynet: index for any AI agent
Python 3.9+, plain JavaScript, no dependencies or build.

server/
- `core.py`: settings, limits, `Refused`, one database per person: `sql`, `one`, `insert` act on whoever `acting(id)` set for this thread (tables in `tables.py`; `home()` for files; `SECRET` lists the encrypted columns). `vault.py`: AES-256-GCM, key (`sealing.py`: without OpenSSL)
- `team.py`: the AIs, providers. `costs.py`: spending, cap, `reserve`, use and quota per AI. `balance.py`: even use. `rates.py`: dollar rate, to show costs in reais
- `orchestrator.py`: `choose` picks the AI, `guess_level`, `checker`, `locator`, `plan`, `reassess`
- `tasks.py`: create, cancel, `full_prompt`, `finish`. `schedules.py`: daily and weekly
- `quality.py`: after an answer: check (`judge`), correction (`again`), `question`
- `projects.py`: project folders, `context_for`. `spec.py`: `request` is the door for the owner's requests. `history.py`: `recall`. `extras.py`: a project's repositories
- `optimize.py`: measures (free) and optimizes each repository first. `parallel.py`: divides a request among AIs
- Creations (rules in `docs/creation.md`): `creation.py`: flow. `stages.py`: prompts. `created.py`: evals, reads. `pages.py`: runs a page with its tests. `film.py`: a video
- Attached files: `attachments.py`: upload, what an AI gets (`text_for`, `pictures_for`), erasing. `extract.py`: text of Office files. `pdf.py`, `pdf_text.py`, `glyphs.py`: PDF. `boxes.py`: encrypted files read in pieces. `uploads.py`: HTTP. `vision.py`: which AIs see
- `talk.py`: `say` records what each AI said to whom. `waiting.py`: why a queued task has not started
- `github.py`: access per person; the server as a computer, edits become a pull request. `catalog.py`: repository index. `places.py`: the repository of a creation (`docs/repositories.md`). `shelf.py`: its copy on GitHub
- `providers.py`: `PRESETS`, key check, the HTTP call. `api.py`: runs a task stage on an API AI. `workers.py`: what the computers call
- Channels: `channels.py`: create, change, state. `posts.py`: plan > write > make > publish. `script.py`: prompts. `studio.py`: pictures and voice. `video.py`: ffmpeg. `networks.py`: social networks. `media.py`: public port. `fetch.py`: HTTP call to a service
- `people.py`: accounts, invitations, tokens (`people.db`). `signin.py`: login, sessions. `pairing.py`: approves a computer. `sharing.py`: a project shared with a guest
- `moving.py`: about the person, chats from other AIs, download. `push.py`: notifications
- `mcp.py`: optional assistant connector (`TOOLS`). `routes.py`: `/api/*`. `worker_routes.py`: `/worker/*`. `state.py`: what the page shows
- `central.py`: start, `LOOPS` (a pass per person, shared threads), commands. `install.sh`: systemd. `window.py`: opens the installer (`core.LOCAL`: no server apart, no password). `demo.py`: page with invented data (`demo_creation.py`)

server/web/ (new files are served; link them in `index.html`, scripts in `scripts.html`)
- `text.js`: texts in English|Portuguese|Spanish (also `text_projects.js`, `text-channels.js`, `text_create.js`, `text_people.js`, `text_sharing.js`, `text_moving.js`, `text_attach.js`). `ui.js`: helpers. `lists.js`: draws the state. `live.js`, `live.css`: costs and AI conversation. `check.js`: quality. `balance.html`, `balance.js`, `balance.css`: plans. `connect.js`: adds an AI. `projects.js`, `projects.css`: spec, history, chat. `extras.js`: name, repositories. `ready.js`: AI-ready? `channels.html`, `channels.js`, `channels.css`: channels. `create.html`, `create.js`, `create.css`: creations. `places.js`: repository. `account.html`, `people.js`, `people.css`: sign-in, account. `sharing.js`, `share.html`, `shared.html`. `moving.html`, `moving.js`, `moving.css`, `unzip.js`, `chats.js`: coming from another AI. `phone.html`, `phone.js`, `sw.js`: phone. `nav.js`, `nav.css`: sidebar, places (`data-in`: where a block appears). `attach.js`, `attach.css`: files. `theme.js`: light, dark. `local.js`: own computer. `app.js`: refresh. `style.css`: colours, as variables

computer/ (runs on the user's computer)
- `worker.py`: loop, config. `job.py`: a task: copy, work, checks, delivery. `run.py`: runs Claude, Codex, Muse. `quota.py`: plan use. `copies.py`: a copy per task, `undo`. `readiness.py`: is a repository ready for AI? `rules.py`: checks of an optimization. `commands.py`: their prompts and permissions. `browser.py`: page tests. `edits.py`: applies edits of AIs that cannot open files. `project.py`: map, excerpts, secret removal. `checks.py`: checks after an edit (syntax, project tests)
- `install.py`: installer, menu (`setup`: what `docs/install.sh`, `install.ps1` run). `local.py`: server on this same computer, icon. `programs.py`: finds, installs, signs in the AIs. `connect.py`: finds a server, pairs with it. `background.py`: hidden processes, start at login. `install_text.py`: texts

download/: double-click files, tried and published by `download.yml`

docs/index.html, docs/site/: public page

tests/: one file per area, `common.py` is the base. Run: `python3 -m unittest discover tests` (one: `-p test_tasks.py`)

Rules
- No AI is mandatory: everything must work with any single one.
- Port 8787 serves only `/mcp`; port 8788 stays private; port 8789 serves only files being posted. A post must never go out twice. The server can never widen a computer's permissions.
- Memory: read one long text or file at a time, never all.
- Page content goes in through `textContent`; no inline scripts or styles (blocked by CSP).
- One person must never reach another's data: no caches by id (ids repeat between people), files only in `core.home()`, threads inside `core.acting`. A new endpoint needs a line in `tests/test_people.py`.
- New column or table with private text: add it to `core.SECRET`. Never use it in SQL conditions.
- Text in `TOOLS` and in prompts costs tokens in every use: keep it short.
- New source file: add it here (a test checks). Keep files under 16 KB; split by subject.
