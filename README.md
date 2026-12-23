English | [Português](docs/README.pt-BR.md) | [Español](docs/README.es.md)

# Skynet

![Skynet](docs/banner.png)

One private web page for all your AIs. You describe a task, and the orchestrator sends it to the cheapest AI that can do it well.

It works with a single AI or with many. None is mandatory.

```
Web page > server (queue, schedule, orchestrator) > your computer: Claude Code, Codex (ChatGPT)
                                                  > APIs: DeepSeek, Qwen, Kimi, GLM, MiniMax, OpenRouter, OpenAI, Gemini, Grok, Ollama, others
```

- **Small server:** Python only, no dependencies. It used about 60 MB of memory in tests.
- **Schedules:** daily or weekly tasks, showing in advance which AIs will work.
- **Reviews:** a second AI can check the result.
- **Languages:** English, Portuguese and Spanish.

## See the AIs working

![Live costs and the conversation between the AIs, with invented data](docs/live.png)

The page shows, live, what each AI says to the others, the step each task is in, why a task is waiting, and the cost and tokens of each AI. The image uses invented data. To see it on your machine without any account: `python3 server/demo.py`.

When a provider does not report the cost, fill in its prices when adding the AI and the page shows an estimate, marked with ≈, that also counts towards the cap. Without prices it says "cost not reported".

## How the AI is chosen

Fixed rules decide, so choosing costs no tokens.

1. The task gets a level: simple, medium or hard. You can also set it.
2. AIs you already pay for, or that are free, come first.
3. Pay-per-use APIs come last: when nothing else can do it, when limits are reached, when no computer comes online within 60 minutes, or when you mark the task as urgent.
4. If an AI is unavailable, the next one takes over. If a task is too hard for the model, it moves up one level.

| Level | Claude | ChatGPT (Codex) | API |
|---|---|---|---|
| Simple | Haiku | low effort | AI marked simple |
| Medium | Sonnet | medium effort | AI marked medium |
| Hard | Opus | high effort | AI marked hard |

What each AI can do:

| | Text and research | Read projects | Edit projects |
|---|---|---|---|
| Claude Code | yes | yes | yes, in Git folders |
| Codex (ChatGPT) | yes | excerpts, if shared | yes, if shared, in Git folders |
| API | yes, from what the model knows | excerpts, if shared | yes, if shared, in Git folders |

## Quality check

Skynet checks the work before delivering it. The effort follows the task:

| Task | Check |
|---|---|
| Any edit | Free, on your computer: files that stopped being valid (Python and JSON), and your project's tests when `check` is set |
| Simple | No AI check |
| Medium | One short check by a cheap AI, skipped when your project's tests passed |
| Hard | A check by a medium AI |

- A problem sends the work back: once at most for simple and medium tasks, twice for hard ones. If a problem remains, the task says so instead of looking finished.
- Edits written by APIs are checked before they touch a file. Claude Code and Codex save first, and the check reads what changed.
- With several AIs, another one checks when that costs nothing extra. With one, it checks its own work in a new conversation, which catches less.
- If an AI lacks something essential, Skynet looks at the past work of the same project first, without spending tokens. Only then does the task show "Needs you".
- The page shows the cost of the checks in each task and in the month.
- A check reduces mistakes. It does not guarantee there are none.

## Install

### 1. Server

You need Debian 11+ or Ubuntu 22.04+ with 1 GB of memory, or any machine that stays on.

```
git clone https://github.com/ramonck/AI-Central.git skynet
cd skynet/server
sudo bash install.sh
```

It asks for the password of the web page. To choose the time zone: `sudo SKYNET_TZ=America/New_York bash install.sh`

### 2. Private access

