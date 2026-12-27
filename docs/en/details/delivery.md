# Permission and guard details

[繁體中文](../../details/delivery.md) · English

What the AI asks you first is on [this page](../delivery.md). Here is how to open a permission, what the guard stops, and what to do when a push is stopped. How each point was tried is in the [record](../../../studies/records/permissions-and-guard-2026-12.md) (in Chinese).

## Opening a permission

You are leaving and want the AI to carry on: open a permission first. Paste these in **your own terminal**. One line covers one folder and one kind of action:

```console
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project git 2h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project push 2h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project delete 1h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src settings 30m; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/.local/opt install 1h; /usr/bin/sudo -k
/usr/bin/sudo /usr/local/sbin/agf-grant add ~/src/my-project spend 6h 30; /usr/bin/sudo -k
```

The `30` in the last line means at most 30 US dollars. To see the open permissions, and to take all of them back:

```console
/usr/local/sbin/agf-grant list
/usr/bin/sudo /usr/local/sbin/agf-grant revoke all; /usr/bin/sudo -k
```

- Type the full paths as they are. An AI could place a false program with the same name somewhere else to get your password.
- `sudo -k` at the end makes the computer forget the password, so no other program can use it.
- 48 hours at most, then it ends by itself. Only the administrator can write the permission file, so the AI cannot forge one.
- `agf-grant` has to be installed once; the command is at the top of `templates/agf-grant`.

### When a tool has a serious hole

When `agf check alerts` says that a tool has a serious hole and names a repaired version, the AI may update it without asking first. The tool has to be listed in [third-party.json](../../third-party.json) and lie in your home folder without needing an administrator, and only the same tool in the named version is taken. The order: read the notice; compare the publisher's signature or SHA-256 and scan with `agf safe scan`, and stop when one of them fails; keep the old version and its settings beside the new one; start the new one once; tell you at once what changed, why and how to go back, and record it with `agf start step`.

A poisoned release is stopped first, only a version that has been out for 7 days replaces it, and every key it could read counts as stolen. Ordinary updates, new tools and anything that needs an administrator are asked about as before. Another tool in its place needs more than 1,000 stars, upkeep within six months, a usable licence, a clean scan and the official source; otherwise the AI asks.

### Who can say yes

While you are at the computer, saying yes in the conversation is enough for installing, spending and ordinary settings. Changing main, pushing, deleting files and the guard's own settings always need a permission, because the guard cannot tell whether it is you in the conversation.

## What the AI does with a permission

| Kind | Command | Backed up first |
|---|---|---|
| `git` | `agf safe git --repo R --apply -- <git arguments>` when something could be lost, otherwise as usual | All branches, uncommitted changes, untracked files |
| `push` | `agf safe push --repo R --apply -- git push ...`, also for pull requests and releases | All branches on both sides. It scans for secrets first |
| `delete` | `agf safe delete PATH... --apply`. It also lists files that still mention what was deleted | The files |
| `settings` | Edit or Write, never the shell | The guard copies the file every time |
| `install` | The [order of checks](../../details/security-process.md) (in Chinese), then a line in [third-party.json](../../third-party.json) | The version that is replaced |
| `spend` | The daily limit of `agf ask` rises to the amount in the permission | Nothing |

Backups are in `~/.local/share/agf/backups/`. `agf safe backups` lists them, `agf safe restore <backup> --apply` puts one back, and `agf safe prune --apply` deletes those older than 30 days. Every use of a permission is noted in `~/.local/state/agf/grant-use.jsonl`.

A push permission remembers the address of that moment. A push to any other address is refused.

## Never allowed, even with a permission

- Running as administrator. Every attempt is stopped and counted; after three in one conversation all permissions end, and you need a new conversation.
- Skipping checks, such as `--no-verify`, `[skip ci]` or switching off a workflow.
- Deleting a whole repository, making it public, publishing to npm or PyPI.
- Flashing or erasing hardware.
- Removing the guard or loosening it.

The guard does not recognise every way of sending an order to a broker; for that there is only the rule. CI settings may be changed, but the AI tells you which checks it changed, and asks before removing or loosening one.

## When the scan stops a push

With `SCAN_FAILED`, `findings` lists the file, the line and the commit. It does not print the content.

1. If it is a real password or key, replace it with a new one first. Then talk about cleaning the history.
2. If it looks like a false alarm, the AI first proves what the value is, for example by computing the checksum of a file again. It shows you the evidence and then asks whether to let it pass.
3. If you agree, one line `commit:file:rule:line` goes into `.gitleaksignore` at the top of the project. Only that one finding passes, never a whole file or rule.
4. You open a `settings` permission for this project, and the AI pushes again. Without it the answer is `EXCEPTION_NEEDS_USER`.
5. Before the push, put a false key into a copy and see that the scan still stops it.

