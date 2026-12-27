# agf install

[Back to the 8 commands](../cli.md) · Chinese original: [install.md](../../cli/install.md)

Put AGF into a project, add a pack, compare with a newer version, remove it.

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf install`

Install into a project; in an installed one, compare with the newer version and update only after a yes

`agf install [FOLDER]`

| Option | What it does |
|---|---|
| `FOLDER` | The project folder (default: this folder) |
| `--yes, --apply` | Write it; without this, and with nobody at a terminal to ask, only the question comes back |
| `--product PACK` | Choose the packs yourself instead of letting the files decide (repeatable) |
| `--add PACK` | Add a pack to an installed project now, and change nothing else (repeatable) |
| `--remove PACK` | Take a pack out again, and change nothing else (repeatable) |
| `--host {codex,claude,gemini,opencode}` | Connect only these AI tools (default: every one found on this computer) |
| `--skill SKILL` | Also install this skill (repeatable) |
| `--data-mode {personal,commercial,off}` | What agf ask may send; commercial also asks about the licence of everything added |
| `--standard {loose,strict}` | loose (the default) or strict: who may see unpublished files, which sites may be reached, and asking about every licence |
| `--readers {claude,codex,gemini,local}` | Strict: who may see files that are not published; local means models on the company's own computers (repeatable) |
| `--model-host COMPUTER` | Strict, with --readers local: the computer that the company's own model runs on (repeatable) |
| `--web {all,except,only,none}` | Strict: every site, every site except those named, only those named, or none |
| `--site SITE` | Strict, with --web except or only: a site and what is below it; search stands for searching the web (repeatable) |
| `--keep-ai-traces` | Let the files of AI tools into Git |
| `--guard, --no-guard` | Connect the guard too, or do not ask about it; it changes the settings of your AI tools for every project |
| `--source SOURCE` | Framework checkout; defaults to this one, or the one recorded in the project |

### `agf install status`

What is installed, whether files were changed, whether the rules are connected

`agf install status`

| Option | What it does |
|---|---|
| `--target TARGET` | The project folder (default: this folder) |
| `--source SOURCE` | Framework checkout; defaults to this package or the recorded source |
| `--host {codex,claude,gemini,opencode}` | Repeat for selected hosts; defaults to recorded hosts or opencode |
| `--skill SKILL` | Install only named skills (repeatable). New projects get no skills by default; updates preserve existing selections except retired skills. |
| `--tools {shared,copy}` | shared: use one framework tools checkout (new-install default); copy: include tools for offline delivery. Updates keep the recorded mode unless this is explicit. |
| `--module MODULE` | Install a module by name (repeatable): a built-in skill module, or a third-party module recorded by agf install module vet |
| `--accept-warn MODULE` | Install a third-party module whose review has warnings (repeatable) |
| `--apply` | Write the reviewed plan (plan and status always remain read-only) |
| `--data-mode {personal,commercial,off}` | What agf ask may send: personal (public and project data; new projects), commercial (public data; project data only to the Claude fallback), off (nothing) |
| `--keep-ai-traces` | Do not exclude AI tool files or add the no-trace rule (new installs exclude by default) |
| `--exclude-ai-traces` | Keep AI tool files out of Git via .git/info/exclude and add the no-trace rule |

### `agf install plan`

List the files that would be written; writes nothing

`agf install plan`

The options are those of `agf install status`.

### `agf install exact`

Install with every choice spelled out; nothing is guessed

`agf install exact`

The options are those of `agf install status`.

### `agf install update`

Update with the recorded choices; every option can be spelled out

`agf install update`

The options are those of `agf install status`.

### `agf install rollback`

Go back to before the last install or update

`agf install rollback`

The options are those of `agf install status`.

### `agf install remove`

Take one skill out; files you changed stay

`agf install remove`

The options are those of `agf install status`.

### `agf install uninstall`

Remove AGF from the project; files you changed stay and are listed

`agf install uninstall`

| Option | What it does |
|---|---|
| `--computer` | Take AGF off this whole computer: every project, the guard, downloads and state; asks once about your records |
| `--records {keep,delete}` | With --computer: what happens to hand-offs, preferences, lessons and backups (kept unless you say delete) |
| `--target TARGET` | The project folder (default: this folder) |
| `--source SOURCE` | Framework checkout; defaults to this package or the recorded source |
| `--host {codex,claude,gemini,opencode}` | Repeat for selected hosts; defaults to recorded hosts or opencode |
| `--skill SKILL` | Install only named skills (repeatable). New projects get no skills by default; updates preserve existing selections except retired skills. |
| `--tools {shared,copy}` | shared: use one framework tools checkout (new-install default); copy: include tools for offline delivery. Updates keep the recorded mode unless this is explicit. |
| `--module MODULE` | Install a module by name (repeatable): a built-in skill module, or a third-party module recorded by agf install module vet |
| `--accept-warn MODULE` | Install a third-party module whose review has warnings (repeatable) |
| `--apply` | Write the reviewed plan (plan and status always remain read-only) |
| `--data-mode {personal,commercial,off}` | What agf ask may send: personal (public and project data; new projects), commercial (public data; project data only to the Claude fallback), off (nothing) |
| `--keep-ai-traces` | Do not exclude AI tool files or add the no-trace rule (new installs exclude by default) |
| `--exclude-ai-traces` | Keep AI tool files out of Git via .git/info/exclude and add the no-trace rule |

### `agf install module list`

List the modules, their permissions and the size of their resident text

`agf install module list`

| Option | What it does |
|---|---|
| `--source SOURCE` | Framework checkout; defaults to this package |

### `agf install module show`

Everything one module declares

`agf install module show NAME`

| Option | What it does |
|---|---|
| `NAME` | Its name |
| `--source SOURCE` | Framework checkout; defaults to this package |

### `agf install module vet`

Review a third-party skill: pin, scan, trial run

`agf install module vet PATH`

| Option | What it does |
|---|---|
| `PATH` | The folder of the checked-out third-party skill or module |
| `--skill SKILL` | Without module.json: review and record only these skills (repeatable) |
| `--name NAME` | Without module.json: the module name to record (default: the plugin manifest's name or the folder name) |
| `--apply` | Do it; without this it only shows what would happen |
| `--pull` | Fetch missing pinned scanner images (network) |

### `agf install module approve`

Record that a person read the files of a third-party module that can run

`agf install module approve NAME --by BY`

| Option | What it does |
|---|---|
| `NAME` | Its name |
| `--by BY` | Who read the files |
| `--apply` | Do it; without this it only shows what would happen |

### `agf install module verify`

Hash the third-party modules again

`agf install module verify [NAME]`

| Option | What it does |
|---|---|
| `NAME` | Its name |
| `--apply` | Do it; without this it only shows what would happen |

### `agf install profile show`

The personal and project preferences in effect

`agf install profile show`

| Option | What it does |
|---|---|
| `--root ROOT` | The project folder (default: this folder) |
| `--user USER` | Another personal settings file |
| `--project PROJECT` | Another project settings file |
| `--no-user` | Leave the personal settings out |
| `--no-owner` | Skip the framework owner's published preferences |
| `--work WORK` | Add the habits kept for this type of work, such as spec-teaching |

### `agf install profile note`

Note a request of the user; it changes nothing until they confirm it

`agf install profile note TEXT --layer {framework,personal,project}`

| Option | What it does |
|---|---|
| `TEXT` | The request in the user's own words |
| `--layer {framework,personal,project}` | framework: useful to everyone, so the framework itself should change; personal: this user's way of working, kept on their computer, by type of work when it is not general; project: only for the project at hand |
| `--work WORK` | With --layer personal: the type of work it belongs to |
| `--why WHY` | What happened when the user said it |
| `--user USER` | Another personal settings file |

### `agf install profile pending`

Requests that wait for the user's confirmation

`agf install profile pending`

| Option | What it does |
|---|---|
| `--user USER` | Another personal settings file |

### `agf install profile accept`

Keep requests the user confirmed

`agf install profile accept IDS ...`

| Option | What it does |
|---|---|
| `IDS` | The ids, as the list shows them (repeatable) |
| `--user USER` | Another personal settings file |
| `--root ROOT` | The project folder (default: this folder) |
| `--layer {personal,project}` | The user chose another layer than the one noted |
| `--work WORK` | Keep it for this type of work |
| `--apply` | Do it; without this it only shows what would happen |

### `agf install profile drop`

Forget requests the user did not confirm

`agf install profile drop IDS ...`

| Option | What it does |
|---|---|
| `IDS` | The ids, as the list shows them (repeatable) |
| `--user USER` | Another personal settings file |
| `--root ROOT` | The project folder (default: this folder) |
| `--apply` | Do it; without this it only shows what would happen |

### `agf install profile init`

Write a first profile file

`agf install profile init`

| Option | What it does |
|---|---|
| `--output OUTPUT` | Write the result to this file |
| `--from-file FROM_FILE` | Start from this file |
| `--apply` | Do it; without this it only shows what would happen |

### `agf install guard`

Connect the guard, see whether it works, take it out; it counts for every project on this computer

`agf install guard`

| Option | What it does |
|---|---|
| `--host {codex,claude,gemini,opencode}` | Only this AI tool (repeatable; default: every one found on this computer) |
| `--guard-config FILE` | For a guard: the JSON file with the folders to protect |
| `--remove` | Take the guard out again |
| `--apply` | Do it; without this it only shows what would happen |

### `agf install templates`

List the templates

`agf install templates`

### `agf install template`

Show or write one template, such as the guard's settings

`agf install template {github-actions,gitlab-ci,profile,quality,quality-framework,permissions,claude-permissions,dockerfile,dockerfile-ignore,docker-compose,dockerignore,k8s-job,gdb,qemu-gdb,bug-record,project-rules,spec,spec-architecture,spec-change,opencode-plugin,git-hook-runner,claude-guard-hook,claude-guard-settings,claude-sandbox-settings,srt-settings,cc-safety-net-policy,codex-guard-hooks,antigravity-guard-hooks,opencode-guard-plugin,agf-grant,pre-commit,vale-config}`

| Option | What it does |
|---|---|
| `{github-actions,gitlab-ci,profile,quality,quality-framework,permissions,claude-permissions,dockerfile,dockerfile-ignore,docker-compose,dockerignore,k8s-job,gdb,qemu-gdb,bug-record,project-rules,spec,spec-architecture,spec-change,opencode-plugin,git-hook-runner,claude-guard-hook,claude-guard-settings,claude-sandbox-settings,srt-settings,cc-safety-net-policy,codex-guard-hooks,antigravity-guard-hooks,opencode-guard-plugin,agf-grant,pre-commit,vale-config}` | Which template; agf install templates lists them |
| `--output OUTPUT` | Write the result to this file |
| `--guard-config FILE` | For a guard: the JSON file with the folders to protect |
| `--apply` | Do it; without this it only shows what would happen |

### `agf install hook`

Prepare a hook for Git or for an AI tool

`agf install hook`

| Option | What it does |
|---|---|
| `--target TARGET` | The project folder (default: this folder) |
| `--kind {git,ai}` | git: before a commit; ai: inside an AI tool |
| `--host {codex,claude,gemini,opencode}` | Which AI tool |
| `--config CONFIG` | The settings file |
| `--apply` | Do it; without this it only shows what would happen |

<!-- agf commands: end -->

More: [third-party modules](third-party.md), [hooks, the guard and templates](hooks.md).

## Details and known pitfalls

### Putting it into a project

```console
python scripts/agf.py install ../my-project
python scripts/agf.py install ../my-project --yes
python scripts/agf.py install ../my-project --add web
python scripts/agf.py install ../my-project --remove web
```

The first run looks at the file names in the project to guess what kind of product it is, finds the AI tools on this computer, lists what it would install and asks once. At a terminal, Enter installs; called by a program or an AI it only returns the question (`status` is `ASK`), and `--yes` writes. The text it prints is Chinese.

| Pack | When it is installed | What is in it |
|---|---|---|
| core | every project | rules, way of working, hand-off, grants, tools |
| `firmware` | assembly, linker scripts, C, device trees | writing code from a specification, finding why it crashes, kernel modules, understanding large programs, reading specifications |
| `web` | HTML, CSS, `package.json`, Dockerfile | checking the page, data and back end, deployment, safety limits of chatbots |
| `teaching` | `tutorial/`, `lessons/`, notebooks | reading code and specifications with someone, the format of teaching pages |
| `creative` | subtitles, scores, `film.json`, chapters | tools and licences, the order of the work, whether it looks machine-made |
| `other-models` | the model at work is not Claude, or work goes to another vendor | what was actually tried with each vendor; comes along unless the data mode is `off` |
| `adopt-open-source` | something of a third party is to be added; from the start in a commercial project | checks of security and licence |

- **How it guesses**: one matching file is enough for a pack; when nothing matches, all four product packs are installed. One pack too many changes one row in the rules, one too few makes the result worse. `--product NAME` chooses instead and can be repeated. Other people's code and build results (`node_modules/`, `vendor/`, `build/` ...) are not looked at.
- **When the work changes halfway**: the resident rules end with a table. Before changing files the AI looks up the work there, runs `--add` for a missing pack and tells you in one line. Only that pack changes, even when the framework is newer.
- **Your own `AGENTS.md` and `CLAUDE.md` are not changed.** Each tool reads one more file that Git does not see: `.claude/rules/agf.md` for Claude Code, `AGENTS.override.md` for Codex, `.agents/rules/agf.md` for Antigravity, `opencode.json` for OpenCode. When a file of that name exists already, it is left alone and you are told which line to add.
- **New versions**: nothing updates by itself. Run `agf install` again in an installed project and it compares old and new, lists the parts of this project that change (which lines of the rules every conversation reads, which sections of which guides) and gives advice: update now when safety rules changed, no hurry when only guides did. It changes files only after a yes; `agf install rollback` goes back. `agf check traces` before a commit, `agf start` and `agf install status` mention a newer version in one line.
- **What goes to other vendors**: allowed by default (`personal`), and the installer says plainly what is sent and what never is. Add `--data-mode off` if you do not want it; an AI that adds `other-models` later does not turn it on again. A product you sell takes `--data-mode commercial`, which is stricter, see [agf ask](ask.md).
- `--host`, `--skill`, `--data-mode`, `--keep-ai-traces` and `--source` are explained in the table above; without `--host` every AI tool found on this computer is connected.

To spell out every choice, use `agf install plan` and `agf install exact`.

### Updates, removal and preferences

```console
python scripts/agf.py check tools --root ../my-project
python scripts/agf.py install plan --target ../my-project --skill review-sql
python scripts/agf.py install exact --target ../my-project --skill review-sql --apply
python scripts/agf.py install update --target ../my-project --tools copy
python scripts/agf.py install status --target ../my-project
python scripts/agf.py install remove --target ../my-project --skill review-sql --apply
python scripts/agf.py install uninstall --target ../my-project --apply
python scripts/agf.py install profile show --no-user
```

`agf install remove --skill NAME` takes installed skills out (repeat `--skill`), built-in or third-party; `agf install uninstall` takes the whole framework out. Both preview first and act only with `--apply`:

- Only files the framework installed and whose hash still matches the manifest are deleted; files you changed stay, are listed in `kept_changed`, and are no longer managed.
- `remove` is an update without those skills: it saves a snapshot, so `agf install rollback --apply` undoes it, and later updates do not bring the skills back. When a third-party module brings several skills, remove them together, or vet it again with only the ones to keep.
- `uninstall` also removes the manifest, `.agf/history/`, and the `.git/info/exclude` block and commit-msg hook that "no AI traces" wrote; your own files in `.agf/` (for example `lessons/`, `policy.json`) stay. Everything is copied to `~/.local/share/agf/backups/` first; `agf safe restore <backup> --apply` puts it back (with a delete grant for the project, or copy the files back yourself). Copies of the hook and `.git/info/exclude` go under the backup's `git/`; restore never writes into `.git`, so `agf check traces exclude --apply` and `agf check traces hook --apply` write them again when wanted. When your own entry file (for example `AGENTS.md`) still mentions `.agf/managed`, the result tells you to remove that line.
- Guard: a model running either command with `--apply` in a target project needs a delete grant for that project; you running it in your own terminal are not affected.

Besides PATH, `agf check tools` looks in known personal install locations: `~/.opencode/bin/opencode`, `~/.local/bin/claude`, `~/.claude/local/claude`; inside WSL it also looks for Windows' `codex.exe` (`/mnt/c/Users/*/AppData/Local/OpenAI/Codex/bin/*/`, newest first) and `opencode.exe`. What it finds is listed under `installs`, with `found` saying whether it was found; the old fields `executable` and `available_on_path` still mean PATH only. Windows programs found from WSL run through WSL interop, and paths passed to them must be converted with `wslpath -w` first. None of these are executed: `agf check tools` only looks for executables and for management markers in folders you name; it does not check logins or whether a repository is valid, and it does not infer a project's platform from gh or glab being installed. Real connections to self-hosted GitLab, enterprise GitHub and SVN are handled by the native tools and the task at hand.

New setups pick no extra skills and use shared tools by default. Only `--tools copy` brings a copy of the tools. An old manifest without a mode field counts as copy; updates keep the earlier choice unless you say otherwise. An update lists managed skills the source has removed, and before applying it keeps drift, unmanaged files and rollback checks; there are no permanent aliases and no central project registry.

Preferences come, in order, from the framework defaults, the framework owner's public preferences (`profiles/owner.json`), the user profile and the project's `.agf/profile.json`; nearer objects are merged layer by layer and lists replace each other. `owner.json` lives in the public repository and may hold only the keys `language`, `coding`, `writing`, `tools` and `workflow` (coding, writing and tone, tools and models, workflow); reading and `agf check package` check that it holds no e-mail address, home-folder path or token-like string. Since 2026-12-15 `owner.json` is empty: the author's own habits moved to the user profile on the author's own computer, so they no longer apply to anyone else who installs it. `--no-owner` skips this layer. The user profile is `%APPDATA%/ai-general-framework/profile.json` on Windows and `${XDG_CONFIG_HOME:-~/.config}/ai-general-framework/profile.json` on Linux. `--user` and `--project` can be given explicitly; `agf install profile init --output PATH` previews, and only `--apply` creates the file, never overwriting. Personal preferences grant no tool permissions.

The user profile may also hold `rules`: up to 30 working habits, each one line of at most 400 characters without control characters, such as the language to answer in or which operations need a separate grant each time. `agf install exact` and `update` append them as a final section "the user's own settings" in the project rules, and the result's `notices` says how many were added and from which file; a malformed list is an error and nothing is written. These sentences stay on your machine and never enter the public framework; but they are written into the project's `project-rules.md`, so if the project tracks `.agf/`, they enter its version control too.

The manifest records the managed files, their source and the mode. `status` shows separately whether files were edited locally and whether the tool entry point is still readable; clean files do not mean a deleted shared source still works. A readable entry point does not mean the native tools are logged in or functionally verified.

### Modules, lock and policy

```console
python scripts/agf.py install module list
python scripts/agf.py install module show review-sql
```

The framework's content is split into modules defined in `modules/<name>/module.json`: `basic` (resident rules, `agf-cli.md`, 6 guides and the tools; installed in every project), `no-ai-traces` (turned on by `--exclude-ai-traces`), and one module per skill (named like the skill, installed only when `--skill` chooses it). `agf install module list` shows each module's content, declared permissions, maturity and resident text size (`resident_bytes`: the source text the host loads in every session, that is the rules template plus skill descriptions). A copy-mode tool copy also carries `modules/` and `profiles/`, so the definitions are visible inside the project; the copy has no skill or guide sources and cannot be used to set up other projects.

Since 0.3.0 the manifest is schema 2: it adds `modules` and no longer records `source_root` per file. `source` stays in the manifest, because Git hooks and the OpenCode plugin installed earlier read it on every run. 0.3.0 understands schema 1: `status` reports `migration_needed`, the next `agf install update --apply` upgrades it, and a following `rollback --apply` returns to the bytes before the upgrade. 0.2.0 does not understand schema 2; upgraded projects need agf 0.3.0 or later.

`.agf/agf.lock` records only machine-independent content: the agf version, and each module's version, file count and content hash. In shared mode `agf-cli.md` holds the local checkout path and is left out of the hash, so the same framework content gives the same lock on different machines. The lock is itself a managed file; editing it by hand shows up as drift. Projects without AI agf check traces exclude `.agf/` from Git, so the lock does not travel with the repository and can be checked only locally.

A project can add `.agf/policy.json` to forbid certain permissions, for example `{"version": 1, "deny": ["network"]}`. The permissions are `project_files`, `git_metadata`, `network`, `run_commands`, `read_secrets`; their meanings are in the output of `agf install module show`. `plan`, `install` and `update` compare the policy with the permissions declared by the modules to be enabled; `rollback` does too, against the set of modules it would restore. On a conflict the preview exits 5 (also 5 when there is drift at the same time), and with `--apply` no managed file is written and it exits 5. `basic` declares `project_files`, `network` and `run_commands` (agf's tools write files, connect and run commands when asked), so forbidding any of them makes the whole framework uninstallable. Declarations are written by the modules themselves and are compared only during these operations; nothing enforces them while tools run, and agf never changes this file.

When the source still has an installed skill but no `module.json` for it, `update` stops with an error instead of treating it as retired and deleting it.

`agf install exact`, `update`, `rollback` and policy refusals each add a line to `.agf/history/events.jsonl`: UTC time, event, transaction id, modules, agf version, no paths. Like the rollback snapshots it lives in `history`, outside the scope of rollback. The times reveal when you work; mind this in projects that put `.agf/` under version control.

Rollback removes folders that the transaction created and that are empty after the restore; schema-1 snapshots lack this record and only restore files.