Install [Tailscale](https://tailscale.com/download) on the server and on your devices, with the same account. On the server:

```
sudo tailscale up
sudo tailscale serve --bg --https=443 http://127.0.0.1:8788
```

Open the address shown by `sudo tailscale serve status`. Then turn Tailscale off on your phone: the page must stop opening. **Never publish port 8788 on the internet.**

### 3. Connect at least one AI

**Subscriptions (Claude or ChatGPT), on your computer:**

1. Install Python 3.9+ and [Claude Code](https://claude.com/claude-code), [Codex](https://developers.openai.com/codex), or both. Log in once.
2. On the server, run `sudo skynet token computer my-pc`. The token appears once.
3. Copy the `computer` folder to a place outside your projects, and copy `config.example.json` to `config.json`.
4. Fill in the address, the token and your folders. On Windows use `C:/Projects/my-site`.
5. Run it and keep the window open:

```
python3 worker.py     (Mac, Linux)
python worker.py      (Windows)
```

**APIs, with no computer needed.** Open the web page: it asks for the service and its key, checks the key, shows the models and tests the one you choose with one tiny question.

DeepSeek, Qwen, Kimi, GLM, MiniMax, OpenRouter, OpenAI, Gemini, Grok and Ollama (free models on the same machine) are built in. Qwen, Kimi, GLM and MiniMax have separate options for accounts in China. Any other service with an OpenAI-style chat completions endpoint works by its `https://` address. An address inside your own network can only be added on the server: `sudo skynet provider my-ai http://127.0.0.1:1234/v1`

The page never shows a saved key again. The monthly cap, `sudo skynet cap 5`, adds up the cost the provider reports. OpenRouter reports it; DeepSeek and others may not. So **always set a spending limit at the provider too**.


### 4. Optional: talk through an assistant

An assistant that supports MCP, such as Muse, can send tasks for you. The web page keeps working without it. This publishes only port 8787, protected by a token:

```
sudo skynet token connector muse
sudo tailscale funnel --bg --https=8443 http://127.0.0.1:8787
```

Give the assistant `https://YOUR-SERVER.YOUR-TAILNET.ts.net:8443/mcp` with Bearer authentication. Type the token only in its secure credentials field, never in the chat.

## Project settings

In `config.json`, for each project:

- `edit`: AIs may change files. Only works in Git folders, so you can undo. Commit first. AIs other than Claude also need `share`.
- `web`: Claude may search the web.
- `share`: other AIs may receive excerpts of the files. Those excerpts go to the company behind the AI. With `edit` also on, they may propose changes, which this computer checks and saves.

- `check`: the command that tests the project, such as `npm test`. It runs on your computer after each edit, with your user's access, so it also runs code an AI has just changed. Leave it out if you do not want that.

The server cannot change these permissions.

## Spending fewer tokens

- Claude gets a short prompt, only the tools it needs and a small project map. In one test the starting context fell from 97,000 to about 12,000 characters.
- In projects over 100 KB, a cheaper AI, when there is one, reads only the project map and names the files. The main AI starts from them.
- Thinking is limited by level: low, medium or high effort.
- Dependencies, builds, logs, lock files and minified files are never read.
- Follow-ups carry only the last request and a shortened answer.
- Keep a short `AGENTS.md` in each project.
- Turn off paid extra usage in your Claude and ChatGPT accounts. Otherwise they may charge instead of reporting that the limit was reached.

## Security

- The AIs have no terminal. Only the `check` command you set runs on its own. Claude stays inside the project folder and cannot read `.env`, `.pem` or `.key` files.
- Claude and ChatGPT logins stay on your computers. API keys stay on the server, readable only by the service and root.
- Common secret formats are removed from results and excerpts. This filter cannot catch everything, so keep secrets out of projects.
- Whoever controls the server can read tasks and create new ones, within the limits of each `config.json`.
- Lost a token? Create it again with the same name, or run `sudo skynet revoke NAME`.
- Tasks are deleted after 30 days.

## Status

Early version. It was tested on Linux with the real Claude Code and Codex programs and simulated model answers. The API providers were tested against a simulated service only. Windows, Mac, Tailscale and real accounts still need testing. Images and video are not supported yet.

Tests: `python3 -m unittest discover tests`
