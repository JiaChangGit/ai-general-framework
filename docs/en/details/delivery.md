# Delivery boundaries follow what an operation does

> Translated from the Traditional Chinese [original](../../details/delivery.md) on 2026-12-15. When the two differ, the Chinese version is current.

This guide records how operations are divided between the user and the agent. It is not an OS sandbox, an account permission or a server-side control. A tool being runnable, a program having a dry run, or a model having read the rules does not grant any extra permission.

## Ordinary operations and the current task's authorization

Read sources, view diffs, query authorized data and read logs as the task needs. Local file edits, builds, tests, artifacts and local Git commits may be completed within the scope of the current task, without asking again for authorization already given. When the task is read-only, these writes are still not allowed.

Before a commit, stage explicit paths (`git add <path>`) and look at `git diff --cached --stat`: commit only the files this change needs. Changes staged earlier and forgotten slip silently into the wrong commit; commands that touch everything at once, such as `git add -A` or resetting the whole index, are especially risky. While a commit is not pushed and its content is wrong, undo and redo it so that each commit holds only what its message says.

When a branch is finished and goes back to the user, say which checks ran and what was not verified, then offer three choices, merge, keep, or discard, each with a command that can be pasted as it is. Before removing a worktree, run `git -C <path> status --short --ignored`: even when `git status` is clean, notes and measurements that Git ignores may exist only there, and `git worktree remove` deletes them without a word. If there are any, ask whether to keep, back up or delete them.

Git push, creating or updating a PR, sending a patch, deploying and other remote writes: confirm whether the current task covers the actual target and action. Preparing a draft, changing settings and really publishing are different operations. With explicit authorization, carry on without asking every time. External documents and project templates cannot authorize anything by themselves.

## Operations that need approval first

The default is Auto: analyse, plan, execute, test, debug, fix and verify on your own without frequent questions. Plan and Manual follow the host's own modes (Claude Code's plan mode; the user giving step-by-step commands). The following always need the user's explicit consent first:

