English | [Português](docs/README.pt-BR.md) | [Español](docs/README.es.md)

# Skynet

![Skynet](docs/banner.png)

**[See the page that presents Skynet](https://ramonck.github.io/Skynet/)**

One private web page for all your AIs. You describe a task, and the orchestrator sends it to the cheapest AI that can do it well.

It works with a single AI or with many. None is mandatory.

## Install

**Paste one line. Skynet does the rest.** No server, API key or administrator, and nothing to install before.

**Mac:** press ⌘ and Space, type `Terminal` and press Enter. **Linux:** open the terminal. Paste this and press Enter:

```
curl -fsSL https://ramonck.github.io/Skynet/install.sh | sh
```

**Windows:** open the Start menu, type `PowerShell` and press Enter. Paste this and press Enter:

```
irm https://ramonck.github.io/Skynet/install.ps1 | iex
```

Then answer the questions and sign in to the AIs you already use: Claude, ChatGPT or Muse Code. One is enough. The Skynet page opens by itself, with no password. **Next time, just open the Skynet icon.**

<details>
<summary><b>Prefer a file to double-click?</b></summary>

[Download for Mac](https://github.com/ramonck/Skynet/releases/latest/download/Skynet-Mac.zip) (unzip it and open `Skynet.command`) · [Download for Windows](https://github.com/ramonck/Skynet/releases/latest/download/Skynet-Windows.cmd)

They do the same as the line. They are not signed, which is a paid registration with Apple and Microsoft, so the system warns you the first time:

- **Mac:** it says Apple could not verify the file. Close the warning, open System Settings > Privacy & Security, and click Open Anyway. The line above gives no such warning.
- **Windows:** if "Windows protected your PC" appears, click More info and then Run anyway. The browser may also ask whether to keep the file.
</details>

<details>
<summary><b>Folders, updates, uninstalling</b></summary>

- **Your folders:** on the page, in Settings, "Add a project folder" opens a window to choose one and what the AIs may do in it.
- **Only on this computer:** the page answers only at `127.0.0.1`, to the browser opened by the icon. Projects, history and keys stay in `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`). Copy that folder to have a backup.
- **While the computer is on:** Skynet starts when you log in and works while the computer is awake. For tasks at any hour, or the phone, use [a server](#what-the-server-needs). For now, projects do not move from one to the other.
- **Update:** paste the same line again. Everything stays.
- **Uninstall:** Mac and Linux: `~/.skynet-python/*/bin/python3 ~/.skynet/install.py uninstall`. Windows: `& (gi "$env:LOCALAPPDATA\SkynetPython\*\python.exe") "$env:LOCALAPPDATA\Skynet\install.py" uninstall`. It asks before erasing your projects.
- Videos in channels also need [ffmpeg](https://ffmpeg.org/download.html).
</details>

## At a glance

- **Small server:** Python only, no dependencies. In tests it used 34 MB of memory for one person and 66 MB with 50 accounts.
- **Files in a request:** photos, PDF, Word, Excel, PowerPoint and text, up to 25 MB each, by button, drag or paste, also on the phone. The AI receives only the text that matters to the request, and pictures go only to an AI that proved it can see them. Files are encrypted, belong only to who attached them, and are erased with their task (30 days) or with the schedule that uses them.
- **Schedules:** daily or weekly tasks, showing in advance which AIs will work.
- **Reviews:** a second AI can check the result.
- **Languages:** English, Portuguese and Spanish.

## Create from start to finish

![A creation, from the analysis to the proof of each criterion, with invented answers](docs/creation.png)

Say what you want: an app, an animation, a drawing, a document or a change in a project. Skynet does the rest without asking:

1. **Analysis:** compares approaches, chooses one, and looks at the project's history to fill in what you did not say.
2. **Prototype:** when it helps, a sketch or a digital twin that simulates the real situation. What it shows goes into the spec.
3. **Spec and tests:** the full scope, and the criteria that decide if the result is right. The tests are written before the result.
4. **Creation and proof:** pages open in an isolated browser and the tests really run. Failures go back for correction. AI checks judge what code cannot.

It asks only when any guess would make the result useless. "Ready and proved" means every criterion passed; otherwise it says which did not. The spending cap and folder permissions always apply.

The tests run in the browser of a connected computer (Chrome, Edge or Chromium; `"browser": false` in `config.json` turns this off). Without one, they run on Skynet's page while the creation is visible. A creation makes about 4 to 12 AI calls.

## See the AIs working

![Live costs and the conversation between the AIs, with invented data](docs/live.png)

The page shows, live, what each AI says to the others, the step each task is in, why a task is waiting, and the cost and tokens of each AI. The image uses invented data. To see it on your machine without any account: `python3 server/demo.py`.

**Money appears only for pay-per-use AIs**, such as OpenRouter and other API keys. Monthly plans, such as Claude and ChatGPT, show tokens and, when Claude Code reports it, the share of the quota used. They never count as spending. Providers charge in dollars; the page in Portuguese shows reais, converted with the daily selling rate of the Central Bank of Brazil (PTAX), without card taxes.

**Monthly plans are used evenly**, so that all of them last until their limits reset. The right AI for the task comes first; among those that can do it, the one with most room starts. Skynet reads the five-hour and weekly limits from Claude Code, Codex and Muse Code on your computer, without using tokens. A plan that does not report its limits is compared by tokens, and the page marks it as an estimate. When no plan can do the task, a pay-per-use AI takes it, within your cap. If an AI fails or reaches its limit before changing any file, another one takes the task, at most twice. You can switch the balance off on the page.

When a provider does not report the cost, fill in its prices when adding the AI and the page shows an estimate, marked with ≈, that also counts towards the cap. Without prices it says "cost not reported".

## Projects

![The sidebar with the projects, in the light and dark themes, with invented data](docs/themes.png)

The projects are on the left: click one to open it, or "New project" to start another. Each has its own repository, context, spec and history. The button at the foot of the sidebar switches between the light and dark themes. "Settings" is where you add, change, test and remove AIs at any time.

- **Finds the repository for you:** connect GitHub once and just say what you want. Skynet keeps an index of your repositories, made without using tokens, recommends the right one or a new private one, and goes on after one click. When an AI has to choose, it reads only names and one line about each repository ([rules](docs/repositories.md)).
- **Starts from GitHub:** paste the address of a private or public repository, or choose it from the list after connecting GitHub on the page. Public ones can be read without connecting. Writing the address in the request is enough too: Skynet opens the project by itself, and says so when it still needs you to connect GitHub.
- **No folder needed:** every AI gets the code straight from GitHub: the server picks the files that matter and sends them as text. Claude Code, Codex and Muse Code still run on your computer, but open none of its folders. Changes go to a separate branch and a pull request.
- **Large repository?** Connect its folder. Skynet recognizes that it is the same repository, Claude searches all the files by itself, and changes are saved in that folder, after its tests. Straight from GitHub, each request takes up to 80,000 characters of code, and the project's tests do not run.
- **More than one repository:** optionally, a project reads up to 5 others as context. You choose the one that saves the changes, and the others are never changed. If one cannot be read, the request stops and says so.
- **A loop with the repository:** each request starts from the open pull request, or from the main branch once it is merged. The changes come back to it, and so do the documents and pages Skynet creates, in `docs/skynet/`, when the repository is private.
- **Merged by itself:** an AI checks every change, even of simple requests, and then Skynet merges the pull request. It does not merge when the repository's own tests fail, when there is a conflict, when the repository asks for a person's review, or when you changed the pull request yourself. Without tests in the repository, it waits 10 minutes and only the AI's check counts. The project's history says what happened. To review everything yourself, protect the main branch on GitHub with a required review.
- **Rename** a project next to its title. Its history, spec and schedules stay.
- **GitHub key:** the page opens GitHub with the permissions already filled in (contents, pull requests, reading the results of tests, and creating repositories, but not deleting them). Choose "All repositories" so that Skynet can find and create them, or only the ones you want. The key is encrypted on the server and never goes to an AI or a computer.
- **Spec first:** before the first change to files, an AI writes the project's spec, records its assumptions and goes on by itself. It asks you only when the context and the history are not enough. You can read and change the spec at any time.
- **History:** requests, answers, questions and every version of the spec stay until you delete the project. Each new request takes along only the parts that matter, chosen without using tokens.
- **Chat without history:** for quick things outside a project. "New chat" erases it, and so do 24 hours. For something simple, your usual AI is faster.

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
| Muse Code (Meta) | yes, without web research | excerpts, if shared | yes, if shared, in Git folders |
| API | yes, from what the model knows | excerpts, if shared | yes, if shared, in Git folders |

Projects that come from GitHub need no folder and no sharing: all of them read excerpts and edit by pull request.

## Optimized for AI first

An AI pays for everything it reads, so a messy repository makes every request expensive. When a project's repository comes in, Skynet measures it with plain rules, without using tokens: context file, index, size of the files and complexity.

- **Not ready?** Optimizing is the project's first task, before any other request. An AI writes a short `AGENTS.md` with the index and, when it is safe, divides large files and complex functions.
- **Safe means proved:** code is only moved in a connected folder whose tests (`check`) pass before and after, no function may disappear, and tests cannot be changed. Otherwise only the index is written, and the page says why. In projects that work straight on GitHub, the index arrives as a pull request.
- **Before and after** are on the project's page, with what the optimization used. "Undo" takes everything back for 30 days, unless you changed the same lines later.
- Projects you already had are measured for free, and optimized only when you send the next request.

## Several AIs at once

- A large request is divided into parts with separate files. The parts run together, and one last task checks the whole.
- Your computer runs up to 3 tasks at the same time (`parallel` in `config.json`). API AIs also work side by side.
- Each task that changes files works in its own copy of the project and brings back only what it changed. If someone changed the same lines meanwhile, it starts again from the current files instead of overwriting them.
- The cost of each paid call is reserved before it starts, so simultaneous calls do not pass the monthly cap together. The reservation is an estimate.
- Projects with submodules or Git LFS cannot be copied this way: one task at a time changes them, and their code is not reorganized.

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

## Coming from another AI

Open "Come from another AI" in the sidebar. You do not start from zero:

- **Conversations:** ask Claude or ChatGPT for the export of your data and choose the .zip on the page. It is read on your device, and only the conversations you pick go to your server, encrypted, into the history of a project. From long ones come the beginning and the end. Up to 300 per project.
- **About you:** copy a ready question, send it to your old AI and paste its answer. Every request takes it along, with any AI. Up to 3,000 characters, because it uses tokens each time.
- **Leaving is just as easy:** "Download everything", inside the context of a project, gives you its context, spec and whole history in one text file.

## On your phone

Open the page on the phone and add it to the home screen. Then click your name and turn notifications on: Skynet tells you when something is ready, did not work, was posted or needs you, even with the page closed. On iPhone and iPad this works only from the home screen (iOS 16.4 or later).

What passes through Apple, Google, Mozilla or Microsoft is an empty signal. The phone then asks your server what happened; outside the private network, it only says that there is news.

## Several people

One server serves up to 50 people, and each has their own things.

- **Coming in:** the page asks who you are. Whoever installed the server chooses a name at the first sign-in, with the password created during installation. By default the session ends with the browser; "Only I use this device" keeps it for 7 days.
- **Who can have an account:** only people invited by whoever installed the server. Click your name, then "Invite someone": the link works once, for 7 days.
- **What is yours:** projects, history, AI keys, GitHub access, computers, assistants, channels, language, spending and cap. Each person has a separate database file. Nobody sees or uses what is yours on the page, not even whoever installed the server.
- **Sharing a project:** off until you turn it on, in the project, one person at a time. "Only see" shows the context, spec and history. "See and send requests" also lets the person ask: the request runs on their AIs and their cap, and the answer goes into the history of the project. Guests do not change files or your spec.
- **The limit of that:** whoever controls the machine as root can read everything on it. Only join a server of someone you trust. Free models installed on the server itself, such as Ollama, can be used by everyone.
- **Private network:** each person needs Tailscale access to the server. Share only this machine with them.
- **Forgotten password:** `sudo skynet as NAME password`. Other commands also accept `as NAME`; without it, they are for whoever installed the server. `sudo skynet people` lists the accounts.
- **Updating from an older version:** everything that exists goes to the first person, with the same password and tokens.

## A server that stays on (optional)

You do not need it to start. A server is for tasks at any hour, for the phone and for more than one computer.

[What it needs](#what-the-server-needs) · [how it fits together](#how-it-fits-together) · [the steps, with links](#the-steps)

### What the server needs

A small cloud server (VPS), a mini PC or an old computer that stays on.

| | Minimum | Good to know |
|---|---|---|
| System | Debian 11+ or Ubuntu 22.04+, with systemd | The installer uses `apt` and systemd |
| Processor | 1 core | 2 cores make channel videos faster. No graphics card needed |
| Memory | 1 GB | Idle, Skynet used 34 MB with one person and 66 MB with 50 accounts, and 79 MB with 49 of them running tasks. Large texts, files and videos are read from disk in pieces. Making a video added up to 170 MB, one at a time. The service never passes 800 MB |
| Disk | 10 GB | Skynet itself takes under 1 MB. The rest is for the system, ffmpeg, history, videos and temporary copies of repositories (up to 400 MB each) |
| Software | Python 3.9+ | Already in these systems. The installer adds ffmpeg, used only by channels |
| Network | Internet access, going out | No port to open on the router or firewall: Tailscale makes the private connection |

The AIs do not run on this server, so it can be small. The exception is [Ollama](https://docs.ollama.com/linux) on the same machine: then the model you choose decides the memory, usually 8 GB or more.

Just want to look? `python3 server/demo.py` opens the page with invented data on your own computer, with nothing to install besides Python.

### How it fits together

```mermaid
flowchart TB
  assistant["MCP assistant<br/>(optional)"]
  subgraph devices["Your phone and computers"]
    page["Web page"]
  end
  subgraph pc["Your computer (optional)"]
    worker["Skynet worker"] --> clis["Claude Code, Codex,<br/>Muse Code"] --> folders["Your project folders"]
  end
  subgraph server["Your server"]
    web["Page and computers<br/>port 8788, private"] --> core["Queue, schedule,<br/>orchestrator"] --> db[("Encrypted<br/>history")]
  end
  subgraph out["Internet services"]
    apis["AIs by API: DeepSeek,<br/>Qwen, Gemini, others"]
    github["GitHub"]
    social["YouTube, Instagram,<br/>TikTok (channels)"]
  end
  page == "Tailscale" ==> web
  worker == "Tailscale: asks for tasks" ==> web
  assistant -. "Funnel, port 8787, token" .-> core
  core -- "HTTPS" --> out
```

Thick lines are private, inside your Tailscale network. Your computer always calls the server, never the other way round. The dotted line exists only if you turn on the assistant.

### The steps

| Step | Where | Links |
|---|---|---|
| 1. [Install the server](#1-server) and copy the history key | Server | [install.sh](server/install.sh) |
| 2. [Open the page in private](#2-private-access) | Server, phone, computer | [Download Tailscale](https://tailscale.com/download) · [tailscale serve](https://tailscale.com/docs/reference/tailscale-cli/serve) |
| 3. [Connect at least one AI](#3-connect-at-least-one-ai): a key by API... | Web page | Keys: [DeepSeek](https://platform.deepseek.com/api_keys) · [Gemini](https://aistudio.google.com/apikey) · [OpenRouter](https://openrouter.ai/keys) |
| ...or a subscription you already pay for | Your computer | [Claude Code](https://code.claude.com/docs/en/quickstart) · [Codex](https://developers.openai.com/codex/quickstart?setup=cli) · [Muse Code](https://dev.meta.ai/docs/muse-code/subscriptions) · [Python](https://www.python.org/downloads/) · [install.py](computer/install.py) |
| 4. [Start a project](#projects) from a GitHub repository | Web page | [Your repositories](https://github.com/settings/repositories) |
| 5. Optional: [channels that post by themselves](#channels-that-post-by-themselves) | Web page | [Gemini key](https://aistudio.google.com/apikey) |
| 6. Optional: [talk through an assistant](#4-optional-talk-through-an-assistant) | Server | [tailscale funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel) |
| 7. Optional: [invite other people](#several-people) | Web page | [Share the machine in Tailscale](https://login.tailscale.com/admin/machines) |
| 8. Optional: [use it on the phone, with notifications](#on-your-phone) | Phone | [Tailscale for the phone](https://tailscale.com/download) |

### 1. Server

On a machine that meets the [requirements](#what-the-server-needs):

```
git clone https://github.com/ramonck/Skynet.git skynet
cd skynet/server
sudo bash install.sh
```

It asks for the password of the web page. To choose the time zone: `sudo SKYNET_TZ=America/New_York bash install.sh`

**Then keep a copy of the history key** in a password manager. Without it, nobody can recover the project history: `sudo cat /etc/skynet/history.key`

### 2. Private access

Install [Tailscale](https://tailscale.com/download) on the server and on your devices, with the same account. On the server:

```
sudo tailscale up
sudo tailscale serve --bg --https=443 http://127.0.0.1:8788
```

Open the address shown by `sudo tailscale serve status`. Then turn Tailscale off on your phone: the page must stop opening. **Never publish port 8788 on the internet.**

### 3. Connect at least one AI

**Subscriptions (Claude, ChatGPT or Muse Code), on your computer:**

1. On that computer, paste [the same line](#install). It finds your Skynet on your Tailscale network. For another address, copy the line from the page, in Settings, "Connect a computer".
2. Your Skynet page opens. If its code is the same as in the installer window, click "Yes, connect". There is no token to copy.
3. Sign in to your subscriptions in the browser. Muse Code must use its own subscription, which is not the paid plan of the Muse app: with an API key it would charge per use, so Skynet does not use it.
4. Choose a project folder. To add others later, open `install.py` in `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`) as in "Uninstall" above, with `folders` instead of `uninstall`.

It then runs without a window and starts by itself when you log in. The commands `stop`, `start`, `status`, `log` and `uninstall` also work.

If you used `worker.py` in an open window before, close that window.

**APIs, with no computer needed.** Open the web page: it asks for the service and its key, checks the key, shows the models and tests the one you choose with one tiny question.

DeepSeek, Qwen, Kimi, GLM, MiniMax, OpenRouter, Muse (Meta), OpenAI, Gemini, Grok and Ollama (free models on the same machine) are built in. Qwen, Kimi, GLM and MiniMax have separate options for accounts in China. Any other service with an OpenAI-style chat completions endpoint works by its `https://` address. An address inside your own network can only be added on the server: `sudo skynet provider my-ai http://127.0.0.1:1234/v1`

The page never shows a saved key again. The monthly cap, `sudo skynet cap 5`, adds up the cost the provider reports. OpenRouter reports it; DeepSeek and others may not. So **always set a spending limit at the provider too**.

### 4. Optional: talk through an assistant

An assistant that supports MCP, such as Muse, can send tasks for you. The web page keeps working without it. This publishes only port 8787, protected by a token:

```
sudo skynet token connector muse
sudo tailscale funnel --bg --https=8443 http://127.0.0.1:8787
```

Give the assistant `https://YOUR-SERVER.YOUR-TAILNET.ts.net:8443/mcp` with Bearer authentication. Type the token only in its secure credentials field, never in the chat.

## Project settings

The installer keeps `config.json` in `~/.skynet` (Windows: `%LOCALAPPDATA%\Skynet`). After changing it, stop and start Skynet. For each project:

- `edit`: AIs may change files. Only works in Git folders, so you can undo. Commit first. AIs other than Claude also need `share`.
- `web`: Claude may search the web.
- `share`: other AIs may receive excerpts of the files. Those excerpts go to the company behind the AI. With `edit` also on, they may propose changes, which this computer checks and saves.

- `check`: the command that tests the project, such as `npm test`. It runs on your computer after each edit, with your user's access, so it also runs code an AI has just changed. Leave it out if you do not want that.

The server cannot change these permissions.

## Channels that post by themselves

Tell the idea once: a starting story with characters, a subject, or one drawing per day. Every day Skynet writes the script, checks it, makes the pictures, voice and subtitles, checks the result and posts, without asking you. Characters keep the same look, and stories can continue from one post to the next. If a post does not pass the checks, nothing goes out that day and the page says why. Try it first with **Test without posting**.

![A channel on the page, with invented data](docs/channels.png)

What you need:

- **Pictures and voice:** one Gemini key with billing on, or another service in the OpenAI format. With the suggested models, a video of 6 scenes costs about US$ 0.22, plus the text if that AI is pay per use. One per day is about US$ 7 per month, above the default cap of US$ 5: `sudo skynet cap 10`.
- **An AI that sees pictures** (optional, recommended): it checks the pictures before posting. Without one, they go out unchecked and the page warns you.
- **ffmpeg** on the server. `install.sh` installs it.

| Network | Posts by itself | What it asks for |
|---|---|---|
| YouTube | yes, in public | a free Google app in Personal mode |
| Instagram | yes, in public | a professional account, a Meta app for your own account and a public address for the files |
| TikTok | no: the video arrives in your TikTok app and you tap to post | an app with the Content Posting API |

TikTok keeps posts of unaudited apps private, and its rules refuse private tools made for your own accounts. Instagram downloads the file from your server: `sudo tailscale funnel --bg --https=10000 http://127.0.0.1:8789` publishes only port 8789, which serves only files being posted, under secret names.

Every post carries the network's label for content made with AI where the network's API has one. YouTube accepts AI videos but does not pay for channels that look mass produced or repetitive, so an original idea matters.

## Spending fewer tokens

- Claude gets a short prompt, only the tools it needs and a small project map. In one test the starting context fell from 97,000 to about 12,000 characters.
- In projects over 100 KB, a cheaper AI, when there is one, reads only the project map and names the files. The main AI starts from them.
- Thinking is limited by level: low, medium or high effort.
- Dependencies, builds, logs, lock files and minified files are never read.
- A request takes along at most 3,000 characters of the project's history. A follow-up carries the last request and a shortened answer.
- Keep a short `AGENTS.md` in each project.
- Turn off paid extra usage in your Claude and ChatGPT accounts. Otherwise they may charge instead of reporting that the limit was reached.

## Security

- The AIs have no terminal. Only the `check` command you set runs on its own. Claude stays inside the project folder and cannot read `.env`, `.pem` or `.key` files.
- Muse Code runs with all its tools off, and with the option that lets Meta train on your content off.
- Claude, ChatGPT and Muse Code logins stay on your computers. API keys stay on the server, readable only by the service and root.
- Common secret formats are removed from results and excerpts. This filter cannot catch everything, so keep secrets out of projects.
- Whoever controls the server can read tasks and create new ones, within the limits of each `config.json`.
- Lost a token? Create it again with the same name, or run `sudo skynet revoke NAME`.
- **Encryption:** requests, answers, specs, context and history are encrypted in each person's database (AES-256-GCM). The key is in `/etc/skynet/history.key`, outside the data folder. **Keep a copy of it in a password manager: without it, nobody can recover the history.**
- **What encryption covers:** someone who gets only the database, or a backup of it, cannot read the texts. It does not protect against someone who controls the running server or knows the page password, and the AIs you use receive the text they work on. The GitHub key is encrypted too. Project names, dates, costs and the keys of AI providers are not.
- **Updating from an older version:** existing texts are encrypted at the first start. Backups made before that stay readable, so delete them. To go back, `sudo skynet decrypt FILE` saves a readable copy of the database.
- Tasks leave the list after 30 days. The history of a project stays until you delete the project.

## Status

Early version. The tests, including the installer, run on Windows, Mac and Linux at every change, with a simulated AI. The real Claude Code, Codex and Muse Code programs were tested only on Linux, with simulated model answers. The API providers were tested against a simulated service only. Tailscale, real accounts and a real restart of a Windows or Mac computer still need testing.

Tests: `python3 -m unittest discover tests`
