# CLI operations

> Translated from the Traditional Chinese [original](../cli.md) on 2026-12-15. When the two differ, the Chinese version is current.

In a framework checkout, use `python scripts/agf.py`. The working entry point for a configured project is written in `.agf/managed/agf-cli.md` (the resident rules only point to it; setups from before S20 keep it in the project rules until `project update`). Shared mode uses the source checkout; copy mode uses `.agf/managed/runtime/scripts/agf.py` inside the project. The core needs no pip install.

To type `agf` in any folder, run `pipx install -e .` at the root of the framework checkout. This is an editable install: agf still reads skills, guides and modules from the checkout, so keep the checkout; there is no stand-alone wheel yet. At run time only the standard library is used; at install time pip downloads setuptools to build.

At a terminal a command prints short text: the result, the main points and the next commands ready to paste; long lists are shortened, and it says so. In a pipe, when a program or an AI calls it, or with `--json` as the first or the last word, it prints the full JSON. The exit codes are the same.

Since 0.3.0 every JSON result starts with shared fields: `schema_version` (currently 1), `command`, `status`, `exit_code`, `summary`, `findings`, `changes`, `paths`, `next_steps`. Each command's original fields are kept; where names overlap the original meaning wins: the `exit_code` of `run` is the child process's, the `changes` of `source diff` is the list of differences, and the `status` of `check` and `profile show` keeps values such as `PASS` and `RESOLVED`.

Exit codes are only ever added, never changed: 0 done, 1 a check found problems, 2 operation error, 3 an optional capability is missing, 5 stopped by project policy or the security gate (see modules and policy, and the security gate and third-party modules, below). Exit codes mean different things per command: when `source diff` completes a comparison it returns 0 even if it found differences, so read the differences in the JSON rather than relying on the exit code. `PLAN`, `RECORDED`, `HEADER_RECOGNIZED` and `PASS` mean different things; read them with the output's explanation.

## Setup, updates and preferences

```console
python scripts/agf.py doctor --root ../my-project
python scripts/agf.py project plan --target ../my-project --skill review-sql
python scripts/agf.py project install --target ../my-project --skill review-sql --apply
python scripts/agf.py project update --target ../my-project --tools copy
python scripts/agf.py project status --target ../my-project
python scripts/agf.py project remove --target ../my-project --skill review-sql --apply
python scripts/agf.py project uninstall --target ../my-project --apply
python scripts/agf.py profile show --no-user
```

`project remove --skill NAME` takes installed skills out (repeat `--skill`), built-in or third-party; `project uninstall` takes the whole framework out. Both preview first and act only with `--apply`:

- Only files the framework installed and whose hash still matches the manifest are deleted; files you changed stay, are listed in `kept_changed`, and are no longer managed.
- `remove` is an update without those skills: it saves a snapshot, so `project rollback --apply` undoes it, and later updates do not bring the skills back. When a third-party module brings several skills, remove them together, or vet it again with only the ones to keep.
- `uninstall` also removes the manifest, `.agf/history/`, and the `.git/info/exclude` block and commit-msg hook that "no AI traces" wrote; your own files in `.agf/` (for example `lessons/`, `policy.json`) stay. Everything is copied to `~/.local/share/agf/backups/` first; `agf backup restore <backup> --apply` puts it back (with a delete grant for the project, or copy the files back yourself). Copies of the hook and `.git/info/exclude` go under the backup's `git/`; restore never writes into `.git`, so `agf traces exclude --apply` and `agf traces hook --apply` write them again when wanted. When your own entry file (for example `AGENTS.md`) still mentions `.agf/managed`, the result tells you to remove that line.
- Guard: a model running either command with `--apply` in a target project needs a delete grant for that project; you running it in your own terminal are not affected.

Besides PATH, `doctor` looks in known personal install locations: `~/.opencode/bin/opencode`, `~/.local/bin/claude`, `~/.claude/local/claude`; inside WSL it also looks for Windows' `codex.exe` (`/mnt/c/Users/*/AppData/Local/OpenAI/Codex/bin/*/`, newest first) and `opencode.exe`. What it finds is listed under `installs`, with `found` saying whether it was found; the old fields `executable` and `available_on_path` still mean PATH only. Windows programs found from WSL run through WSL interop, and paths passed to them must be converted with `wslpath -w` first. None of these are executed: `doctor` only looks for executables and for management markers in folders you name; it does not check logins or whether a repository is valid, and it does not infer a project's platform from gh or glab being installed. Real connections to self-hosted GitLab, enterprise GitHub and SVN are handled by the native tools and the task at hand.

While setting up, updating or rolling back, keep other programs from changing the same managed files. The tool checks content again before writing, and when it cannot safely roll back it keeps the competing change and reports a snapshot; there is still a race between the check and the file replacement, and this is not a cross-process lock.

New setups pick no extra skills and use shared tools by default. Only `--tools copy` brings a copy of the tools. An old manifest without a mode field counts as copy; updates keep the earlier choice unless you say otherwise. An update lists managed skills the source has removed, and before applying it keeps drift, unmanaged files and rollback checks; there are no permanent aliases and no central project registry.

Preferences come, in order, from the framework defaults, the framework owner's public preferences (`profiles/owner.json`), the user profile and the project's `.agf/profile.json`; nearer objects are merged layer by layer and lists replace each other. `owner.json` lives in the public repository and may hold only the keys `language`, `coding`, `writing`, `tools` and `workflow` (coding, writing and tone, tools and models, workflow); reading and `audit` check that it holds no e-mail address, home-folder path or token-like string. Since 2026-12-15 `owner.json` is empty: the author's own habits moved to the user profile on the author's own computer, so they no longer apply to anyone else who installs it. `--no-owner` skips this layer. The user profile is `%APPDATA%/ai-general-framework/profile.json` on Windows and `${XDG_CONFIG_HOME:-~/.config}/ai-general-framework/profile.json` on Linux. `--user` and `--project` can be given explicitly; `profile init --output PATH` previews, and only `--apply` creates the file, never overwriting. Personal preferences grant no tool permissions.

The user profile may also hold `rules`: up to 30 working habits, each one line of at most 400 characters without control characters, such as the language to answer in or which operations need a separate grant each time. `project install` and `update` append them as a final section "the user's own settings" in the project rules, and the result's `notices` says how many were added and from which file; a malformed list is an error and nothing is written. These sentences stay on your machine and never enter the public framework; but they are written into the project's `project-rules.md`, so if the project tracks `.agf/`, they enter its version control too.

The manifest records the managed files, their source and the mode. `status` shows separately whether files were edited locally and whether the tool entry point is still readable; clean files do not mean a deleted shared source still works. A readable entry point does not mean the native tools are logged in or functionally verified.

### Modules, lock and policy

```console
python scripts/agf.py module list
python scripts/agf.py module show review-sql
```

The framework's content is split into modules defined in `modules/<name>/module.json`: `basic` (resident rules, `agf-cli.md`, 6 guides and the tools; installed in every project), `no-ai-traces` (turned on by `--exclude-ai-traces`), and one module per skill (named like the skill, installed only when `--skill` chooses it). `module list` shows each module's content, declared permissions, maturity and resident text size (`resident_bytes`: the source text the host loads in every session, that is the rules template plus skill descriptions). A copy-mode tool copy also carries `modules/` and `profiles/`, so the definitions are visible inside the project; the copy has no skill or guide sources and cannot be used to set up other projects.

Since 0.3.0 the manifest is schema 2: it adds `modules` and no longer records `source_root` per file. `source` stays in the manifest, because Git hooks and the OpenCode plugin installed earlier read it on every run. 0.3.0 understands schema 1: `status` reports `migration_needed`, the next `project update --apply` upgrades it, and a following `rollback --apply` returns to the bytes before the upgrade. 0.2.0 does not understand schema 2; upgraded projects need agf 0.3.0 or later.

`.agf/agf.lock` records only machine-independent content: the agf version, and each module's version, file count and content hash. In shared mode `agf-cli.md` holds the local checkout path and is left out of the hash, so the same framework content gives the same lock on different machines. The lock is itself a managed file; editing it by hand shows up as drift. Projects without AI traces exclude `.agf/` from Git, so the lock does not travel with the repository and can be checked only locally.