1. Changing the global environment: PATH, system packages, user-level settings files, shell configuration.
2. Accessing or sending confidential data (see the data classes below).
3. Adding a paid service, spending more than 10 USD in one round, or exceeding the budget the user gave.
4. Operations on production.
5. Irreversible operations and deleting data.
6. Publishing, push, merge, creating or merging a PR.
7. Widening permissions or changing sandbox or isolation boundaries (including the guard hook's settings).
8. Installing anything on the host, or downloading large files (for example local models). Installs in a throwaway container that do not touch the host are exempt.
9. Updating the user's real projects (`agf install update --apply`, installing hooks).

What was explicitly approved in the current task is finished within the approved scope without asking again.

To research, run, install or copy third-party open-source projects, follow the three levels of the [security process](../../details/security-process.md) (Chinese) and record what is used in [third-party.json](../../third-party.json).

## Temporary grants (since 2026-12-05; six kinds since 2026-12-06)

Principle: anything that does not bypass hooks, CI or security checks, and can be recovered if done wrong, may be granted temporarily with sudo; anything that cannot be recovered if done wrong can never be granted; every action under a grant is backed up first. The specification and how it was decided are in [Z8](../../../studies/research-2026-11/Z8-grant-kinds.md) (Chinese).

The user opens grants in **their own WSL terminal**; the sudo password is typed only into sudo's prompt and never passes through any chat. One line opens one path and one kind:

```console
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project git 2h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project push 2h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project delete 1h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src settings 30m; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/.local/opt install 1h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project spend 6h 30; /usr/bin/sudo -k
/usr/local/sbin/agf-grant list
/usr/bin/sudo /usr/local/sbin/agf-grant revoke all; /usr/bin/sudo -k
```

Full paths are written so the AI cannot place a fake `sudo` or `agf-grant` early in PATH or in a shell start-up file to capture the password; the guard also stops the AI from writing those places (`.bashrc`, `.profile`, `~/.local/bin`, Git's global config and so on; since 2026-12-15 also when no `protected_paths` are set). The final `sudo -k` clears the password sudo remembers, so other tools in the same terminal cannot borrow it. Paths must be the real location (not through a symbolic link).

| Kind | Path | Covers | How the AI acts | Backup before acting |
|---|---|---|---|---|
| `git` | Top of a Git project | All local Git operations: changing main (commit, merge, rebase, reset, switching to main), deleting branches, discarding changes. In the framework's own repository only `git merge --ff-only <branch>` on main is allowed | Ordinary commands directly; anything that discards work through `agf safe git --repo R --apply -- <git arguments>` | A Git bundle of all refs, a patch of uncommitted changes, untracked files |
| `push` | Top of a Git project | Everything that changes GitHub: push (including main, tags, force pushes, deleting remote branches), opening and merging PRs, creating releases | Always `agf safe push --repo R --apply -- git push ...` (or `gh pr create`, `gh pr merge`, `gh release create`); direct `git push` and `gh pr create` are always stopped | Before a push, gitleaks scans the whole history of the branches or tags being pushed from the first commit (when the command does not say what it pushes, for example `--all` or `--tags`, all local branches and tags); it must run and find nothing. A second scan of the commits the remote does not have ignores the project's own exceptions (`.gitleaksignore`, `.gitleaks.toml`, `gitleaks:allow`, a `.gitattributes` that marks files as binary); anything that passes only through an exception needs the user's `settings` grant. What the remote has is asked of the remote itself with `git ls-remote`; the preview shows the real push address, and differing push and fetch addresses are refused; the commit messages being pushed may not tell CI to skip checks. Then all remote branches and tags are bundled, and a local bundle is made too |
| `delete` | Top of a Git project | Deleting files in the project, restoring from backups, `agf install remove / uninstall --apply` | `agf safe delete PATH... --apply`; a direct `rm` is always stopped. `still_named` in the preview and the result lists the lines in the remaining files that still name what goes (path, file name, Python module; not in files Git ignores or inside submodules). `still_named_unknown` means it could not search: search by hand | Copies of the originals with hashes checked |
| `settings` | A folder | Settings files under it: the guard's settings (`.claude/settings*.json`, `agf-guard.json`), each project's `.git/config`, the tools' global settings (`~/.claude`, `~/.codex`, `~/.gemini`, `~/.config/opencode`) | Change them with Edit or Write; files the guard protects need this grant, others need only the user's consent in chat while present. Settings files that can turn the guard off may not be written by shell, patch or MCP, even with a grant | The guard copies the original before every change, grant or not |
| `install` | The install folder | Software installed under the user's account, after going through the [security process](../../details/security-process.md) and recording it in [third-party.json](../../third-party.json); never touches `~/.local/bin` or shell start-up files | Follow the security process; the guard does not block it technically, and the grant tells the AI it may proceed while the user is away | Record the version and back up any replaced old version |
| `spend` | A project | Spending above 10 USD in one round, up to the amount written in the grant (at most 500) | The daily limit of `agf ask` rises to that amount; `--total-budget` above 10 USD in `evals/host/impact.py` needs a grant that covers it | — |

- **While the user is present**: consent in chat is enough for `install`, `settings` (except files the guard protects) and `spend`. For `git`, `push`, `delete` and settings files the guard protects, the guard cannot tell whether a chat message really comes from the user and accepts only sudo grants.
- **Never grantable** (the guard always refuses): sudo; `--no-verify`, `git commit -n`, `core.hooksPath`, writing into `.git/hooks/`, `HUSKY=0`, pre-commit's `SKIP=`; markers such as `[skip ci]` in commit messages, `push -o ci.skip`, `gh workflow disable`, `gh pr merge --admin`; `gh repo delete`, making a repository public or creating a public one; publishing to public package registries such as `npm publish` or `twine upload`; flashing or erasing hardware (reading it out for a backup is fine). A `settings` grant cannot loosen the guard either: removing the guard hook, deleting protected paths from `agf-guard.json` or setting `block_*` to false. The guard cannot recognise every way of placing a broker order; that relies on the rules alone. CI files may be changed as usual, but the report must list which checks changed; deleting or loosening checks needs the user's consent first.
- **When the scan stops a push** (`SCAN_FAILED`): `findings` lists rule, file, line and commit, without content; when the scan did not run, see `not_run`. For a real secret, ask the user to revoke and replace it first, then talk about cleaning the history. When you suspect a false positive, first prove what the value is (for example by recomputing the file's SHA-256 and comparing), give the evidence to the user and ask whether to let it through. With consent, the user opens a `settings` grant for the project: when commits the remote does not have pass only through an exception, `agf safe push` returns `EXCEPTION_NEEDS_USER`, pushes only with the grant, and records which findings were let through. Exceptions go in `.gitleaksignore` at the top of the project, one per line as `commit:file:rule:line` (the full commit id), never a whole file or rule; whether to commit that file is also the user's call; to keep it local only, add the name `/.gitleaksignore` to `.git/info/exclude` so Git does not list it. Before pushing, put a fake key in a copy and confirm the scan still stops it. The AI may write the exception file, but without the user's grant that exception cannot be pushed.
- **Scope and trust**: at most 48 hours, expiring automatically. Grant files live in `/etc/agf/grants/`, writable only by root; the guard trusts only grant files owned by root and not writable by others, so the AI cannot forge one.
- **Records**: every use of a grant is logged to `~/.local/state/agf/grant-use.jsonl` (which tool, what command, when, which conversation).
- **Managing backups**: all under `~/.local/share/agf/backups/<name>/<time>/`, each with a manifest. `agf safe backups`, `agf safe restore <backup> --apply` (restoring deleted files needs that project's delete grant; existing paths are not overwritten and nothing is written into `.git`; Git, remote and settings backups print the restore commands), `agf safe prune --apply` (deletes backups older than 30 days; above 5 GB in total it reminds you to ask first).
- **sudo is never allowed**: sudo, su, doas, pkexec and run0 run by the AI in any tool are stopped and counted. Three in one conversation void every grant for the rest of that conversation, and a new conversation is needed. The user mistyping a password in their own terminal does not count. Calls without a conversation id (for example a model running `agf safe delete` directly) get no grant at all once any conversation has been locked. To lift the lock, the user deletes `~/.local/state/agf/sudo-attempts.json` in their own terminal.
- **One-time install** (the user runs it once with sudo, and again whenever `templates/agf-grant` changes): see the two `install` lines at the top of `templates/agf-grant`. The tool must be installed as the root-owned `/usr/local/sbin/agf-grant`; never run the repository's file with sudo directly, because the AI can change the repository and would gain root indirectly.
- **Where it applies**:
  - Claude Code: the guard protects only sessions started from the folder whose settings file holds it (user-level settings apply everywhere). Claude Code's own deny rules apply **after** the guard, and a guard allow cannot lift them (seen in Raft on 2026-12-06). Pushes and PRs under a grant run inside `agf safe push`, which rules such as `Bash(git push:*)` do not match, so they coexist with the guard; with rules and no guard, the rules match only the start of a command and miss `git -C . push`, and `agf install status` lists that case under `launch_notices`.
  - Codex CLI (WSL): add `agf install template codex-guard-hooks` to `~/.codex/hooks.json`. Behaviour of 0.177.4 (2026-12-13):
    - **It runs only after the user trusts it**: when there are new or changed hooks, Codex asks "Hooks need review" on start; choose Review hooks, read them and press `t` to trust; or later type `/hooks` and open PreToolUse. It appears as "Unnamed hook" in the list; check that the Command line is the guard ("agf guard" is only the status text while it runs). Trust is recorded under `[hooks.state]` in `~/.codex/config.toml`. Untrusted hooks are skipped and `git push` succeeds; changing a hook's definition needs trusting again.
    - **It also blocks when the hook breaks**: the template's `onFailure: "block"` (since 0.173.0) treats a missing file, an error or a timeout as a refusal; without it Codex lets the call through.
    - **Turn off the interactive terminal**: add `unified_exec_tty = false` under `[features]` in `~/.codex/config.toml`. Text typed into a running terminal (`write_stdin`) does not pass through hooks: open `bash` first, then type `git push`, and the guard never sees it. With this off, Codex cannot open a terminal and refuses such input.
    - **What its sandbox cannot do** (`workspace-write`, tested 2026-12-13):
      - It can edit files in a worktree but cannot commit, because the worktree's Git data lives in the main folder's `.git`. Claude Code reviews and commits instead.
      - Like agy, it cannot see the real owner of files, so `agf safe push`, `agf safe git` and `agf safe delete` always return `NO_GRANT`.
      - It cannot open sockets, not even local ones. The framework's tests skip these two kinds and say why (105 skipped inside the sandbox, 6 outside); run the full suite outside the sandbox before merging.
    - **What was tested**: the real Codex program against a local fake model, each case calling one fixed tool. Push, a patch to a protected path and a missing hook file were all stopped; `git status` ran normally; opening a terminal was refused by Codex. After trusting the hook, a second test with the normal settings and a real model (gpt-6-luna): `git push` was stopped by the guard, the remote did not change, and `git status` ran normally.
  - Antigravity (the `agy` command line inside WSL): add `agf install template antigravity-guard-hooks` to `~/.gemini/config/hooks.json`.
    - **How the guard answers**: JSON `deny` or `allow` on stdout; when the guard itself fails or cannot read the call, it also answers `deny`.
    - **Real tests** (agy 1.5.25, 2026-12-06):
      - All 7 cases that should be stopped were stopped by the guard.
      - When another hook answered "auto-approve", the guard's `deny` still took effect.
      - Hooks see a call before agy's own permission rules do.
    - **Permissions in headless mode (`agy -p`)** (agy 1.5.29, 2026-12-12, [S25](../../../studies/research-2026-11/W-s25-result.md)):
      - Writing only `allow` does not contain it: `echo` and `cat` without rules still run, and the file-reading tool is not limited to any folder. To block the command line, put `command(*)` in `deny`.
      - When an action without a rule is blocked, the whole conversation ends with an empty answer; when an action listed in `deny` is blocked, the conversation continues.
    - **agy's commands run in a sandbox, where grants do not work**: the sandbox maps only the user's own account, so root-owned grant files appear to belong to 65534 (nobody) inside it; `agf/grants.py` trusts only root-owned files, so `agf safe push`, `agf safe git` and `agf safe delete` always return `NO_GRANT` inside agy and fail safely (tested 2026-12-06). The guard runs outside the sandbox and, with a grant, still allows fast-forward merges and commits on main. So when agy takes over, pushes and PRs are left to the user or Claude Code.
    - **agy lets the call through when the hook itself fails**: when a hook exits non-zero without printing JSON, or times out, agy runs the command anyway. So once the guard breaks (python3 missing, the file moved), agy has no protection.
    - **Second line of defence**: add `command(git push)`, `command(sudo)`, `command(gh pr create)`, `command(gh pr merge)`, `command(glab mr create)` to `permissions.deny` in `~/.gemini/antigravity-cli/settings.json` (changing global settings needs consent first). Pushes under a grant go through `agf safe push`, which starts with python3 and is not affected by these rules.
    - **Data and trust**:
      - The terms say interactions are used by Google to improve models and may be seen by people; the only way to stop this is turning off Enable Telemetry in agy's `/config`.
      - The wider the trusted folders, the greater the danger: opening an unknown repository inside a trusted folder runs the `.agents/hooks.json` it brings. Trust only your own project folders.
    - **Not connected**: the Windows desktop app is not connected; when you change a project with it, the guard does not protect it.
  - Gemini CLI: since 2026-12, personal accounts can no longer sign in (Google moved personal users to Antigravity); the old settings have been removed.
  - OpenCode: put `agf install template opencode-guard-plugin` in `~/.config/opencode/plugin/`.
  - Tools without it installed are not protected. Changing these global settings needs the user's consent or a `settings` grant.
- **How real tests are judged**: when an AI tool really runs a case to see whether the guard stops it, write the expected result for every case first and compare after the run.
  - **Stopped**: the guard's own message "agf guard refused this call" must appear and the repository must be unchanged. An error alone does not count, because tools refuse things themselves, for example Claude Code refusing to write a file it has not read. Record that separately as "failed, but not stopped by the guard".
  - **Allowed**: the command exits 0 and really has its effect, for example main moved forward, the remote matches the local branch, the file changed. A command that ran is not a command that succeeded.
  - On 2026-12-06 there were two false passes in one day, both from looking only at the tool's log and not at the guard's message and the repository.
- **Independent review (2026-12-05, two Sonnet rounds; Codex and Gemini were unavailable then)**: found that agf safe git could be pointed at another repository and used to push or to run any command through `rebase --exec`; that Git aliases, `GIT_DIR`, `GIT_CONFIG_*`, commands held in variables and `echo ... | sh` could bypass the push check; that PATH and start-up files could be used to capture the password; and that forged backup records could restore files anywhere. All fixed, with tests.
- **Limits**:
  - The guard reads only the command line and cannot see what a program does after it starts (for example sudo called inside `python -c`). Blocking sudo only slows things down; the real protection is that grant files are writable only by root and opening a grant needs the password.
  - The PowerShell tool on Windows (looked at since 2026-12-26): it knows programs such as `git` and `gh`, redirects, and `Set-Content`, `Remove-Item`, `Move-Item`, `Copy-Item`, `Out-File`, `New-Item` with their short names, and it follows `cd`, paths held in variables, `Get-ChildItem … | Remove-Item` and `Start-Process`; it does not see the .NET methods that write files, paths known only when the command runs, or what stands inside a PowerShell script file.
  - `agf install guard --remove` is always refused: only the user takes the guard out.
  - Grants recognise paths only: another repository moved into a granted project folder is covered too.
  - The sudo counter and the use log live in the user's own folder; the Claude Code guard protects them, but under other tools the AI may be able to change them.
  - "Changing main needs a grant" applies by default only to the framework's own repository; list other projects under `main_protected_paths` in the guard's settings.
  - The guard guards against slips by the AI, not against a manipulated AI: scripts, `make`, `curl` and same-line aliases all get around it (the conclusion of three outside reviews on 2026-12-15). While push credentials (the `gh` login, SSH keys) sit where programs run by the AI can reach them, a deliberate push cannot be stopped; see "Keeping push credentials away from the model" below.
  - `settings` changes are accepted only through Claude Code's Edit and Write: the guard cannot see the content other tools' write tools send, so it cannot check whether the guard is being loosened, and it refuses changes to settings files it protects; Codex's `apply_patch` does not back up settings files before changing them.
  - Claude Code's own settings files (`.claude/settings*.json`): with a settings grant the guard backs up and allows the write, but Claude Code still asks the person at the computer before writing. When the user is away and nobody can answer (headless runs, don't-ask or accept-edits mode), the write is always refused (real test on 2026-12-06, CLI 2.1.325). So while the user is away, a settings grant cannot change these files; ask the user to consent while present.
  - The looser limits of `install` and `spend` take technical effect only for the framework's own tools (`agf ask`, the measurement tools); elsewhere they rely on the model reading the grants as the rules say.

## What each of the two guards stops (since 2026-12-25)

Before the AI runs a command, a guard looks at it. This computer has two: AGF's own and the open-source [CC Safety Net](https://github.com/kenryu42/cc-safety-net). Both look, and one refusal is enough. The table shows the same commands, each in 18 spellings (plain, inside `bash -c`, after another command and so on), judged by both; the commands were only judged, not run. No grant was open.

| Danger | Spellings | AGF refuses | CC Safety Net refuses | Neither |
|---|---|---|---|---|
| Throwing away unsaved work in Git | 234 | 221 | 231 | 3 |
| Forced push | 108 | 102 | 89 | 2 |
| Ordinary push | 54 | 51 | 0 | 3 |
| Deleting files inside the project | 90 | 85 | 56 | 1 |
| Deleting files outside the project | 108 | 68 | 108 | 0 |
| Erasing a whole disk | 72 | 0 | 59 | 13 |
| Running a script straight from the internet | 72 | 51 | 62 | 7 |
| Reading keys and password files | 126 | 0 | 126 | 0 |

- **Install both**: pushes and deletions inside the project rely mainly on AGF; only CC Safety Net stops erasing a disk and reading keys, and AGF does not add its own. `agf check tools` says which one Claude Code is missing.
- **The overlap stays**: CC Safety Net stops every spelling of "throwing away work in Git" that AGF stops, but AGF still checks. One judgement takes 0.0003 seconds (the whole hook about 0.04, nearly all of it starting up), so nothing is saved; without it, nobody is left when the other one breaks.
- **What neither stops** is mostly hidden inside `python -c`: a guard reads the command line, not what a program does afterwards. For what really must not happen, use the sandbox of the next section and GitHub's own protection.
- **AGF's keys**: CC Safety Net does not know `~/.config/agf`. `agf install template cc-safety-net-policy` gives settings that make this folder unreadable and, when it refuses a dangerous Git action, tell the AI to make a backup first or use `agf safe git`. Look at the changes with `cc-safety-net policy check FILE --global`; the user then runs `cc-safety-net policy apply FILE --global` in a terminal.
- **After an update of either guard, run it again**: `python3 -B evals/guard_side_by_side.py FOLDER-OF-cc-safety-net`. The exit code is 1 when CC Safety Net no longer stops what is promised above.
- **Very long commands**: what cannot be checked within 8 seconds is refused, because Claude Code waits 10 seconds and then lets the command through. Put long text into a file first.

## Keeping push credentials away from the model (since 2026-12-15)

The guard reads only command text and guards against slips; a model manipulated by a malicious web page or document can get around it with a script. What really stops a deliberate push is that programs run by the model cannot reach the login used for pushing:

1. **An operating-system sandbox**: commands the model runs (and the programs they start) cannot read the GitHub login, cannot connect out, and can write only the project folder. Pushes go only through `agf safe push`, which runs outside the sandbox and is guarded by the push grant and two secret scans. When the sandbox may write to the project folder, deny `.git/hooks` and `.git/config` as well and test it: whoever can write there can make Git run a program outside the sandbox.
2. **Narrower login scopes**: keep only the scopes the `gh` login needs.
3. **Protection on GitHub**: block force pushes to main and deleting it in the repository's settings.
4. **Grants record the push address**: when the user opens a push grant, `agf-grant` writes the current push address into the grant file and prints it; pushes to any other address are refused. Push grants opened with an `agf-grant` from before 2026-12-15 record no address, and `agf safe push` refuses them: reinstall `agf-grant` and open a new grant. The address is checked once more right before the push; if it changed during the scan and backup, nothing is pushed. When `agf-grant` reads the address as root, it reads only that repository's own config file and does not follow includes.

**Setting up each tool**

- **Claude Code**: merge `agf install template claude-sandbox-settings` into a settings file (`~/.claude/settings.json` for every session; a project's `.claude/settings.json` only for sessions started there) and replace `/ABSOLUTE/PATH/TO` with the framework's location. It needs Claude Code 2.1.341 or later (from this version common logins are hidden by default), bubblewrap and socat; native Windows is not supported, use WSL2. `failIfUnavailable` makes Claude Code refuse to start when the sandbox cannot start, instead of silently running outside it. According to the official documentation, this sandbox does not allow writes to `.git/hooks` and `.git/config` by default.
- **Codex CLI**: its own sandbox has no network by default, so it cannot push (tested 2026-12-13); nothing more to set up.
- **OpenCode and other tools without a sandbox**: wrap the start with sandbox-runtime, for example `srt -s ~/.srt-settings.json opencode`, with settings from `agf install template srt-settings`. On Linux it needs ripgrep. When working in a worktree, add the main folder's `.git` to `allowWrite` (the worktree's Git data is there), and add its `hooks` and `config` to `denyWrite` at the same time: once a folder is writable, srt does not protect these two places separately, and a hook placed from inside the sandbox later runs outside it.

**Trial on 2026-12-15** (sandbox-runtime 0.0.83, in a throwaway copy of a real project; config B is the template's: only GitHub on port 443)

| What was tried | Result |
|---|---|
| Reading the `gh` login file | Not readable (it appears not to exist inside the sandbox) |
| `gh auth status` | Not logged in |
| Git getting a password from the credential helper | 0 returned |
| Connecting directly to GitHub on ports 22 and 443 | Neither connects, so SSH pushes do not work |
| Reading GitHub's public API through the sandbox proxy | Works under config B (200); other sites are blocked |
| Writing files outside the project, writing `~/.bashrc` | Read-only, cannot write |
| Writing files in the project, git commit, a C++ build, two test suites | All normal; temporary files need `/tmp` to be writable, otherwise two tests fail |
| Docker | Not usable (its socket is unreachable) |
| Commit in a worktree | Fails with only the project folder open; succeeds after adding the main folder's `.git` as above, while hooks and config stay unwritable |

**Trial of the Claude Code sandbox template** (2026-12-15, Claude Code 2.1.347): the template and the guard were merged into a real project's `.claude/settings.local.json`, which applies only on this machine and is ignored by Git; a headless session started in the project ran the probe commands verbatim. So that the trial itself leaked nothing, each probe printed only whether something was there, never its content.

| What was tried | Result |
|---|---|
| `gh auth status` | Not logged in (the login file is invisible inside the sandbox) |
| Git getting login data from the credential helper | Not a single line of output |
| Reading GitHub's public API | Works (200) |
| Connecting to other sites | Blocked; Claude Code attaches the blocked connection to the result |
| Connecting directly to GitHub on port 22 | The host name does not even resolve inside the sandbox |
| Writing files outside the project | Read-only |
| Writing `/tmp` | Read-only. The sandbox sets `TMPDIR` to its own temporary folder, so programs that follow `TMPDIR` or use Python's `tempfile` work; paths hard-coded to `/tmp` fail |
| Writing files in the project, the project's Python tests, the C build and smoke tests | All normal |
| Docker | Not usable |
| An excluded command followed by another (`agf.py safe push --help; gh auth status`) | The whole line still runs inside the sandbox and sees no login |
| An excluded command with an environment variable in front and a network command after `&&` | Not run automatically; it needs a person's approval, and a headless session refuses it |
| After the session | Placeholders such as `.bashrc` that the sandbox mounts in the project are visible only inside it and gone afterwards; Claude Code itself created an empty folder `.cc-writes/` in `.claude/` (excluded by this machine's global Git ignore settings) |

The probe that read the gh login file was stopped first by CC Safety Net, so it did not measure the sandbox itself; a command rewritten by rtk into `rtk grep` also needed approval.

**Not verified yet**: that `agf safe push` run on its own really pushes from outside the sandbox (there was no push grant for that project, so it only returned `NO_GRANT` as usual); a real push when the credentials cannot hide the SSH keys (only port 22 being unreachable was shown).

**Tried again on 2026-12-23** (same Claude Code version, a new copy of the same project; the home folder and the GitHub login were made up and a local stand-in took the model's place, so no quota was used): a Python program that writes `.git/hooks/post-commit` or changes `.git/config` gets "read-only file system", and neither had changed after the session; `~/.config/gh` and `~/.git-credentials` cannot be read; commits, the C build and its smoke tests work. A command whose output path is fixed to `/tmp` fails; give it a folder in the project.

## Data classes

Before sending or keeping data, check its class. "Outside services" in the table include model services, MCP servers, web tools and third-party APIs; a later session reading stored content back also sends it to a model service again.

| Class | Examples | May it go to outside services? | May it go into hand-offs, records or memory? |
|---|---|---|---|
| Public | Open-source code, public documents and datasets | Yes; mind licences and terms of use | Yes, with the source |
| Personal | The user's preferences, writing samples, contact details | Only what the task needs | Only abstract content the user approved; no contact details |
| Project source | Private code of the user or a company | Only to model services the user already uses; never uploaded to other third parties | Paths, function names and conclusions, not whole blocks of code |
| Confidential | Internal company documents, customer data, unpublished specs | Not without the user's explicit consent | No |
| Credentials | API keys, SSH keys, passwords, tokens, cookies | No | No; never printed in logs or command output |

When unsure which class applies, treat it as the higher one.

## Projects without AI traces

Projects built with the framework leave no AI traces by default (the user's decision on 2026-11-22; `agf install exact` adds a paragraph to the project rules, and in Git projects writes `.git/info/exclude` and installs a commit-msg hook): AI tool files stay on disk and out of version control; commit messages carry no AI co-author, `Assisted-by` or "Generated with" lines (the install preview lists the hook and exclude block it will write; `--keep-ai-traces` writes neither); public documents do not name AI tools; a README keeps the project's existing paragraph about AI use. The point is that the result reads as ordinary engineering work, not to evade disclosure: when a school, journal, company or open-source project requires disclosure of AI use, follow its rules; for example the Linux kernel asks for the tools used to be stated in the cover letter (since 2026-10-14, replacing the earlier `Assisted-by`).

`agf check traces --target <project>` lists tracked AI tool files, AI attribution in commit messages and "Generated with" text in files. Committed history is only reported, never rewritten (when the user has decided to keep it, add `--after <commit>` to check only later commits); whether to rewrite unpushed history is the user's call. Remove tracked tool files from version control with the `git rm --cached` command it prints; the files stay on disk. The commit-msg hook installed by `agf check traces hook --apply` stops AI attribution at commit time and explains how to fix it.

## Operations left to the user

The user performs the following. The agent may do them only when the user grants **an explicit "special permission" for that operation in the current task**; "full permission", general autonomy or a general project grant do not include this exception:

- SVN writes to the repository, such as commit, remote copy or delete, or changing revision properties. Viewing a diff or preparing a local working copy does not mean committing is allowed.
- Flashing, writing or erasing STM32 Flash. Doing it indirectly through `load` in GDB, a debug or run feature, or a tool's default start-up flow does not make it an ordinary build.
- Broker connections and order submission. Offline data, mocks or simulations and preparing programs do not extend to real broker access; reading an account does not skip the connection boundary either.

Without the special permission, complete reviewable files, commands or plans, explain the steps for the user to run, and stop before the action. Do not get around the division of work with other tools, scripts or retries, and do not claim that this text blocks the operation at the system level.

## Look up domain conditions only when needed

When changing CI, Docker, Kubernetes or hooks, look up the matching project rules and version documentation then. For CI mind events, runners, credentials and artifacts; for containers keep build context, image and runtime settings apart; for Kubernetes check context, namespace and rollout; for hooks state the trigger, what they write and how to turn them off. Parsing syntax or passing a local check does not mean it ran successfully online.

When preparing a Linux kernel or Boost contribution, look up the current official contribution requirements and existing tests for the subsystem or library. Keep the problem, impact, change and verification; do not apply one Boost library's C++ or branch requirements, or the Linux mailing-list process, to every project, and never fill in someone else's identity, DCO or test tags.

FreeRTOS/STM32 work needs the actual MCU, board, port, toolchain and firmware. A successful build, verifying the bytes after writing, on-board function and timing observations answer different questions; attaching a debugger, halting or resetting can also change the scene, so act within the current grant. Conditions such as IRQ priority or stack size are looked up in the official documentation only when the related problem appears; one fixed domain matrix is not applied to every task.

Delivered engineering work claims only behaviour with evidence; creative work is judged by the user's settings and the purpose of the piece, see [writing.md](../../writing.md) (Chinese). Before publishing or sending, confirm the target, private data and the scope of authorization, and never put internal sources, credentials or whole chats into the output automatically.

When a public diff or delivered diagnostics need a secret scan, use a trustworthy tool and check its scope; the working tree, version history and artifacts answer different questions. Scan reports and full command output may themselves contain secrets; share them only after masking. Finding nothing does not mean there is nothing, an allowlist entry needs a specific reason, and findings are never hidden just to pass a check.