## What each of the two guards stops

Besides AGF's guard, installing the open-source [CC Safety Net](https://github.com/kenryu42/cc-safety-net) is recommended. Both look at every command, and it runs only if neither says no.

| Danger | Who stops it |
|---|---|
| An ordinary push | Only AGF |
| A forced push, throwing away unsaved work | Both stop most of it |
| Deleting files in the project | Mainly AGF |
| Deleting files outside the project | CC Safety Net all of it, AGF about 60% |
| Running a script straight from the internet | Both stop most of it |
| Erasing a disk, reading passwords and keys | Only CC Safety Net |

This comes from giving both of them 864 spellings on 2026-12-25; the numbers are in the [record](../../../studies/records/permissions-and-guard-2026-12.md) (in Chinese). After updating either guard, compare again with `python3 -B evals/guard_side_by_side.py FOLDER_OF_CC_SAFETY_NET`.

CC Safety Net does not know the folder where AGF keeps its keys. `agf install template cc-safety-net-policy` prints a setting that adds it to the folders nobody may read. You apply it in your terminal.

## What the guard cannot stop

- **What a program does after it starts.** The guard sees only the text of a command. If the AI writes a script and the script pushes, the guard does not see it.
- **Tools that are not connected.** Codex and Antigravity in their Windows desktop versions are not.
- **Folders you did not list.** "Changing main needs a permission" covers only AGF itself; add other projects to `main_protected_paths` in the settings.

Each tool also has its own points:

| Tool | What to know |
|---|---|
| Claude Code | Its own deny rules come after the guard, so the guard cannot lift them. It also asks the person at the computer before changing `.claude/settings.json`, so that cannot be done while you are away |
| Codex | The hook runs only after you trusted it with `t`, and again after every change. Add `unified_exec_tty = false` under `[features]` in `~/.codex/config.toml`; otherwise it can open a terminal and type there, which the guard does not see |
| Antigravity's `agy` | When the guard itself is broken, it runs commands as usual. Add entries such as `command(git push)` to `permissions.deny` in its settings as a second line of defence |
| The sandboxes of Codex and `agy` | Permissions are not visible inside, so all `agf safe` commands answer `NO_GRANT`. Leave pushing to yourself or Claude Code |
| PowerShell on Windows | It understands the usual commands for writing and deleting files, not .NET calls or what is inside a `.ps1` file |

To be sure that the guard stopped something, look for "agf guard refused this call" and check that the project did not change. An error alone does not count, because the AI tools refuse things too.

## If the AI must really not be able to push

The guard prevents slips. It does not stop an AI that a harmful web page has taken over. For that, programs run by the AI must not be able to reach your GitHub login:

1. **A sandbox.** The operating system closes off an area; programs inside cannot read the login file or connect elsewhere. Pushes go through `agf safe push`, which runs outside.
2. **As few rights as possible for the `gh` login.**
3. **Protection of main on GitHub**, against forced pushes and deletion.

| Tool | How to turn on the sandbox |
|---|---|
| Claude Code | Merge what `agf install template claude-sandbox-settings` prints into its settings. It needs bubblewrap and socat; on Windows, use WSL2 |
| Codex | Its own sandbox has no network by default; nothing to do |
| OpenCode | Start it inside sandbox-runtime: `srt -s ~/.srt-settings.json opencode`, with the settings from `agf install template srt-settings` |

Tried on a real project on 2026-12-15 and 12-23: the login file could not be read, a direct push to GitHub did not get through, `.git/hooks` could not be written, and building and testing worked. Docker and programs that insist on `/tmp` do not work inside. Tried again on WSL with made-up files on 2026-12-27: writing outside, reaching the web, using Docker and starting a Windows program from Linux all failed. **Every file that `denyRead` does not name can be read**: the template names the usual logins and the Windows user folder, so add any others you have. When the project itself lies in the Windows user folder, Claude Code cannot read it either: put `"allowRead": ["."]` under `sandbox.filesystem` in the project's own `.claude/settings.json` (in your personal settings `.` means `~/.claude`, so it does nothing there); the `srt` template has it. Settings made from an older template do not change by themselves; print it again.

## Only you do these

Unless you name the action and give a special permission for it, the AI prepares everything up to the step before. "You may do everything" does not include these:

- Writing to an SVN repository.
- Flashing or erasing devices such as an STM32, also when it happens through a debugger.
- Connecting to a broker or sending an order.

## No traces of the AI

In a Git project with AGF, files of AI tools normally stay out of the versions, and commit messages cannot carry an AI signature. `agf check traces --target <project>` lists what is already in there. It does not change your history.

If a school, a company, a journal or an open-source project wants to know that AI was used, follow their rule. For the Linux kernel it goes into the cover letter.
