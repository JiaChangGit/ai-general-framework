# agf start

[Back to the 8 commands](../cli.md) · Chinese original: [start.md](../../cli/start.md)

Pick up the work: where each project stands, leave a hand-off, record a lesson.

```console
python scripts/agf.py start
python scripts/agf.py start step --root ../my-project
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf start`

Every project in a folder: where it stands and what waits for a person

`agf start [FOLDER]`

| Option | What it does |
|---|---|
| `FOLDER` | Repositories, or folders that hold them (default: this folder) |

### `agf start step`

Record one finished step and rewrite the page a new conversation reads first; without options, show it

`agf start step`

| Option | What it does |
|---|---|
| `--done DONE` | what was done in this step (repeatable) |
| `--why WHY` | a decision and its reason (repeatable) |
| `--next NEXT_STEPS` | what comes next, in order (repeatable); replaces the earlier list |
| `--wait WAIT` | what only the user can decide or do (repeatable); it stays on the page until it is answered |
| `--answered NUMBER` | the number of a waiting matter that the user has settled (repeatable) |
| `--root ROOT` | Project folder (default: the current folder) |

### `agf start pack`

For another computer: put preferences, habits and hand-offs into one file that you carry yourself

`agf start pack [FOLDER]`

| Option | What it does |
|---|---|
| `FOLDER` | One project, or a folder with several projects in it (default: this folder) |
| `--output FILE` | The file to write (default: in your home folder, with the date in its name) |
| `--apply` | Do it; without this it only shows what would happen |

### `agf start unpack`

Open that file on the new computer; nothing there is overwritten

`agf start unpack FILE [FOLDER]`

| Option | What it does |
|---|---|
| `FILE` | The file that `agf start pack` made |
| `FOLDER` | One project, or a folder with several projects in it (default: this folder) |
| `--apply` | Do it; without this it only shows what would happen |

### `agf start tidy`

Move old progress notes out of a long hand-off file

`agf start tidy PATH`

| Option | What it does |
|---|---|
| `PATH` | The hand-off file |
| `--keep KEEP` | How many of the newest notes stay (default 5) |
| `--apply` | Do it; without this it only shows what would happen |

### `agf start lesson add`

Record a lesson: stuck twice, misled by a tool, corrected by the user

`agf start lesson add --input INPUT`

| Option | What it does |
|---|---|
| `--input INPUT` | JSON with topics, context, evidence and suggestion |
| `--root ROOT` | The project folder (default: this folder) |
| `--same-as SAME_AS` | The lesson came back: raise this record's recurrence instead of adding one |
| `--distinct` | It only looks like an open lesson; record it on its own |

### `agf start lesson list`

Lessons without a decision, those that came back first

`agf start lesson list`

| Option | What it does |
|---|---|
| `--target TARGET` | Also read this project's own records (repeatable; default: this folder) |
| `--status {open,adopted,rejected,all}` | Show only this state (default: open) |

### `agf start lesson collect`

Collect the lessons of projects into the framework

`agf start lesson collect --target TARGET`

| Option | What it does |
|---|---|
| `--target TARGET` | The project to collect from |
| `--apply` | Do it; without this it only shows what would happen |

### `agf start lesson status`

Decide a lesson: adopted or rejected

`agf start lesson status ID {open,adopted,rejected} --reason REASON`

| Option | What it does |
|---|---|
| `ID` | The id, as the list shows it |
| `{open,adopted,rejected}` | open, adopted or rejected |
| `--reason REASON` | Why, and where it was put to use |

### `agf start lesson publish`

Write a summary of lessons that may be published

`agf start lesson publish ID`

| Option | What it does |
|---|---|
| `ID` | The id, as the list shows it |

<!-- agf commands: end -->

## Details and known pitfalls

### Every project at once

```console
python scripts/agf.py start ~/src
```

Give it a folder that holds several projects (or the projects themselves). For each one it lists the branch, uncommitted files, finished branches that nobody merged, the distance to the remote, a remote without a licence file, framework rules that are out of date, and when temporary grants end. What needs a person is under `waiting`; a merge comes with one line to paste.

It only reads and does not use the network, so the distance to the remote is the one of the last fetch. A push is a number without a command: some branches must stay on this machine, and Git cannot tell which.

### Record every finished step

After every finished step, use `agf start step`. For example:

```bash
agf start step --done "The board shows memory use" --why "A bar, because it must be clear at a glance" --next "Lesson five: interrupts"
```

It keeps the step in `.agf/steps.jsonl` and rewrites the part "現在" (now) of the hand-off file: where the work stands, what comes next, what waits for the user, and why things were decided. That part keeps only the newest entries, so it does not grow; the rest of the file is not touched. Which files changed and how the last check ended is found by the program; it sees a check only when it ran through `agf check run -- COMMAND`.

- Where it writes: the first of `.ai/HANDOFF.md`, `HANDOFF.md` and `docs/HANDOFF.md`, or a new `.ai/HANDOFF.md`. A hand-off that Git tracks is not written, because the page may hold things that are not public; when even `.ai/HANDOFF.md` is tracked, the page goes to `.agf/HANDOFF.md`.
- `--wait` records what only the user can decide; it stays until `--answered NUMBER` says it was settled.
- An entry has at most 240 characters; anything that looks like a key is refused.
- Installing AGF writes one project setting each for Claude Code, Codex, Antigravity and OpenCode (`.claude/settings.json`, `.codex/hooks.json`, `.agents/hooks.json`, `opencode.json`). OpenCode does the same through a plugin; with a single `opencode run` the reminder of an unrecorded step comes too late to be seen. A new conversation gets the page at once, says three lines and waits for the user; until then it can only look: the tools that change files, and shell commands that do more than read, are refused; a turn that changed files without recording a step is asked for it once. An existing settings file is not changed; the installer says which tool is not connected and what to add. Once you or Claude Code change a settings file that AGF wrote, it is yours: updating or removing AGF leaves it alone. Codex runs the hook only after you have trusted it on its screen.
- `.agf/steps.json` may hold `page` (another hand-off file), `repos` (which projects to watch, for a folder that holds several) and `"hooks": "off"`. For runs with nobody present, set the environment variable `AGF_UNATTENDED=1`, and it does not wait.

A hand-off file from before 2026-12-26 may hold many checkpoints. `agf start tidy HANDOFF.md` says how many can go; with `--apply` it moves the old ones to `HANDOFF-archive.md` beside it and keeps the newest 5 (`--keep` changes that). Nothing else in the file changes.

### Lessons

```console
python scripts/agf.py start lesson add --input lesson.json --root .
python scripts/agf.py start lesson list --target .
python scripts/agf.py start lesson collect --target . --apply
python scripts/agf.py start lesson status L-20261222-1257-40cc adopted --reason "written into practices"
```

`add` records one lesson in the project's `.agf/lessons/`; `collect` copies the records to a shared folder on this computer only; `status` records whether a lesson was adopted or rejected, and why, on that shared copy. `list` shows the lessons without a decision, those that came back first, and names records it cannot read in `damaged`; one with `collected: false` must be collected before a decision can be recorded. Look at `list` before changing the framework, so that nothing is forgotten.