A project can add `.agf/policy.json` to forbid certain permissions, for example `{"version": 1, "deny": ["network"]}`. The permissions are `project_files`, `git_metadata`, `network`, `run_commands`, `read_secrets`; their meanings are in the output of `module show`. `plan`, `install` and `update` compare the policy with the permissions declared by the modules to be enabled; `rollback` does too, against the set of modules it would restore. On a conflict the preview exits 5 (also 5 when there is drift at the same time), and with `--apply` no managed file is written and it exits 5. `basic` declares `project_files`, `network` and `run_commands` (agf's tools write files, connect and run commands when asked), so forbidding any of them makes the whole framework uninstallable. Declarations are written by the modules themselves and are compared only during these operations; nothing enforces them while tools run, and agf never changes this file.

When the source still has an installed skill but no `module.json` for it, `update` stops with an error instead of treating it as retired and deleting it.

`project install`, `update`, `rollback` and policy refusals each add a line to `.agf/history/events.jsonl`: UTC time, event, transaction id, modules, agf version, no paths. Like the rollback snapshots it lives in `history`, outside the scope of rollback. The times reveal when you work; mind this in projects that put `.agf/` under version control.

Rollback removes folders that the transaction created and that are empty after the restore; schema-1 snapshots lack this record and only restore files.

### Every project at once

```console
python scripts/agf.py overview ~/src
```

Give it a folder that holds several projects (or the projects themselves). For each one it lists the branch, uncommitted files, finished branches that nobody merged, the distance to the remote, a remote without a licence file, framework rules that are out of date, and when temporary grants end. What needs a person is under `waiting`; a merge comes with one line to paste.

It only reads and does not use the network, so the distance to the remote is the one of the last fetch. A push is a number without a command: some branches must stay on this machine, and Git cannot tell which.

### Follow a README from zero

```console
python scripts/agf.py fresh --root ../my-project --section "Run it" --list
python scripts/agf.py fresh --root ../my-project --section "Run it" --pull
```

Your own computer has everything installed, so you cannot see where a newcomer stops. This command takes the `bash`, `sh`, `shell` and `console` blocks of one section of the README, runs them in order in a new Ubuntu container, stops after the first block that failed, and names the line and the command. `--list` only shows what would run.

- The whole section uses one shell, like a reader who stays in one terminal window: `cd` and variables carry over to the next block.
- The `git clone` line copies the last commit on your computer instead. Uncommitted changes do not count; a reader does not get them either. Without a `git clone`, the project is copied first and the shell starts inside it.
- `--until TEXT` stops before that line, to leave out a part that needs special hardware.
- Packages that the text names in words go into `--packages "cmake ninja-build"`, steps from another file into `--setup COMMAND` (repeatable). Both are listed under `done_before`, so that you check that the text really says them.
- The container sees no files of this computer and is removed at the end. It has network access, because packages must be installed. The reader inside can use `sudo` without a password. It needs Docker and an image with `apt-get`.

A line counts as failed when it reports failure itself. What fails inside a function or script that then reports success is not seen, and a block that handles errors itself (`trap ... ERR`) is refused, because it cannot be judged.

`PASS` means only that these commands did not fail in that image. Whether the text is easy to understand, or works on another system, it cannot know.

### Framework health

```console
python scripts/agf.py health
python scripts/agf.py health --scan
```

Runs every free, static framework check at once: `audit` (structure, links, commands in the documents, skill format, component registry), hook settings (missing timeouts, the same command hooked twice, a hook calling Claude itself and triggering again), CI (top-level `permissions`, whether actions are pinned to full commit SHAs, whether checkout has `persist-credentials: false`), which fields the hand-off format lacks compared with the reference list, duplication between owner preferences and hand-offs, research records not checked for over 120 days, and the date of the last skill-trigger measurement. `--scan` also runs Gitleaks and Zizmor in Docker. Exit code 1 on any BLOCK. Skill triggering, hand-off quality and memory correctness must be measured on a real host, cost money, and do not run here.

### Security gate and third-party modules

Which level of checking applies when, and how grants are judged, is in the [security process](../security-process.md) (Chinese); this section covers the commands only.

```console
python scripts/agf.py gate scan --root ../some-checkout --third-party
python scripts/agf.py module vet ../some-checkout
python scripts/agf.py module vet ../some-checkout --apply
python scripts/agf.py module vet ../some-skills --skill one-skill --name some-skills --apply
python scripts/agf.py module approve some-module --by REVIEWER_NAME --apply
python scripts/agf.py module verify
python scripts/agf.py project update --target ../my-project --module some-module
```

`gate scan` runs the scanners listed in `adapters/scanners.json` in Docker: Gitleaks (secrets; `--history` reads the Git history instead), Trivy (secrets, misconfiguration and known vulnerabilities in dependencies; HIGH and above are WARNINGs), Semgrep (code patterns; it lists files it could not parse and so did not scan), Zizmor (GitHub Actions). Images are pinned by digest; when missing locally they do not run, and only `--pull` downloads them. Trivy and Semgrep go online for rules but never send the scanned files; Gitleaks and Zizmor run offline. Results are PASS, INFO (a note only), WARNING (an acceptable risk that must be recorded) or BLOCK (a serious risk, not installable); BLOCK exits 1, and an uncertain serious risk is never PASS. When a scanner did not run, it is a BLOCK with `--third-party` and a WARNING otherwise (the framework's own content). Every result carries `where` (`ci`, `tests-examples-docs`, `shipped`), and `groups` counts by location; with `--third-party`, a BLOCK outside shipped code becomes a WARNING, with the original level kept in `original_level`. `module vet` decides whether a file is shipped code by whether the install would copy it. CI's `security` job runs Gitleaks and Zizmor with this command.

A third-party module is a Git checkout you cloned yourself; agf does not download it for you. There are two kinds:

- With `module.json` at the top (required: `name`, `version`, `summary`, `license`; skills only), `LICENSE` and `skills/<name>/SKILL.md`.
- Without `module.json` (most skill projects): `module vet` finds the skills itself. When `.claude-plugin/plugin.json` lists `skills`, it follows that; otherwise it looks in `skills/<name>/`, `skills/<group>/<name>/` and for a `SKILL.md` at the top. A top-level skill installs only `SKILL.md`, `scripts/`, `references/` and `assets/`, not the README or tests. Names come from each `SKILL.md`'s `name`; two copies with the same name and the same content count once, different content is a BLOCK. `--skill` reviews and records only the named skills, `--name` sets the module name to record (default: the plugin manifest's name or the folder name), and the version is the commit.

Licences must be on the list: MIT, Apache-2.0, BSD, ISC, MPL-2.0, CC0 and the GPL family (including LGPL and AGPL). With `module.json` the declared licence counts; without it, the licence file at the top, or else the skill folder's own. Unrecognised or off the list is a BLOCK. `module vet`:

- Pins the checkout's HEAD and refuses when there are uncommitted or untracked files; records a SHA-256 for every tracked file.
- Checks the licence, `module.json`, and that each `SKILL.md` follows the Agent Skills format; no symlinks, and no names shared with the framework's built-in modules or skills.
- Runs Gitleaks and Trivy (not running, or not finishing normally, is a BLOCK) and Semgrep (not running is a WARNING). It scans a copy with the scanners' settings files (`.gitleaksignore`, `.semgrepignore`, `.trivyignore` and so on) removed, so a module cannot turn its own scan off; those files and skip markers such as `gitleaks:allow` and `nosemgrep` are listed as WARNINGs.
- Lists everything that runs: scripts, executables (also judged by file header, so binaries without an extension count), `package.json`, MCP and hook settings, installers, web pages with scripts; the `hooks`, `shell` and `allowed-tools` fields of `SKILL.md` and `` !`command` `` lines count too, because hosts execute them. Lines that look like network access are listed as well. An install copies only the files under `skills/<name>/`, so only those are trial-run, read by a person and approved; files outside (evaluation programs, websites, plugin files for other hosts) are listed as one INFO and not trial-run. Files that cannot be trial-run are grouped into one WARNING per folder.
- Compares each skill's declared permissions (`allowed-tools` in `SKILL.md`) with what it ships: scripts, bash blocks or `` !`command` `` lines that make the model or host run commands, and network lines. Declaring tools without `Bash` while shipping scripts or commands is a BLOCK; declaring tools without `Bash`, `WebFetch` or `WebSearch` while having network lines is a BLOCK too. A skill that declares nothing but ships scripts or commands puts its `SKILL.md` on the list a person must read (`to_read`). This compares text; hidden behaviour (for example base64-encoded commands) is not caught. Without `module.json`, the module's permissions (`run_commands`, `network`) are recorded from what the comparison found, and the project's policy file is checked against them.
- When a locally built NVIDIA SkillSpector image is there (`agf-vet/skillspector`, or `AGF_SKILLSPECTOR_IMAGE`), runs it once on each skill's installed files (offline, read-only root, `--no-llm`): CRITICAL is a BLOCK, HIGH a WARNING. NVIDIA publishes no image pinned by digest, so without one this step is skipped and `skillspector` in the result says so.
- Runs each Python or shell script once (without arguments) in a container with no network, a read-only root, all capabilities dropped and a non-root user. Python scripts run under an audit hook that records network access, process starts and file writes: network access is a BLOCK, visible even when the program hides module names by splitting them, and fake events pushed into the event channel cannot crowd out the real network event; writes outside `/tmp` and process starts are WARNINGs; exiting early or timing out is a WARNING, because not everything was seen. Child processes the script starts are not under the hook. Shell scripts have no hook and only their error messages are read, so they are always a WARNING needing a human look; scripts whose header names bash run with bash. Other kinds of executables are not run and are listed as WARNINGs for a human to look at.

Only INFO results count as PASS. When something runs, or a skill ships commands without declaring permissions, the result is `NEEDS_REVIEW`: someone must read the files under `to_read` and record who and which commit with `module approve` (agf cannot confirm that someone really read them). `approve --apply` needs an install grant for the checkout folder (`sudo agf-grant add <checkout> install <time>`); without it the exit code is 5 and nothing is recorded, so a model cannot approve code for itself. Installs look at more than the status string: when something runs, there must be an approval record for this commit. Only `--apply` writes to each user's own registry `~/.config/ai-general-framework/registry.json` (under `%APPDATA%` on Windows; the environment variable `AGF_REGISTRY` can point elsewhere), with mode 600.

Third-party modules are installed only with `--module NAME` on `project install` or `update` (built-in skill modules also work with `--module`, the same as `--skill`). PASS installs directly; WARNING needs `--accept-warn NAME` once, which the manifest remembers; BLOCK, `NEEDS_REVIEW` or anything not in the registry makes the preview exit 5, and `--apply` writes nothing and exits 5. Every install, update and status checks the checkout's HEAD and every file's hash again:

- What is deployed are the bytes whose hashes match the review, not whatever the checkout became afterwards.
- When they do not match: an install stops; for one already installed, `status` reports `THIRD_PARTY_FAILED` with exit code 1, and the next `update --apply` removes its files. When the registry moves to another commit (a new version vetted again), `status` also reminds you to update. To enable it again, vet it again. `module verify --apply` marks mismatches as `DISABLED`.
- Rollback counts as a use too: for a third-party module being restored, the registry must still approve that commit, otherwise it exits 5 and writes nothing. So after updating to a new version you cannot roll back to the old one; vet the old version again.
- The lock records third-party modules' commits; the policy file is compared with third-party modules' declared permissions too, including on rollback.

This is screening, not a guarantee: Phase 0 research found that rules alone catch only a small part of malicious skills; permissions are declared by the modules themselves; a trial run sees only what runs without arguments. agf cannot stop a host from reading files already in the project, so "disabled" means the files are removed, not that the host stops reading them. The registry and policy file are records, not locks: any program that can write your settings folder or `.agf/` (AI agents included) can change them; on Claude Code you can add them to the paths the guard hook protects.

Copy-mode projects upgraded from before S20 that run `project update --apply` with the old snapshot inside the project need two runs: the first replaces the program in the snapshot, and only the second produces `agf-cli.md`. Running from the framework checkout needs one.

The skill section of the resident rules is written only when framework skills are still installed after the update; it is not written when only the user's own or plugin skills remain.

`status` also checks whether each host's own entry file reaches `.agf/managed/project-rules.md`: for Claude Code it looks at `CLAUDE.md` or `.claude/CLAUDE.md`, following `@` imports up to five levels and ignoring code blocks; for Codex, OpenCode and Antigravity it checks whether `AGENTS.md` mentions it. Antigravity also reads `GEMINI.md` but does not expand lines starting with `@` (agy 1.5.25, tested 2026-12-06), so `GEMINI.md` is not checked separately. A missing connection is listed under `warnings` without changing the exit code. The framework never rewrites existing entry files; to load the rules in every session, add the line `@.agf/managed/project-rules.md` yourself.

When Claude Code is configured, `status` also lists folders above the project that have their own Claude Code settings (`parent_claude_dirs`: those with `.claude/settings.json`, `.claude/settings.local.json`, `.claude/skills` or `CLAUDE.md`; the home folder is excluded, as `~/.claude` is the user level). Sessions started from such a folder use the settings there: in a headless session with Claude Code 2.1.325 on 2026-11-18, the project's own `.claude/settings.json` (permissions and hooks) was not loaded and the project's skills were not listed; started from the project folder, both were there. The same day a desktop session started from the parent listed the sub-project's skills, noting "applies when working with files in that directory"; this was seen only once, and the skill part may vary by host. The reminder is written to `launch_notices`, not `warnings`, because nothing is wrong with the project itself.

### No AI traces

```console
python scripts/agf.py traces check --target ../my-project
python scripts/agf.py traces exclude --target ../my-project --apply
python scripts/agf.py traces remove --target ../my-project --apply
```

New setups leave no AI traces by default (the user's decision on 2026-11-22): `project install --apply` adds a line to the project rules ("commits carry no AI attribution, public documents do not name tools, AI tool files stay out of version control") and writes a marked exclude list into the clone's `.git/info/exclude` (CLAUDE.md, AGENTS.md, GEMINI.md, `.claude/`, `.agents/`, `.agf/`, `.ai/` and so on). That file takes effect only locally, is never committed, and does not affect files already tracked. `outside_managed_files` in the `project plan` output lists this block and the commit-msg hook, the two writes outside the managed files, and how to turn them off. `--keep-ai-traces` turns the default off; older setups without this field stay as they are, and an update turns it on only with `--exclude-ai-traces`. Rollback removes or keeps the block according to the restored setup. When the target is not the root of a Git work tree (for example it sits inside another repository), the outer repository's files are not touched.

`profile note "one sentence" --layer framework|personal|project` remembers a request or correction from the user; `--work spec-teaching` limits it to one type of work. It only goes into `pending.json` next to the user's settings and is not in force. `profile pending` lists them by layer. After the user has seen the list, `profile accept NUMBER --apply` puts each where its layer keeps it: personal ones in the user's settings (`rules`, or that type of work under `work`), project ones in `project_rules` of `.agf/profile.json`; for the framework it only says what to change or to record with `lessons`. Files are copied to `.bak` first; `profile drop NUMBER --apply` forgets one. `profile show --work spec-teaching` brings in the habits for that type of work; the other types are only named.

`traces check` is read-only: it lists tracked AI tool files (with a `git rm --cached` command that removes them from version control but keeps the files), AI co-authors in commit messages, `Assisted-by` / `Generated-by` trailers or "Generated with" text, the same text inside files, and whether the exclude block and commit-msg hook exist. Traces found, or a missing exclude block, both exit 1. Historic commits are only reported, never rewritten. For old history you decided not to rewrite, use `traces check --after <commit>`: only messages after that commit are checked (it must be an ancestor of HEAD), and the output says how many were skipped; tracked files and text inside files are still all checked. A co-author line counts only when the whole name is an AI tool (optionally with a model) or the account belongs to an AI tool; a person's name that contains the same word (for example Jane Claude) does not.

`traces hook --apply` writes a commit-msg hook (a program Git runs before creating a commit): it refuses messages with an AI co-author, `Assisted-by` / `Generated-by` trailers or "Generated with" text (the Linux kernel's `Assisted-by`, required from 2026-01, was dropped on 2026-10-14 in favour of stating the tools used in the cover letter; when another project requires disclosure, follow its rules, and this hook does not apply); people's names still pass, and the error explains how to fix the message. It does not overwrite a project's existing commit-msg hook; when `core.hooksPath` points to a shared or tracked folder, or the hook is a symlink, it writes nothing and reports `CUSTOM_HOOKS_PATH` or `FOREIGN_HOOK`; on a machine without a runnable Python 3 it does not block commits and so checks nothing. Setups without traces install it along with the rest. `--keep-ai-traces` setups and their later updates leave the exclude block and hook alone; only switching from no-traces back to keep removes the two things this mode added. The exclude block is shared between Git worktrees.

## Sources, files and diagrams

```console
python scripts/agf.py context search timeout --root . --glob '*.py' --max-results 12 --max-chars 6000
python scripts/agf.py context extract agf/execution.py --start 1 --end 60 --max-chars 6000
python scripts/agf.py source excerpt examples/research/mini-spec.md --query capacity
python scripts/agf.py source cite spec.pdf --page 375 --quote "in units of 100 milliseconds" --printed 349 --figure 338
python scripts/agf.py source cite spec.pdf --page 368-371 --figure 338 --field CTRATT,MDTS
python scripts/agf.py source cite spec.pdf --list citations.json
python scripts/agf.py source outline spec.pdf --find sanitize
python scripts/agf.py source outline spec.pdf --section 8.1.27.4
python scripts/agf.py source table spec.pdf --figure 338 --field SES,PI
python scripts/agf.py draft compare new.md --finished chapters/
python scripts/agf.py draft tone new.md --like approved.md
python scripts/agf.py natural text new.md --kind explain
python scripts/agf.py natural voice narration.wav --script script.txt --heard heard.json
python scripts/agf.py natural motion moves.json
python scripts/agf.py natural page cover.html
python scripts/agf.py page example lessons
python scripts/agf.py page check chapter.md --pdf B=spec.pdf --conditions
python scripts/agf.py page build chapter.md --out chapter.html
python scripts/agf.py diagram create examples/diagrams/files-transaction.json --format mermaid
```

`context search` uses the existing ripgrep; by default matched text is capped at 16,000 characters in total, adjustable with `--max-chars`; paths and JSON wrapping do not count. `text_truncated` means a single hit's text is incomplete, and `capture_truncated` means the underlying output was cut; when overlong lines leave no complete match to parse it returns an error rather than reporting no results. `context extract` reads only stored regular files, refuses devices, pipes and folders, and computes SHA-256 over the same opened file. The excerpt limit does not cap memory when reading long lines or the I/O for the whole-file hash; this is not resource isolation.

`source excerpt` reads part of a document: `--pages 686-689` (or `2,4-6`) reads those pages of a PDF, and `--query "timer expires"` lists every place where the words stand with their surroundings; `matching_pages` names the pages, `printed` is the number the page itself shows when it differs, and `--regex` takes the query as a regular expression. In a PDF the words are also found over a line break, in any letter case. PDFs are read with poppler's `pdftotext` and `pdfinfo`, or with the optional pypdf when those are missing; with neither the status is `UNAVAILABLE`. `inspect` reports only the number of pages and the hash, and extracts no text. For web pages, use the host's own web tool: since 2026-12-15 the framework no longer has `source fetch`, since every host has one and the framework's own went unused (item 18 of the [inventory](../../studies/records/inventory-2026-12-15.md), Chinese).

A quote needs at least 20 characters. From 10 Chinese characters on it also counts, when no other page of the document has it: official documents often repeat a sentence. When the text of the PDF came from OCR (the file names an OCR program, or one picture covers the page), the result has `text_from_ocr`: compare the picture of the page by eye before you call a quote wrong.

`source cite` checks citations against a PDF: whether the quote appears verbatim on that page, whether the printed page number is right, whether the figure or table caption is on that page, and when not, which page it is really on. `--page` is the file's page (the first page is 1), which often differs from the number printed on the page. `--page` also takes a range such as `147-149`. `--section 7.5.1` uses the PDF's bookmarks to check that the pages belong to that section; without `--page` the section's own pages are searched (needs the optional pdfminer.six). A place cited without a quote is checked with `--figure` or `--field`; when a field name is not on those pages, the result names the page that defines it, and `place_only` counts the citations whose place alone was checked. `--list` checks a JSON list at once, each item with `page` (or `pdf_page`) and `quote`, optionally `printed` (or `printed_page`), `figure`, `fields` and `document`; only problems are listed, and items whose `document` points to another file are skipped and counted separately. Status is `MATCH` (exit 0), `MISMATCH` (1) or `UNAVAILABLE` (3: neither `pdftotext` nor pypdf; nothing is installed automatically). Differences in spaces, line breaks, end-of-line hyphenation and quote shapes do not count as errors; a sentence continuing onto the next page counts as right; `...` means something was skipped, and the parts must appear in the original order on the same page. Captions are recognised in forms such as `Figure 3:`, `Fig. 3`, `Table A-1`, `圖 3` and `表 2`; a long table missing its caption on a page or two in the middle still counts as the same table, but continuation pages after the last caption are reported as not on that page. An 870-page spec takes about 5 seconds. It does not judge whether a quote supports a claim; it does not report when no printed page number can be found; pages without a text layer (scans) are reported as needing a check by eye. `--conditions` also lists, for each quote, the sentences from three before to four after it that carry a condition (if, unless, only, permitted, ...), to compare with your own text; when the quoted sentence ends with a colon ("the following conditions are met:"), the list after it is shown too; it only lists them and does not decide whether you left one out.

`source outline` uses the bookmarks of a PDF as its section tree: `--level` sets the depth, `--find` searches titles with a regular expression, and `--section` prints only that section (cut from its heading to the next one of the same level, without running headers, for which only 40 pages on each side are compared, so a header that stands in one chapter only may stay; it also works when the heading's number is missing from the text layer). When the number printed on a page differs from the page of the file, both are shown, such as `(p. 195, printed 169)`; a citation needs the printed one. `source table` reads a table from the lines drawn on the page: the last cell of each row is the content, and the cells before it form a path such as `331:328 > O > O > R > 29`; a table inside a cell carries the outer row, and `-` is an empty cell. `--field` lists only rows that define those fields, by abbreviation (`SES`) or full name (`"Memory Space Enable"`); `--figure` takes every page that carries the caption (`"Table 7-4"` for a table), follows a long table whose caption is printed only once until its heading row stops repeating, and returns in `before` the text between the section heading and the figure: the condition for the whole table is often stated only there. Both need the optional pdfminer.six (MIT) and answer `UNAVAILABLE` (3) without it; nothing is installed. A PDF without bookmarks gives `NO_OUTLINE`, a table without drawn lines or a scan `NO_TABLE` (both 1): look at the page. On two NVMe specifications (870 and 177 pages) all 27 bit fields kept from S24 match their own number; all 870 pages take about 45 seconds, one page less than a second.

`draft compare` finds the technical names a new text uses (fields, statuses, commands) and shows what the finished parts say about the same name, rarest first; `--name` picks names and `--common` sets when a name is too common to list. It does not decide whether they contradict each other. `draft tone` counts twelve habits of machine-written Chinese per 1000 characters and compares them with a text the user approved; a habit at least twice as frequent and `--margin` above it is listed (`DRIFTED`, exit 1); so is a much larger share of bold text (Markdown and HTML marks without headings; bold from a stylesheet is not seen). It does not measure quality. The kinds follow [speak-human-tw](https://github.com/Raymondhou0917/speak-human-tw) and [stop-slop](https://github.com/hardikpandya/stop-slop) (both MIT); the patterns are our own.

`natural` compares a work with works of the same kind made by people and shows how many habits of models it has. `natural text FILE --kind news|explain|speech|essay|story` gives a score from 0 to 100: of 100 works of that kind by people, how many show these habits less. 90 and more returns `WARN`, with the habits, the sentences and the most machine-like part; below 200 Chinese characters there is no score. `natural motion` reads a Lottie file or a list of moves (JSON: `element`, `property`, `start`, `duration`, `easing`) and looks at how much the lengths and the gaps vary. `natural voice` reads 16-bit WAV and shows pauses, breath groups and pitch next to the usual range of people; it gives no score, since readers differ so much that a new set of recordings could not be told apart. With `--heard` (written by `templates/voice/listen.py`) it checks for misread words and returns `MISREAD` with exit code 1, since that is a mistake and not a style; speech recognition mishears too, so listen to those places. It writes a number as 2024 whichever way it was read, so numbers are listed under `listen_yourself` for you to hear. `natural page` runs [Impeccable](https://github.com/pbakaus/impeccable) (Apache-2.0, in a container without network) to find the usual machine-made looks of a page; without the image it returns 3. The score warns and never blocks. **It measures habits and does not prove who made a work**; works of people reach 90 too (`checked.people_at_90`).

`natural vote PAIRS.json --output vote.html` makes a blind test page: two works side by side, which one looks more machine-made; the answers go to `vote.key.json` and are not in the page. `natural tally vote.key.json --answers ME=CODE OTHER=CODE` shows how often each voter was right, how likely that is by guessing, and whether the score agrees with the voter; an AI of another vendor may stand in for a person only after both answered at least 12 questions and agree in 75 percent. `natural learn WORKS.jsonl` measures the reference anew from your own works (every row has `kind`, `by`, `pair` and one of `text`, `moves`, `file`; at least 10 works by people and 10 by models of every kind); `--reference FILE` then compares with it. Where the numbers come from and what they do not show is in [tools.md](../tools.md) (Chinese).

The results and optional records of `run` include the full command arguments; avoid putting passwords or tokens directly in arguments; the tool does not detect or mask secrets.

To lower the risk of large or repetitive data exhausting resources, text sources are limited to 50 MB and 50,000 lines, HTML additionally to 50,000 text units; one PDF selection may not exceed 50,000 pages, and extracted text may not exceed 20 million characters in total. Exceeding a limit is an explicit error, and unread content is never presented as a complete result; shrink the file or select PDF pages, or use `context extract` when the line numbers are known. A `source diff` between different sources is further limited to 10,000 units on both sides combined and a product of counts of at most 4 million; identical normalised content can be compared directly. When over the limit, narrow the local comparison first. The output `--limit` is not a limit on run time or memory. A PDF parser may still use many resources before extracting a single page; these limits are not isolation.

`page build` turns one text file into a single HTML teaching page: a situation, numbered drawings, sections with their sources, easily confused points and questions. Light and dark themes and phone widths are covered, and nothing is loaded from elsewhere. `--edition en` writes a short edition instead, and `--fragment` only the body, for a site with its own frame. `page check` works without a browser: text wider than its box, texts on top of each other, lines through text, overlapping boxes, gaps in the figure numbers, and the limits set in `series.json` (bold passages and sources per section, patterns to avoid); with `--pdf NAME=FILE` every source is compared with its page. Problems give `PROBLEMS` (exit 1). Text widths are estimates, and it cannot tell whether a drawing or a sentence is right. `page example` writes an example chapter. The format is described in [teaching-page.md](../teaching-page.md).

`page review` asks another vendor's model (Codex CLI) to compare teaching pages with their sources; it takes several pages and several sources (`--source NAME=FILE`: PDF, HTML, plain text or program code). Only these files are put into a temporary folder, the reviewer can only read and has no network, and for every statement it has to give the page and the exact words. The program then looks each quote up itself: on that page (`on-the-page`; for a source without pages the line is given as `line`), on another page (`on-another-page`), or nowhere (`not-found`, listed in `not_counted` and not counted). `to_decide` holds what the reviewer thinks is wrong, `pages_without_a_statement` the pages nobody looked at. When no quote is found, no command printed text of a source, or it did not finish, the status is `NOT_A_REVIEW` (exit 1). **The whole text of the sources is sent**, which many specifications and papers do not allow, so without `--sources-may-be-sent` the answer is `BLOCKED` (5) and nothing goes out; `--dry-run` only shows the prompt. Pages with something that looks like a key or personal data, and projects not in `personal` mode, are not sent either; for a source that was stopped, `blocked` says whether its name or its content was the reason, with the line numbers (`lines`) but never what the line holds. `--focus "what to look at first, what is settled"` is added to the prompt. It checks whether the source says so; whether the page is right is still yours to read.

`diagram create` turns a JSON model of a flowchart, sequence or state diagram into diagram source; `--format mermaid` uses `look: neo` by default. The model needs 1–15 nodes, each label 1–12 display characters (not counting `<br/>` line breaks); beyond that, split the diagram or map to short aliases explicitly; nothing is truncated automatically. Flowchart nodes can use `"shape": "decision"` to draw a diamond, and all its outgoing edges need non-empty condition labels; draw.io keeps the diamond too. For other diagram types edit the [diagram templates](../../templates/diagrams/README.md) directly; there is no separate JSON syntax for them.

`diagram transitions INPUT --state-column NAME [--group-column NAME] [--delimiter comma|tab|pipe] [--output FILE]` computes state transitions first, and `diagram create FILE --format mermaid` then draws them. The input must be a UTF-8 delimited table with a unique header, whatever the extension; free-text logs must be normalised explicitly first. Limits are 20 MB, 100,000 records and 15 distinct states; exceeding them is an error. A state must be 1–12 characters; whitespace is not trimmed and states are not merged. Records are taken in file order within each group, and adjacent repeated states are counted; it does not sort by time or infer legality, causality or how long the last state lasted. The output holds the source SHA-256, groups, record count, transition counts and a compatible model; without an output only JSON is returned, and an existing output file is never overwritten.

`diagram validate` recognises the three types above, block / block-beta, timeline, gantt and front matter; it checks only the declaration and reports hints about the neo header, does not parse the full syntax, and does not count nodes or characters in hand-written diagrams. Only `render ... --execute` starts the native tool; `--tool` and repeated `--tool-arg` name the real executable or JS entry, and existing output is kept. Without `mmdc` it reports UNAVAILABLE, and it neither installs it nor falls back to AI-generated images; a successful output still needs a check of meaning and layout. The [diagram examples](../../examples/diagrams/README.md) and [trace examples](../../examples/trace/README.md) list what each observes.

## Binary files: values, bit fields and hex dumps

`binary` needs only the standard library and reads stored files read-only, whatever the extension. Run the steps below in the framework root; in a configured project use the CLI path listed in `.agf/managed/agf-cli.md`. `offset` is the position in bytes from the start of the file; integer arguments may be decimal or `0x` hexadecimal.

First create an 8-byte teaching file; this only creates synthetic data and refuses to overwrite an existing file. The whole block can be pasted into PowerShell or a Linux shell:

```console
python -c "from pathlib import Path
p = Path('.agf/artifacts/bin-demo.bin')
p.parent.mkdir(parents=True, exist_ok=True)
with p.open('xb') as f:
    f.write(bytes.fromhex('34 12 AB 80 01 FF 00 41'))"
```

Then read two bytes, read a field that crosses bytes, and look at the full raw layout:

```console
python scripts/agf.py binary bytes .agf/artifacts/bin-demo.bin 0x0 2
python scripts/agf.py binary bits .agf/artifacts/bin-demo.bin 0x3 7 2
python scripts/agf.py binary dump .agf/artifacts/bin-demo.bin 0 8
python scripts/agf.py binary bytes .agf/artifacts/bin-demo.bin 0 2 --endian big
```

The first result is `value_hex: "0x1234"`, `value_decimal: "4660"`; the second reads 2 bits starting at bit 7 of the first byte of `80 01`, giving `0x3` / `"3"`. The last one switches explicitly to big-endian and gives `0x3412` / `"13330"`. Each line of `dump_lines` holds the offset, up to 16 bytes of hex and the printable ASCII; control characters are shown as `.`, and the raw data is not changed.

| Command | Range and meaning |
|---|---|
| `binary bytes FILE OFFSET SIZE [--endian little\|big]` | 1–64 bytes at once as an unsigned integer; little-endian by default |
| `binary bits FILE OFFSET BIT_OFFSET NUM_BITS` | `BIT_OFFSET` 0–7, `NUM_BITS` 1–64; always little-endian / LSB-first, spanning at most 9 bytes |
| `binary dump FILE OFFSET LENGTH` | 1–4096 bytes of raw hex/ASCII; no byte-order conversion |

Little-endian means the low byte comes first; LSB-first means counting starts from the lowest bit. These are two separate conventions: a big-endian file does not tell you where bit 0 is. When you have only a field name, a hardware address or signed / MSB numbering, check the spec against the file first rather than guessing arguments. Larger files can be read in pieces without scanning the whole file first.

Successful values include `raw_hex`, `value_hex`, the decimal string `value_decimal` and the actual `byte_order`; bits also list the bit order, start and width. Shared information includes the requested and obtained bytes, the size at open time and `range_sha256`, computed only over the piece actually read; it is not a whole-file hash and does not prove the source had no concurrent change. Decimals in JSON are strings, keeping values beyond normal JavaScript integer precision.

Negative values, zero lengths, values over the limit, or `offset + length` beyond a signed 64-bit file position are refused before reading. When `bytes`/`bits` run short at the end of the file they return ERROR with a non-zero exit code and no fake value; `dump` returns the lines read, `PARTIAL` and the requested and obtained lengths, with exit code 1. Changing the demo above to `dump ... 0 16` gives a partial result of 8 of 16 bytes; callers must check the status and exit code. Missing files, unreadable files and ordinary operation errors are non-zero; argument parsing errors use the standard help and error output.

The file is checked to be regular both before and after opening, and on POSIX systems a non-blocking flag is added where available, so a file swapped for a FIFO (named pipe) does not hang; symlinks to regular files still follow the system's normal reading behaviour. Virtual or network file systems may also present regular files, and a type check does not prove the content is a static snapshot. This is not a sandbox, and it does not guarantee isolation from races or special paths on every file system. Without `python`, use the installed `python3` or Windows `py -3`; no interpreter is installed automatically. Byte-order semantics follow [Python `int.from_bytes`](https://docs.python.org/3/library/stdtypes.html#int.from_bytes), and file operations follow [Python `os`](https://docs.python.org/3/library/os.html).

## Running, checking and hand-offs

```console
python scripts/agf.py run --cwd . --timeout 10 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py run --output-dir .agf/runs/queue-01 --max-chars 2000 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py run --max-output-bytes 1048576 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py check --root . --config templates/quality.framework.json --profile full
python scripts/agf.py task record --input examples/task.json --root . --output .agf/task.json
python scripts/agf.py task check .agf/task.json
```

`run` really executes the given program and must be within the current authorization. It takes an argument array and supports `--max-chars`, `--encoding`, timeouts and truncation reports; `.cmd/.bat` need dedicated wiring. In quality JSON, `{python}` becomes the current interpreter; an empty check list cannot pass.

When output is truncated, `stdout` / `stderr` hold only the beginning. When the command fails or times out, `stdout_tail` / `stderr_tail` additionally hold the last part (at most 4,000 characters and no more than `--max-chars`), because error messages are usually at the end. `check` does the same. When the command passes or the output was not truncated, these two fields are absent.

`--max-chars` limits only the returned text. To limit the raw output, use `--max-output-bytes N`, which caps the bytes kept from stdout and stderr combined; a single check in quality JSON can also set `max_output_bytes`. Exceeding it stops the command and returns FAIL with `exit_code: 125` in the result, and the CLI itself exits 1; a timeout is still 124. Exactly reaching the limit and finishing completely can pass. `capture_complete: false` means the evidence is incomplete, `process_exit_code` keeps the child's real exit code, and `stdout_bytes` / `stderr_bytes` mean only what was kept, not the program's total output, and are `null` when the length cannot be obtained. Even if the child returned 0, exceeding the output limit or a failed capture cannot pass; the command has already run, so do not rerun an operation that may have side effects just to get its output back.

Without a byte limit, output keeps being buffered, and large output can still fill the disk. Both modes wait for the parent process to end and for the stdout/stderr pipes to close; when descendants keep holding the pipes, it waits until they close or the timeout, and a timeout reports an incomplete capture. This does not mean a descendant that closes or redirects the pipes itself has ended. The limit does not cover metadata, files the program writes itself, memory or network, and it is not process isolation. On POSIX it tries to clean up the process group; on Windows, when the parent exits first and descendants still hold the pipes, it reports `parent_exited_descendants_unknown` and an incomplete capture, and cannot guarantee descendants are cleaned up. For full diagnostics, raise the limit or reduce the command's output; commands with side effects are never rerun automatically just to complete a record.

To keep diagnostics, use `run --output-dir DIR`. The path is relative to the folder the CLI is called from and does not follow `--cwd`; the folder must not exist yet, and any existing destination, symlinks included, is refused. Before the command starts, three files are created and opened: `stdout.bin` and `stderr.bin` hold the captured bytes, and `result.json` records the exit code, encoding, byte counts, whether the summary was truncated and the file paths. Output from over-limit, non-zero and timed-out runs is kept too; without this option no extra record is left. The saved content is not masked automatically; choose the local location and sharing scope according to the task.

On POSIX the final output folder is created with mode `0700`, and existing parent folders are not adjusted; other platforms follow local access control. This is not isolation or an automatic privacy guarantee. When saving metadata fails after the command finished, the returned `evidence.metadata_saved` is false and the real execution result is kept; read the command's PASS/FAIL and whether the record was saved separately. Check the raw output and current state first, and do not rerun finished writes just to complete the record. A failure while preparing to start may leave a new folder and empty files, and the error says the command did not start.

Task records may list any local files and do not depend on Git. `verification`, `next_steps` and `boundaries` are optional string arrays holding verification done and not done, next steps and the scope of operations; verification items should give the actual time and where the results are. `checks` is also an optional string array, with the check commands the next person runs and their expected results; `task handoff` puts it in the first section. The UTC `recorded_at` the tool adds means only when the record was created, not that the tests were just rerun. The five things needed when another tool (OpenCode, Codex) takes over are in the record too (added 2026-11-29): `task_id` (generated when not given, for example `T-20261129-1530-a1b2`), `task_status` (todo, doing, blocked, review, done; default doing), `done`, `risks`, and `changed_files`: with `--repo`, Git fills in uncommitted paths and also records the branch. A hand-off starts with the task id and status. `task handoff .agf/task.json --output .agf/handoff.md` checks the evidence and produces the hand-off; old v1 records can still be read, and continuation information that was never recorded is not invented.

When a full task record at every milestone is too heavy, use `task checkpoint`: it writes only three things, done, in progress and next, each repeatable; `--risk` records a risk the next session must know. `--repo .` adds the branch, HEAD and uncommitted paths, collected by the program rather than from memory; `--append <hand-off file>` appends a "checkpoint" section to the end of that existing file without touching anything else. For example:

```console
python scripts/agf.py task checkpoint --done "parse() done (a1b2c3d)" --doing "format()" --next "run the format tests" --repo . --append HANDOFF.md
```

Checkpoints are only ever added, and whoever takes over reads the whole file each time. `task tidy HANDOFF.md` says how many can go; with `--apply` it moves the old ones to `HANDOFF-archive.md` beside it and keeps the newest 5 (`--keep` changes that); nothing else in the file changes. Above 10, `task checkpoint` and `agf health` say so.

Git identity is kept only with `--repo`; an SVN revision or other version conditions can be obtained with the native commands and listed as evidence. Equal hashes are only a file-identity check; whoever takes over still reads the sources and current changes. `git summary/scope` stays Git-specific and is not wrapped into a general version-control API.

When the Git status cannot be decoded reliably as UTF-8, the hand-off record reports an error instead of treating replacement characters as the original path. `git summary/scope` and `task record --repo` run local Git: textconv and external diff are disabled for diffs, but Git may still start a clean filter (an outside program that converts working files before Git sees them) according to local settings. Review untrusted working folders or Git settings first and use suitable isolation; these commands are not a sandbox. With text conversion disabled, earlier recorded Git status hashes may change; check the actual differences before deciding whether to record the hand-off again.

### Lessons

```console
python scripts/agf.py lessons add --input lesson.json --root .
python scripts/agf.py lessons list --target .
python scripts/agf.py lessons collect --target . --apply
python scripts/agf.py lessons status L-20261222-1257-40cc adopted --reason "written into practices"
```

`add` records one lesson in the project's `.agf/lessons/`; `collect` copies the records to a shared folder on this computer only; `status` records whether a lesson was adopted or rejected, and why, on that shared copy. `list` shows the lessons without a decision, those that came back first, and names records it cannot read in `damaged`; one with `collected: false` must be collected before a decision can be recorded. Look at `list` before changing the framework, so that nothing is forgotten.

## Handing work to free models

```console
python scripts/agf.py ask --list
python scripts/agf.py ask --task review --deadline 900 --file change.diff --prompt "List real defects, each with line number and consequence"
python scripts/agf.py ask --task review --deadline 900 --split --file guard.diff --file backup.diff --index review-index.md --prompt "List real defects, each with line number and consequence"
python scripts/agf.py ask --task summary --file notes/article.md --dry-run
python scripts/agf.py project update --target ../my-project --data-mode commercial --apply
```

`ask` hands mechanical work to measured models:

- **Task classes**: review (a first-pass second opinion), summary, quick-check (quick lookups in public repositories), check (links, formats, document checks).
- **Order**: written in `adapters/models.json`; a model must first be measured with the known-answer tasks in `evals/models/` before it is listed. Models are called in order; on rate limits, exhausted quota, overload or timeouts it moves to the next.
- **Fallback**: when none can be used, it falls back to Claude Haiku 5.5, at most 1 USD per day, stopping beyond that. Before each call a reservation of 0.25 USD is written to `ask-ledger.jsonl` in the user settings folder (with a file lock, so two runs at once cannot both pass), and replaced with the real cost afterwards; on a timeout or when no cost is reported, the reservation stays. `evals/models/run.py` follows the same limit when measuring Haiku.
- **Warnings**: the result's `warnings` (also appended to `summary`) explain two situations; warnings do not change the exit code.
  - The review was answered by the Claude fallback: if the change was also written by Claude, this does not count as a review by another family. No warning when you named Claude with `--model`.
  - The gateway did not respond: none of the models in the order were actually asked; start the gateway and run again.
- **Codex**: through `ask` it receives only public data. Its read-only sandbox blocks writes but not reads, so instructions hidden in the files sent could make it read private files. Formal reviews at the end of a stage call Codex CLI directly on the repository, not through `ask`.
- **OpenRouter**: only `:free` models are allowed, so credit is never touched.
- **Public-only models**: models marked `public_only` in models.json (for example preview models that log prompts) are skipped for project data in favour of the next one.
- **Input size**: for models with a recorded limit (`limit`: the most tokens per call or per minute) in models.json, an estimated input above the limit is not sent; it moves to the next model and writes the reason in attempts.
  - The estimate is deliberately high: 1 token per 3 ASCII characters and 1.5 per other character. For the 59 KB of Rust and diff on 2026-12-05, Groq counted 16,381 tokens; the estimate was about a fifth higher.
  - Only limits actually seen are recorded. Today only Groq's free gpt-oss-120b: 8,000 per minute.
- **Timeout**: `--timeout` (default 300 seconds) is the deadline for each model's whole answer. It used to cover only a single read, so an answer that trickled in never timed out: on 2026-12-05 it was set to 600 seconds and the wait lasted over 20 minutes.
- **Overall deadline**: `--deadline` (optional, unlimited by default) is the deadline for the whole call, all models and all pieces together.
  - Each model waits at most the shorter of `--timeout` and the time left.
  - Once time is up, models not yet tried and pieces not yet sent are recorded as "not tried"; waiting for one-piece-per-minute limits counts too.
  - On 2026-12-06 one first-pass review waited a full 300 seconds on each of three stuck models, so `--deadline 900` is recommended for first-pass reviews.
- **Secret check and token counts**: settings such as `CLOUDFLARE_MAX_TOKENS = 4096` or `max_tokens: 8000` that give a "token count" are not passwords. Here a token is the unit models count text in. Three conditions must all hold:
  - The name is a way of saying token count (the word before token or tokens is one of max, min, num, total, input, output, prompt, completion, context, reasoning, or the word after is one of limit, count, budget, per, max, min, total).
  - The name contains none of key, secret, passw, pwd, credential, auth, api, bearer, session, access, refresh, private, cookie.
  - The value is 1 to 7 digits.

  A line whose whole value is `true`, `false` or `null` (in any case, with or without a semicolon or comma after it) does not count either, such as `vf_token = true;`: that is a switch or an empty value, never a key.

  Other lines matching the "name = value" rule are still treated as passwords, and a single such line keeps the whole file from being sent.
- **Split first-pass review** (`--split`, review only): for changes too large for some models.
  - **The whole change first**: the whole change is first sent in order, and if any model in the order accepts and answers (for example Gemini 3.5 Flash with its large context), nothing is split. Only when no model in the order answers is it cut into pieces, each sent in order. Piece sizes and the index are computed before splitting, and a configuration error stops the whole call before anything is sent. This was changed on 2026-12-12 following [Z9](../../studies/research-2026-11/Z9-split-index.md) (Chinese): with split input, models tend to treat functions in other pieces as non-existent.
  - **Piece size**: no larger than the smallest limit among available models, or set with `--piece-tokens`.
  - **How it cuts**: a file that fits is not cut. A diff that does not fit is cut by file, then by hunk (a hunk is a block of changes in a diff starting with `@@`), each piece repeating that file's header; other text is cut by top-level blocks. Split a diff by feature into several files first, one `--file` each, and the pieces will line up with the features.
  - **Index**: each piece carries a function index of the whole change and asks the model to report only code visible in that piece. `--index` can supply your own index (name, file, one-line purpose); otherwise one is generated from the diff with only file and function names.
  - **Pace**: models with a per-minute limit get one piece per minute.
  - **Report**: states how many pieces there were and which model answered each. When using these opinions, judge them against the full change, and say in the review report that the first pass was split. In the Raft review of 2026-12-05 the pieces were sent without an index, and none of about 85 opinions held up, mostly from treating functions in other pieces as non-existent.

**Classifying data before sending**:

- **Private**: never sent; the whole call exits 5. What would be sent (the files and `--prompt`) is checked by the rules below and then by the pinned Gitleaks in an offline container (since 2026-12-15); both must pass. On fake tokens of twelve services the rules below caught 8 and Gitleaks 11, together all of them. Without Docker or the image only the rules below decide, and the result's `secret_scan` says so. This includes:
  - Keys, certificates and environment files (`.env*`, `*.env`, `.envrc`, `*.key`, `*.pem`, `id_rsa*`, file names with credential, secret or password).
  - Every file and folder under the home folder whose name starts with `.` (`.ssh`, `.claude`, `.config`, `.bash_history`, `.gitconfig`, `.codex` and so on), and system paths such as `/proc` and `/etc`.
  - Strings in the content that look like keys or passwords, including unquoted settings such as `API_KEY=...` and `password: ...`; values read at run time, such as `password = getpass()`, do not count.
  - Binary files or files that are not UTF-8 (for example UTF-16), because they cannot be checked.
  - Logins not written after a setting name: JSON Web Tokens, `Bearer` tokens, passwords in URLs (except sample text such as `user:password`), Slack and Discord webhooks, and `api_key = long-string` in the middle of a line.
  - Personal data in unpublished files: e-mail addresses (not those of domains reserved for examples, such as `example.com` and `.invalid`, nor `git@host`), phone numbers (Taiwanese mobile numbers and international numbers starting with `+`), Taiwanese ID numbers and credit card numbers. ID and card numbers must pass their check digits; ordinary long numbers do not count. Names, addresses and customer lists have no fixed shape and **cannot be recognised**, so "not stopped" does not mean there is no personal data.
  - Unpublished files outside this call's project.
- **Public**: tracked, unchanged, identical to the remote branch on origin, and origin is a public repository. Tracking a local branch or another remote (for example a private fork) does not count. Whether the repository is public is checked with `gh api` and cached for a day.
- **Project**: other files, and the text of `--prompt`.

**The project's data mode** is recorded as `data_mode` in the manifest and set by `project install/update --data-mode`. `ask` looks upward from `--root` for the nearest `.agf/manifest.json`; when the files sent belong to different projects, the strictest mode applies. A manifest without a mode, an unreadable one, or one with another value counts as `off`; outside any agf project it counts as `personal`, the result says `"data_mode_from": "default"`, and it reminds you to use commercial for commercial products.

- `personal`: public and project data may go to any model in models.json. Used when a new project does not specify one; `project plan` says so and reminds you to add `--data-mode commercial` for commercial products. When installing for a user, ask first whether the project is a commercial product: the program cannot tell.
- `commercial`: outside models receive only public data; project data goes only to Claude (the Haiku fallback). The project rules also get one more sentence: before using any third-party code, package, asset, model or dataset, list its licence and its obligations for a commercial product and have the user confirm (since 2026-12-15).
- `off`: nothing is sent, and the model-routing module is not installed. Projects set up before 2026-11-29 without a mode use this.

Both personal and commercial turn on the model-routing module, which adds the sentence "hand mechanical work to `agf ask` first" to the resident rules. The module declares the `network`, `run_commands` and `read_secrets` permissions: when the policy file forbids them, set up with `--data-mode off`.

The gateway key is read from a file with mode 600, and refused when others can read it. The project's event log records only task, model, success, data class and token counts, never the content sent. `--list` lists tasks, models, measurement results, today's fallback spending, whether this computer has the gateway's key, and whether the gateway is reachable. Without a gateway it says that the command is optional; to run one, see [Setup](setup.md).

OpenCode and Codex read AGENTS.md when a new session starts. In newly set up projects the framework-generated AGENTS.md points to the latest hand-off; an AGENTS.md you wrote yourself is never rewritten, and when it does not point to a hand-off file, `project status` reminds you under `handoff_notices`.

## A formal review by another model family

```console
python scripts/agf.py review --base LAST_REVIEWED_COMMIT --intent-file intent.md --out review.md
```

`agf ask --task review` is a cheap first pass over the files it sends. `agf review` is the formal one: the Codex CLI reads the commits after `--base` itself and may run the code and its tests.

- **It gets a clean copy**: the commits from `--base` to `--head` only, without older history, other branches, the names and addresses of the authors, files Git ignores and without uncommitted work (`uncommitted_not_reviewed` counts the files left out). The copy is deleted afterwards; the reviewer cannot change your project and has no network.
- **What this does not stop**: its sandbox can still read other files on this computer. `outside` lists the paths outside the copy that its commands named; files opened inside a program do not show there, and `../` is read from the top folder of the copy. The contents of submodules are not in the copy; those that changed are listed in `submodules_not_reviewed`.
- **What counts as a review**: a failed run, a timeout, a turn that did not complete, no command at all or no answer gives `NOT_A_REVIEW` and exit code 1.
- **What is never sent**: a project whose data mode is not `personal`; commits that hold a file named like a key; a changed file or a commit message that looks as if it held a password, or a file with personal data (the commit and the lines are named). A file that a later commit deleted counts too, because the history still holds it. Add `--looked-at FILE` only after you looked and it is not real. Files that these commits did not change are checked too and all listed the first time; once you looked at them, `--looked-at-unchanged` leaves only the changed files to check.
- **`--intent-file`** says, point by point, what the change is meant to do and where to look. `--dry-run` only checks and shows the text that would be sent.

## Hooks and templates

The Docker template is a minimal demonstration that runs `doctor`, not the full framework. When you run `docker build -f templates/Dockerfile -t agf-doctor .` from the framework root, Docker reads `templates/Dockerfile.dockerignore` next to it; the only source files it allows are `agf/*.py` and `scripts/agf.py`, and the Dockerfile copies only those. Docker still sends the Dockerfile and the ignore file themselves to the builder, and these files should not hold secrets either. The build fetches the base image; handle that according to the current authorization before running it.

When exporting through `integration template`, export both `dockerfile` and `dockerfile-ignore`, name the latter "the Dockerfile name plus `.dockerignore`" and place it next to the Dockerfile; for example `Dockerfile` with `Dockerfile.dockerignore`. A Dockerfile-specific ignore file takes precedence over the `.dockerignore` at the root of the context, so do not assume the two are merged. The general `dockerignore` template goes at the context root as `.dockerignore` and serves a different purpose from the specific allow-list. Neither guarantees that every secret is recognised: check the actual build context, the allowed source files, the builder and the image before deciding whether to build or share. Docker's behaviour is in the [official documentation](https://docs.docker.com/build/concepts/context/#dockerignore-files).

Another doctor template can run from the framework root with `docker compose -f templates/docker-compose.yml run --rm doctor`. By default Compose resolves relative paths from the folder of the settings file, and the two read-only mounts point at the framework's `agf/` and `scripts/agf.py`; recheck the paths when using `--project-directory` or moving the file. The read-only mount still lets the container read the whole `agf/` folder, so check its content first; `network_mode: none` does not stop the image being pulled beforehand. Mounts and permissions need verifying in your actual Docker / Windows environment.

```console
python scripts/agf.py integration list
python scripts/agf.py integration template quality
python scripts/agf.py integration template opencode-plugin
python scripts/agf.py integration hook --target ../my-project --kind git
```

The Git hook and OpenCode plugin pick the shared source or the tool copy from the same manifest. First make sure the target's `.agf/quality.json` holds checks you really need; the Git hook keeps existing files, and AI hooks follow the version-specific wiring plan. The OpenCode template runs quick checks only after successful edit/write calls and does not cover every shell, patch or outside change.

`check --profile periodic` runs only the checks whose `profiles` include `periodic`, for checks that are slow, not run normally, and most likely to break quietly: demonstrations the documents tell readers to run, commands in the README, building from scratch in a new folder. The template from `integration template quality` has examples of all three; replace them with the project's real scripts and delete the ones that do not apply. Run both `full` and `periodic` before declaring a stage complete or tagging.

`check` has four overall results. `PASS`: everything passed and the sources did not change during the run. `FAIL`: at least one item failed (exit 1). `BLOCKED`: an item's program was not found, so it did not run, while the other items ran to the end; this is neither a pass nor a failure (exit 3). `STALE`: a source fingerprint (HEAD plus a hash of the staged and unstaged differences of tracked files) is taken at start and end, and the two differ, meaning the results do not belong to one version and must be rerun (exit 1). New untracked files are not in the fingerprint; outside Git, `sources.available` is false. Each item can have `proves`, saying what a pass means and what it does not, carried into the result as is. `--report PATH` also saves the whole result as a receipt file (overwriting the old one), with the path relative to the folder the command runs in. A wrong working folder is still an error before anything runs, because that is a configuration error, not a missing tool.

The Git hook's `--apply` and `check --profile quick` share the configuration validation: check names, argument arrays, profiles, working folders, timeouts and encodings, and at least one quick check is required. Invalid settings are refused before the hook or install record is written; no configured command is executed during the install. Whether the executables are available and the commands succeed still has to be confirmed by running the checks within the authorization; a successful install does not mean the checks passed.

When quota runs out, the conversation is compacted or the model is switched, the continuity hooks keep the state in files: `integration template claude-continuity-hook` gives the program and `integration template claude-continuity-settings` the settings.
What they do: at session start, if the project has a hand-off file (by default `HANDOFF.md`, `.ai/HANDOFF.md`, `docs/HANDOFF.md`) or a checkpoint left last time, they remind the AI to read it first; when resuming an old conversation whose cache has expired, they tell the user the estimated cost of re-reading. Before compaction they ask the summary to keep the task, decisions, commits and next steps; after compaction, on API errors (for example quota exhausted), at session end and before a model switch, they write the Git state, errors, the AI's last message and the compaction summary to `.agf/checkpoints/latest.md` (keeping the 10 most recent as well). On a model switch while the cache is still warm, if the estimated re-write cost exceeds 0.5 USD, a cost reminder is shown and nothing is blocked by default. When the AI is about to finish and this session has made commits since the hand-off file was last changed or committed, they remind it to update the hand-off once.
With `"save_prompts": true` in the settings and `claude-continuity-hook.py user-prompt <settings file>` on the `UserPromptSubmit` event, the hook keeps what the user said in this session (at most 2,000 characters each, at most 20), and checkpoints include the latest 5; when that section is too long, older ones are dropped first. The files are kept in `.agf/checkpoints/` and deleted after 7 days unused. This is for "an important decision was said only in the conversation": after a session is cut off, the new session sees it in the checkpoint. It is off by default because what you type may include passwords or keys; before turning it on, make sure `.agf/` is never committed or shared. Without a hand-off or checkpoint they print nothing and add no tokens. Checkpoints hold only facts a program can collect; plans and decisions still belong in the hand-off. If `.agf/` is not in the project's `.gitignore`, add it. In headless sessions with Claude Code 2.1.325 on 2026-11-18: SessionStart, Stop and SessionEnd fire; PreCompact, PostCompact, StopFailure (including whether it fires when quota runs out) and PreModelSwitch have only unit tests, and whether the model acts on the Stop reminder was not tested either. In the same day's measurement, all 4 new sessions that took over read the checkpoint first, but the work state was already in files, so no money was saved ([measurement record](../../studies/research-2026-11/G-measurement-2026-11-18.md), Chinese).

For forms that native permissions cannot stop (`git -C . push`, `sh -c`, sessions started from a parent folder), use the guard hook: `integration template claude-guard-hook` gives the PreToolUse hook program, `integration template claude-guard-settings` the lines to add to the settings file, and a JSON file lists the protected paths. Installed in `~/.claude/settings.json`, it applies to every session. It reads only the command line and cannot see what a program does after it starts or commands assembled at run time; it guards against slips by the AI, not against a manipulated AI. Known forms it cannot stop and that will not be chased: shell or Git aliases defined and used on the same line, `busybox sh -c`, subcommands `xargs` reads from input, scripts, `make`, `curl`. For `gh` and `glab` only read commands pass (`view`, `list`, `status`, `diff`, `checks`, `checkout`, `download`, `api` with GET only, and so on); everything else (opening PRs, triggering workflows, setting secrets, commenting, printing the login token) is stopped and left to the user. MCP tools whose names show they push, open or merge PRs, create releases or delete repositories, or that are non-read tools on GitHub or GitLab servers, are stopped too. Settings files that could turn the guard off (each tool's hooks and settings, `.claude/settings*.json`, `agf-guard.json`, `.agents/hooks.json`, `.git/config`) cannot be written by shell or patch, only by Edit and Write, so the content can be checked and is backed up first. Calls it cannot read are always stopped. Shell variables in paths are substituted first when set earlier on the same line (`R=dir; rm $R/x`, `export R=dir`), as are `$PWD` and environment variables; when a delete command's path still holds something unreadable (unset variables, `$(...)`, backticks, `${X:-y}`, `$1`, loop variables), it is stopped whenever `delete_protected_paths` is set: write the path out or let the user run it. The content of a heredoc (multi-line text attached to a command with `<<EOF`) is checked as commands only when handed to a shell to run (for example `bash <<'EOF'`); otherwise only the `$(...)` and backticks that would expand are checked. The forms covered and not covered are described at the top of the program and in `tests/test_guard_hook.py`.

The settings file has three more keys (added 2026-11-29):

- `worktree_roots`: where worktrees (a second working folder of the same repository, each on its own branch) may live. In a protected repository and its worktrees, only `git worktree add`, `move` and `remove` with paths inside these folders pass; `--force`, other locations and checking out a protected branch directly are stopped. Without a branch, Git uses the folder name as the branch name, so `git worktree add ~/src/agf-wt/main` is stopped too. Inside the worktree, commit to its own branch as usual.
- `protected_branches` (default `["main", "master"]`): whenever a repository's shared `.git` is inside a protected path (that is the protected repository and all its worktrees), commands that touch these branches are stopped: commit, merge, rebase, reset, cherry-pick, revert, am and pull while the branch is checked out; rebasing it; `branch -f/-d/-D/-m/-c` or creating a branch of the same name; `update-ref` on it (including `update-ref HEAD` when HEAD is it) and `symbolic-ref` pointing at it; `checkout` or `switch` to it; destinations matching its fetch refspec (including `*`). Starting a new branch from it (`git checkout -b topic main`) still works. Pointing at the protected repository with `-C`, `--git-dir` or `GIT_DIR=` in front of the command is treated the same. Other repositories are not affected.
- `delete_protected_paths`: the target projects you list. Inside them, `rm`, `rmdir`, `unlink`, `shred`, `truncate`, `find -delete` and `find -exec rm` (every starting point is checked), and Git commands that delete files or discard work (`clean`, `reset --hard`, `checkout --`, `switch -f`, `restore`, `git rm`, `branch -d/-D`, `stash drop/clear`, `worktree remove --force`) are stopped and left to you; deleting a symlink in the project that points elsewhere is stopped too. Not covered: `mv` of files out of the project, `git checkout <commit> <path>` without `--`. Do not list temporary folders here.

A worktree is not a sandbox: file permissions are the same as before, and the guard still reads only the command line. Add the guard's own settings folder (for example `~/src/.claude`) to `protected_paths`, and only you can change the settings. New keys may be written into the settings only after the new hook version is in effect: an old hook that sees an unknown key refuses every call.

Claude Code's native permissions can come from `integration template claude-permissions`: it stops Edit and Write in protected folders, and stops `git push` and creating PRs/MRs. Replace `//ABSOLUTE/PATH/TO/PROTECTED/**` with the real absolute path (a leading `//` means from the root) and review it before merging into the project's `.claude/settings.json`; `project install` does not write it for you. With the placeholder left in, the Edit and Write rules protect nothing. These settings load only when Claude Code starts from that project folder; sessions started from a parent folder do not use them. Tested with Claude Code 2.1.325 on 2026-11-16 (once per case): Read rules stopped Read, Glob and Grep; Edit and Write rules stopped those two tools, and `cp` into a protected path was stopped too, but `python3 -c` could still write there. Command rules match only the start: `git push`, `gh pr create` and `glab mr create` were stopped, `git -C . push` was not. When Bash is not among the allowed tools, read-only commands such as `find` and `head` still run in the working folder; to remove Bash entirely, use `--disallowedTools Bash`. Per-item records and what was not verified are under `permissions` in `adapters/claude.json`. These rules match only the start; what really stops things is the guard hook. Pushes under a grant run inside `agf safe-remote` and do not conflict with these rules ("Temporary grants" in the [delivery guide](delivery.md)).

For choosing MCP servers see the [tools guide](../tools.md) (Chinese); there is no separate Python list or untested cross-host settings generator. Commit reasons are written following the [writing guide](../writing.md) (Chinese) and the target project's conventions; plain text concatenation no longer needs `git intent`. So v0.2 removed `integration mcp` and `git intent`; other helpers are used where they actually help.
