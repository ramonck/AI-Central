# Spec: repositories that manage themselves

The owner describes what they want. Skynet finds the repository, or proposes a new one, and the owner confirms with one click. No address is ever typed. Code: `server/catalog.py` (index), `server/places.py` (choice).

## The index has three levels, from cheap to expensive
| Level | What it holds | Built by | Who reads it | Limit |
|---|---|---|---|---|
| 1. Repositories | One line for each: name and what it is about | Rules, from GitHub's list and the README | A cheap AI, once per new project | 3,000 characters in all, however many repositories exist |
| 2. Files of one repository | `AGENTS.md` and the map of files and names | An AI once (`optimize.py`), then rules | The AI doing the work | 6,000 characters for `AGENTS.md` |
| 3. Contents | The files that match the request | Rules (`project.excerpts`) | The AI doing the work | The room of each request |

An AI only goes down a level for the repository that was chosen. Level 1 also keeps up to 60 words of each README, to put the likely repositories first. They never go to an AI.

## Flow of a new project
1. **Known name:** when the request calls one repository by its name, that is the recommendation. No tokens.
2. **Otherwise** a cheap AI reads level 1 and answers four lines: use one, others to read, a name for a new one, why.
3. **The page asks once:** the recommended choice first, then a new private repository, another one, or none.
4. **After the click** the project keeps the choice, and the creation goes on: analysis, spec, tests, build ([creation.md](creation.md)). Changes arrive as a pull request.

A repository that already has a project brings the creation into that project, with its spec and history. An address written in the request is already a choice, so nothing is asked.

## Rules
- No repository is created or chosen without the owner's click. The AI's answer is only a recommendation; a name outside the index is ignored.
- After that choice, changes need no click: they go to a pull request, an AI checks them, and Skynet merges it (`merge` in `server/extras.py`).
- The merge waits for the repository's own tests. When there is no sign of any, it waits 10 minutes, in case they start late, and then only the AI's check counts. A required review on the main branch, set on GitHub, keeps the last word with the owner.
- New repositories are always private. Skynet never deletes one or changes its settings.
- Use an existing repository only when the request belongs to it. The same technology is not enough.
- If no AI is available, or its answer makes no sense, the owner still gets the choice, with a new repository as the recommendation.
- Without GitHub connected, everything works as before, and the project stays on the server.

## A copy of the index on GitHub
Optional, in Settings, and created only after the owner's click: a private repository named `skynet-index`, with level 1 in `repositories.md` (one line for each repository, easy to search) and an `AGENTS.md` that tells any AI how to use it. It survives a lost server, and AI tools outside Skynet can read it.

- Skynet works from its own encrypted copy, which is faster, and never reads this one back. It can always build the index again from GitHub.
- It is written only when something changed, straight on the main branch. That is the one exception to the pull request rule, because nobody else works in it.
- Before every update Skynet checks that the repository is still private. If it is not, it stops and says so.
- A new server finds an index made earlier and goes on with it, after the same click.
- Turning it off stops the updates. The repository stays until the owner deletes it on GitHub.

## Privacy
Rules build the index on the server, and it is encrypted there. The names and lines that fit in level 1 go to the one AI that makes the choice, including those of private repositories. No file goes with them. Secrets are removed first.

## Permission
The key asks for contents, pull requests, reading the results of a repository's tests (`Actions` and `Commit statuses`, read only, so that a change can wait for them before it is merged) and `Repository creation`, which cannot delete a repository or change its settings. It does not ask for `Administration`, which can. With a key that does not create, the page opens GitHub's own form, already filled in, and goes on after it.

## Upkeep
The list is read again every 30 minutes, and before a choice when it is more than 2 minutes old: one call for each 100 repositories. A README is read again only after its repository changed. Archived repositories stay out.
