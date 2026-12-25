# agf start

[Back to the 8 commands](../cli.md) · Chinese original: [start.md](../../cli/start.md)

Pick up the work: where each project stands, leave a hand-off, record a lesson.

```console
python scripts/agf.py start record --input examples/task.json --root . --output .agf/task.json
python scripts/agf.py start record-check .agf/task.json
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf start`

Every project in a folder: where it stands and what waits for a person

`agf start [FOLDER]`

| Option | What it does |
|---|---|
| `FOLDER` | Repositories, or folders that hold them (default: this folder) |

### `agf start handoff`

Leave a hand-off: what is done, in progress and next, with the state of Git

`agf start handoff`

| Option | What it does |
|---|---|
| `--done DONE` | finished work, ideally with its commit (repeatable) |
| `--doing DOING` | work in progress (repeatable) |
| `--next NEXT_STEPS` | next step, in order (repeatable) |
| `--repo REPO` | add branch, HEAD and uncommitted paths from this Git repository |
| `--append APPEND` | Hand-off file to add the Markdown block to; made when there is none |
| `--risk RISKS` | a risk the next session should know (repeatable) |

### `agf start tidy`

Move old progress notes out of a long hand-off file

`agf start tidy PATH`

| Option | What it does |
|---|---|
| `PATH` | The hand-off file |
| `--keep KEEP` | How many of the newest notes stay (default 5) |
| `--apply` | Do it; without this it only shows what would happen |

### `agf start record`

Record the scope, decisions and evidence of a task

`agf start record --input INPUT`

| Option | What it does |
|---|---|
| `--input INPUT` | JSON with the scope, decisions and evidence |
| `--output OUTPUT` | Write the result to this file |
| `--root ROOT` | The project folder (default: this folder) |
| `--repo REPO` | Capture current Git HEAD, tracked diff and status identity |

### `agf start record-check`

Check a task record for missing fields and age

`agf start record-check PATH`

| Option | What it does |
|---|---|
| `PATH` | The task record |

### `agf start record-handoff`

Write a hand-off from a task record

`agf start record-handoff PATH`

| Option | What it does |
|---|---|
| `PATH` | The task record |
| `--output OUTPUT` | Write the result to this file |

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

### Task records, checkpoints and hand-offs

Task records may list any local files and do not depend on Git. `verification`, `next_steps` and `boundaries` are optional string arrays holding verification done and not done, next steps and the scope of operations; verification items should give the actual time and where the results are. `checks` is also an optional string array, with the check commands the next person runs and their expected results; `agf start record-handoff` puts it in the first section. The UTC `recorded_at` the tool adds means only when the record was created, not that the tests were just rerun. The five things needed when another tool (OpenCode, Codex) takes over are in the record too (added 2026-11-29): `task_id` (generated when not given, for example `T-20261129-1530-a1b2`), `task_status` (todo, doing, blocked, review, done; default doing), `done`, `risks`, and `changed_files`: with `--repo`, Git fills in uncommitted paths and also records the branch. A hand-off starts with the task id and status. `agf start record-handoff .agf/task.json --output .agf/handoff.md` checks the evidence and produces the hand-off; old v1 records can still be read, and continuation information that was never recorded is not invented.

When a full agf start record at every milestone is too heavy, use `agf start handoff`: it writes only three things, done, in progress and next, each repeatable; `--risk` records a risk the next session must know. `--repo .` adds the branch, HEAD and uncommitted paths, collected by the program rather than from memory; `--append <hand-off file>` appends a "checkpoint" section to the end of that file without touching anything else, and starts the file when there is none. For example:

```console
python scripts/agf.py start handoff --done "parse() done (a1b2c3d)" --doing "format()" --next "run the format tests" --repo . --append HANDOFF.md
```

Checkpoints are only ever added, and whoever takes over reads the whole file each time. `agf start tidy HANDOFF.md` says how many can go; with `--apply` it moves the old ones to `HANDOFF-archive.md` beside it and keeps the newest 5 (`--keep` changes that); nothing else in the file changes. Above 10, `agf start handoff` and `agf check framework` say so.

Git identity is kept only with `--repo`; an SVN revision or other version conditions can be obtained with the native commands and listed as evidence. Equal hashes are only a file-identity check; whoever takes over still reads the sources and current changes. `git summary/scope` stays Git-specific and is not wrapped into a general version-control API.

When the Git status cannot be decoded reliably as UTF-8, the hand-off record reports an error instead of treating replacement characters as the original path. `git summary/scope` and `agf start record --repo` run local Git: textconv and external diff are disabled for diffs, but Git may still start a clean filter (an outside program that converts working files before Git sees them) according to local settings. Review untrusted working folders or Git settings first and use suitable isolation; these commands are not a sandbox. With text conversion disabled, earlier recorded Git status hashes may change; check the actual differences before deciding whether to record the hand-off again.

### Lessons

```console
python scripts/agf.py start lesson add --input lesson.json --root .
python scripts/agf.py start lesson list --target .
python scripts/agf.py start lesson collect --target . --apply
python scripts/agf.py start lesson status L-20261222-1257-40cc adopted --reason "written into practices"
```

`add` records one lesson in the project's `.agf/lessons/`; `collect` copies the records to a shared folder on this computer only; `status` records whether a lesson was adopted or rejected, and why, on that shared copy. `list` shows the lessons without a decision, those that came back first, and names records it cannot read in `damaged`; one with `collected: false` must be collected before a decision can be recorded. Look at `list` before changing the framework, so that nothing is forgotten.
