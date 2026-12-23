# Spec: creating from start to finish

One request, no questions, a finished and tested result. Code: `server/creation.py` (stages), `server/pages.py` (real test in a browser).

## Stages
| Stage | What happens | Goes on when |
|---|---|---|
| repo | Only for a new project, with GitHub connected: recommends where to keep it ([repositories.md](repositories.md)) | The owner chooses with one click |
| analysis | Reads the request, the project's context, spec and history. Compares approaches, chooses one, picks type, level, prototype and research | The answer has the fields asked. Asks the owner only when any guess would make the result useless |
| research | Only if current facts matter | Always: what is missing becomes an assumption |
| prototype | None, a sketch, or a digital twin: a simulation of the real thing that runs scenarios and reports numbers | The page was written |
| trial | The prototype runs in a browser. Its findings go into the spec | It ran, or no browser appeared in 3 minutes |
| spec | Full scope and numbered evals: `E1 [test]` is proved by code, `E2 [review]` is judged by an AI | There are evals and the quality check approves |
| tests | Pages only. Written before the page exists | Every `[test]` eval has a test; one without becomes `[review]` |
| build | Creates it. The evals are the criteria of the quality check | The quality check ends |
| check | The page opens in a browser and the tests run | All pass. If not: correct the page, then check the tests against the spec, then correct the page again |
| film | Videos only, when a service of pictures and voice was chosen: makes pictures, voice and subtitles from the script, and an AI that sees pictures looks at them | The MP4 passes the technical check |

## Several AIs at once
For `folder`, the spec may end with `PARTS:`: up to 6 parts, the files each one owns and what must come before. Parts with separate files run at the same time (`server/parallel.py`), each in its own copy of the project. Then one last task looks at the whole, and only it is checked against the evals. If a part fails, one AI goes on from the files as they are. If nothing could run at the same time, it stays a single task, which is cheaper. A repository that is not ready for AI is optimized before the first stage (`server/optimize.py`).

## Rules
- `done` means every eval passed. Anything failed or not checked ends as `doubt`, showing which. The page says apart when no AI managed to check the work: if one fails at it, another tries before that.
- Only the analysis may ask the owner, at most twice. Later doubts are decided by the AI and written down as assumptions.
- A stage is tried 3 times. The spending cap, the queue limit and the permissions of each folder always apply; when they block, the creation waits and says why.
- Every creation belongs to a project. Without one, a project is created, kept on the server. A GitHub address in the request opens that repository instead. A project that has files is never worked on without them: the creation waits and says why.
- Files in a connected folder change only if the owner's `config.json` allows. The project's own tests (`check`) then replace the browser test.
- A page made by an AI never touches Skynet: sandboxed, separate origin, no network.

## Types
`document` (Markdown), `app`, `animation`, `drawing`, `video` (a real MP4, called `film` in the code; without a service of pictures and voice, an animated page) and `folder` (edits in the connected folder).
