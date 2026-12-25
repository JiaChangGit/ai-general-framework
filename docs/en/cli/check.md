# agf check

[Back to the 8 commands](../cli.md) · Chinese original: [check.md](../../cli/check.md)

Check a project, run a command and keep the evidence, traces of AI tools, security news.

```console
python scripts/agf.py check run --cwd . --timeout 10 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py check run --output-dir .agf/runs/queue-01 --max-chars 2000 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py check run --max-output-bytes 1048576 -- python examples/learning/queue_walkthrough.py
python scripts/agf.py check --root . --config templates/quality.framework.json --profile full
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf check bug`

Prove a mistake before and after its repair; without options, list the known ones

`agf check bug -- COMMAND`

| Option | What it does |
|---|---|
| `--says SAYS` | what goes wrong, as the user sees it; the command that shows it follows after -- |
| `--shows SHOWS` | a text that the output holds only when it goes wrong; other failures are then counted apart |
| `--times TIMES` | run it up to this many times, for a mistake that comes only now and then |
| `--timeout TIMEOUT` | seconds for one run; a run that hangs counts as wrong |
| `--limit LIMIT` | seconds for all runs together |
| `--text TEXT` | a sentence that is wrong, instead of a command |
| `--source SOURCE` | with --text: where the correct statement stands; a text file is compared with the quote |
| `--quote QUOTE` | with --text: the passage of the source, word for word |
| `--witness NUMBER` | for a mistake that comes only now and then: a command after -- that shows it every time, registered before the repair |
| `--sign SIGN` | with --witness: a text that it prints only for this mistake |
| `--fixed NUMBER` | run the same command again and record the repair, if it holds |
| `--cause CAUSE` | with --fixed: why it went wrong, in words the user understands |
| `--how HOW` | with --fixed: what showed that this is the cause; with --drop: what showed that it is no mistake |
| `--clue CLUE` | with --fixed: what is newly known, needed after two causes that did not hold |
| `--tests TESTS` | with --fixed: the project's own tests, as one command |
| `--no-tests REASON` | with --fixed: why no other tests can run |
| `--exits CODE` | with --fixed: an exit code that is right too, for a program that ought to refuse |
| `--held NUMBER` | the cause was not found: record the stopgap, not fixed |
| `--drop NUMBER` | it was no mistake of the program, for example the sandbox: withdraw the record, with --how |
| `--stopgap STOPGAP` | with --held: what keeps the program usable meanwhile |
| `--tried TRIED` | with --held: what is ruled out (repeatable) |
| `--root ROOT` | Folder the command and --tests run in (default: the current folder) |
| `-- COMMAND` | after --: the command that goes wrong, or with --witness the check |

### `agf check`

Run the checks the project configured; an empty list does not pass

`agf check --config CONFIG`

| Option | What it does |
|---|---|
| `--root ROOT` | The project folder (default: this folder) |
| `--config CONFIG` | The settings file |
| `--profile {quick,full,periodic}` | periodic runs only checks that list it: slow ones that run rarely and break unnoticed |
| `--report REPORT` | Also write the result to this JSON file, replacing an older one (a receipt); relative to the invoking directory |

### `agf check run`

Run one command and keep its exit code and a bounded output

`agf check run -- COMMAND`

| Option | What it does |
|---|---|
| `--cwd CWD` | The folder to run it in |
| `--timeout TIMEOUT` | Seconds until it is stopped |
| `--max-chars MAX_CHARS` | The most characters to show |
| `--max-output-bytes MAX_OUTPUT_BYTES` | Combined stdout/stderr capture budget; exceeding it stops the command and fails |
| `--encoding ENCODING` | Actual child output encoding; decoding errors are reported |
| `--output-dir OUTPUT_DIR` | New directory for raw stdout/stderr and result JSON; relative to the invoking directory |
| `-- COMMAND` | The command, after -- |

### `agf check alerts`

Security news about the tools in use, with advice to update or go back

`agf check alerts`

| Option | What it does |
|---|---|
| `--target TARGET` | Also check the packages of this project, in a container |
| `--only-target` | With --target: leave the framework's own tools out |
| `--pull` | Fetch the pinned image that reads the lists of packages, when it is missing (network) |

### `agf check traces`

Find files and signatures of AI tools that reached Git

`agf check traces`

| Option | What it does |
|---|---|
| `--target TARGET` | The project folder (default: this folder) |
| `--max-commits MAX_COMMITS` | How many of the newest commits to look at |
| `--after COMMIT` | Settled history: check only the commit messages after COMMIT, an ancestor of HEAD. Tracked files and markers in files are still checked in full |

### `agf check traces hook`

Install the commit-msg hook that refuses AI signatures

`agf check traces hook`

| Option | What it does |
|---|---|
| `--target TARGET` | The project folder (default: this folder) |
| `--apply` | Do it; without this it only shows what would happen |
| `--remove` | Remove the hook this command installed |

### `agf check traces exclude`

Keep the files of AI tools out of Git

`agf check traces exclude`

| Option | What it does |
|---|---|
| `--target TARGET` | The project folder (default: this folder) |
| `--apply` | Do it; without this it only shows what would happen |

### `agf check traces remove`

Take that setting out again

`agf check traces remove`

| Option | What it does |
|---|---|
| `--target TARGET` | The project folder (default: this folder) |
| `--apply` | Do it; without this it only shows what would happen |

### `agf check tools`

Which AI tools and developer tools this computer has

`agf check tools`

| Option | What it does |
|---|---|
| `--host {codex,claude,gemini,opencode,all}` | Which AI tool |
| `--root ROOT` | Optionally inspect a project directory for local .git/.svn/.hg markers |

### `agf check framework`

The framework's own checks that cost nothing

`agf check framework`

| Option | What it does |
|---|---|
| `--root ROOT` | Framework checkout |
| `--scan` | Also run Gitleaks and Zizmor through agf safe scan (Docker) |

### `agf check package`

Structure, links, and whether the documents agree with the code

`agf check package`

| Option | What it does |
|---|---|
| `--root ROOT` | Framework checkout |

<!-- agf commands: end -->

## Details and known pitfalls

### Security news: did something happen to a tool in use

```console
python scripts/agf.py check alerts
python scripts/agf.py check alerts --target ../my-project
```

The first line looks at the third-party tools that AGF itself uses (listed in `docs/third-party.json`) and takes about 4 seconds; the second also looks at the packages of a project, which Google's [osv-scanner](https://github.com/google/osv-scanner) reads from `requirements.txt`, `package-lock.json` and the like in a container.

- **Two sources**: OSV.dev is a public database that marks poisoned releases separately; the notices each project publishes on GitHub are often earlier. On 2026-12-25 a critical hole in LiteLLM 1.111.0, a week old, was only in the second.
- **The result**: `malicious` means that somebody put harmful code into it: stop using it and replace every key it could read; `weakness` is an ordinary hole. `do` says which version to update or go back to, `pinned_in` lists the files and lines to change.
- **How a version is chosen**: the nearest one that no notice names and that has been out for 7 days; a poisoned release is usually found within days, so a brand-new one is not advised. When none is clean, the one with the least left, and what is left. It only advises and never updates by itself.
- **When it looks by itself**: `agf ask` looks up the program of the gateway once a day before using it, sends nothing to a poisoned one and warns about holes; a commercial project also sends nothing when there is a serious hole or no answer. `agf start` says what the last look found, or how long ago it was. In the public repository GitHub looks every morning and e-mails the owner when something is found.
- **What it cannot see**: problems that nobody has published; tools without a fixed version (listed in `not_checked`). When one source does not answer, the result is `INCOMPLETE` with exit code 3, which is not a pass.

### Finding the tools

While setting up, updating or rolling back, keep other programs from changing the same managed files. The tool checks content again before writing, and when it cannot safely roll back it keeps the competing change and reports a snapshot; there is still a race between the check and the file replacement, and this is not a cross-process lock.

### Framework health

```console
python scripts/agf.py check framework
python scripts/agf.py check framework --scan
```

Runs every free, static framework check at once: `agf check package` (structure, links, commands in the documents, skill format, component registry), hook settings (missing timeouts, the same command hooked twice, a hook calling Claude itself and triggering again), CI (top-level `permissions`, whether actions are pinned to full commit SHAs, whether checkout has `persist-credentials: false`), which fields the hand-off format lacks compared with the reference list, duplication between owner preferences and hand-offs, research records not checked for over 120 days, and the date of the last skill-trigger measurement. `--scan` also runs Gitleaks and Zizmor in Docker. Exit code 1 on any BLOCK. Skill triggering, hand-off quality and memory correctness must be measured on a real host, cost money, and do not run here.

### No AI traces

```console
python scripts/agf.py check traces --target ../my-project
python scripts/agf.py check traces exclude --target ../my-project --apply
python scripts/agf.py check traces remove --target ../my-project --apply
```

New setups leave no AI traces by default (the user's decision on 2026-11-22): `agf install exact --apply` adds a line to the project rules ("commits carry no AI attribution, public documents do not name tools, AI tool files stay out of version control") and writes a marked exclude list into the clone's `.git/info/exclude` (CLAUDE.md, AGENTS.md, GEMINI.md, `.claude/`, `.agents/`, `.agf/`, `.ai/` and so on). That file takes effect only locally, is never committed, and does not affect files already tracked. `outside_managed_files` in the `agf install plan` output lists this block and the commit-msg hook, the two writes outside the managed files, and how to turn them off. `--keep-ai-traces` turns the default off; older setups without this field stay as they are, and an update turns it on only with `--exclude-ai-traces`. Rollback removes or keeps the block according to the restored setup. When the target is not the root of a Git work tree (for example it sits inside another repository), the outer repository's files are not touched.

`agf install profile note "one sentence" --layer framework|personal|project` remembers a request or correction from the user; `--work spec-teaching` limits it to one type of work. It only goes into `pending.json` next to the user's settings and is not in force. `agf install profile pending` lists them by layer. After the user has seen the list, `agf install profile accept NUMBER --apply` puts each where its layer keeps it: personal ones in the user's settings (`rules`, or that type of work under `work`), project ones in `project_rules` of `.agf/profile.json`; for the framework it only says what to change or to record with `lessons`. Files are copied to `.bak` first; `agf install profile drop NUMBER --apply` forgets one. `agf install profile show --work spec-teaching` brings in the habits for that type of work; the other types are only named.

`agf check traces` is read-only: it lists tracked AI tool files (with a `git rm --cached` command that removes them from version control but keeps the files), AI co-authors in commit messages, `Assisted-by` / `Generated-by` trailers or "Generated with" text, the same text inside files, and whether the exclude block and commit-msg hook exist. Traces found, or a missing exclude block, both exit 1. Historic commits are only reported, never rewritten. For old history you decided not to rewrite, use `agf check traces --after <commit>`: only messages after that commit are checked (it must be an ancestor of HEAD), and the output says how many were skipped; tracked files and text inside files are still all checked. A co-author line counts only when the whole name is an AI tool (optionally with a model) or the account belongs to an AI tool; a person's name that contains the same word (for example Jane Claude) does not.

`agf check traces hook --apply` writes a commit-msg hook (a program Git runs before creating a commit): it refuses messages with an AI co-author, `Assisted-by` / `Generated-by` trailers or "Generated with" text (the Linux kernel's `Assisted-by`, required from 2026-01, was dropped on 2026-10-14 in favour of stating the tools used in the cover letter; when another project requires disclosure, follow its rules, and this hook does not apply); people's names still pass, and the error explains how to fix the message. It does not overwrite a project's existing commit-msg hook; when `core.hooksPath` points to a shared or tracked folder, or the hook is a symlink, it writes nothing and reports `CUSTOM_HOOKS_PATH` or `FOREIGN_HOOK`; on a machine without a runnable Python 3 it does not block commits and so checks nothing. Setups without traces install it along with the rest. `--keep-ai-traces` setups and their later updates leave the exclude block and hook alone; only switching from no-traces back to keep removes the two things this mode added. The exclude block is shared between Git worktrees.

### Proving a repair

For wrong behaviour of a program, let AGF see it go wrong before anything is changed, and prove afterwards that it is gone:

```bash
agf check bug --says "the balance became negative" --times 2000 -- ./bank
agf check bug --fixed 1 --cause "between the check and the withdrawal another person can come in" --how "with the lock, the check made for this mistake is silent" --tests "make test"
```

Only `FIXED` allows the word "fixed"; `tell_the_user` holds the three lines to say. A mistake that comes only now and then ends at `NOT_PROVEN`, however often it passes, unless `--witness` registered a command that shows it every time, before the change. How to find one, and what to do about a wrong sentence in a text: [debugging](../../debugging.md) (Chinese).

Records stay on this computer: `.agf/bugs/` for the program, `.ai/bugs/` for people, one page each. When Git tracks them nothing is run, because the commands could come from somebody else. A stored command passes the guard again before every run. Mistakes that are not fixed appear on the hand-off page. An ordinary repair does not need this command; [Debugging](../../debugging.md) (Chinese) says when it is worth it.

When Claude Code, Codex or OpenCode says "fixed", and in that turn neither this command proved it nor `agf check run` passed on the present files, the hook asks once how it is known; Antigravity does not hand its last message to a hook, so there only the text of `agf start step` is checked. This goes by the words, and a claim put differently is missed.

### Arguments are recorded

The results and optional records of `agf check run` include the full command arguments; avoid putting passwords or tokens directly in arguments; the tool does not detect or mask secrets.

### Running and checking

`agf check run` really executes the given program and must be within the current authorization. It takes an argument array and supports `--max-chars`, `--encoding`, timeouts and truncation reports; `.cmd/.bat` need dedicated wiring. In quality JSON, `{python}` becomes the current interpreter; an empty check list cannot pass.

When output is truncated, `stdout` / `stderr` hold only the beginning. When the command fails or times out, `stdout_tail` / `stderr_tail` additionally hold the last part (at most 4,000 characters and no more than `--max-chars`), because error messages are usually at the end. `check` does the same. When the command passes or the output was not truncated, these two fields are absent.

`--max-chars` limits only the returned text. To limit the raw output, use `--max-output-bytes N`, which caps the bytes kept from stdout and stderr combined; a single check in quality JSON can also set `max_output_bytes`. Exceeding it stops the command and returns FAIL with `exit_code: 125` in the result, and the CLI itself exits 1; a timeout is still 124. Exactly reaching the limit and finishing completely can pass. `capture_complete: false` means the evidence is incomplete, `process_exit_code` keeps the child's real exit code, and `stdout_bytes` / `stderr_bytes` mean only what was kept, not the program's total output, and are `null` when the length cannot be obtained. Even if the child returned 0, exceeding the output limit or a failed capture cannot pass; the command has already run, so do not rerun an operation that may have side effects just to get its output back.

Without a byte limit, output keeps being buffered, and large output can still fill the disk. Both modes wait for the parent process to end and for the stdout/stderr pipes to close; when descendants keep holding the pipes, it waits until they close or the timeout, and a timeout reports an incomplete capture. This does not mean a descendant that closes or redirects the pipes itself has ended. The limit does not cover metadata, files the program writes itself, memory or network, and it is not process isolation. On POSIX it tries to clean up the process group; on Windows, when the parent exits first and descendants still hold the pipes, it reports `parent_exited_descendants_unknown` and an incomplete capture, and cannot guarantee descendants are cleaned up. For full diagnostics, raise the limit or reduce the command's output; commands with side effects are never rerun automatically just to complete a record.

To keep diagnostics, use `agf check run --output-dir DIR`. The path is relative to the folder the CLI is called from and does not follow `--cwd`; the folder must not exist yet, and any existing destination, symlinks included, is refused. Before the command starts, three files are created and opened: `stdout.bin` and `stderr.bin` hold the captured bytes, and `result.json` records the exit code, encoding, byte counts, whether the summary was truncated and the file paths. Output from over-limit, non-zero and timed-out runs is kept too; without this option no extra record is left. The saved content is not masked automatically; choose the local location and sharing scope according to the task.

On POSIX the final output folder is created with mode `0700`, and existing parent folders are not adjusted; other platforms follow local access control. This is not isolation or an automatic privacy guarantee. When saving metadata fails after the command finished, the returned `evidence.metadata_saved` is false and the real execution result is kept; read the command's PASS/FAIL and whether the record was saved separately. Check the raw output and current state first, and do not rerun finished writes just to complete the record. A failure while preparing to start may leave a new folder and empty files, and the error says the command did not start.

### Results of a check, and checks that run rarely

`check --profile periodic` runs only the checks whose `profiles` include `periodic`, for checks that are slow, not run normally, and most likely to break quietly: demonstrations the documents tell readers to run, commands in the README, building from scratch in a new folder. The template from `agf install template quality` has examples of all three; replace them with the project's real scripts and delete the ones that do not apply. Run both `full` and `periodic` before declaring a stage complete or tagging.

`check` has four overall results. `PASS`: everything passed and the sources did not change during the run. `FAIL`: at least one item failed (exit 1). `BLOCKED`: an item's program was not found, so it did not run, while the other items ran to the end; this is neither a pass nor a failure (exit 3). `STALE`: a source fingerprint (HEAD plus a hash of the staged and unstaged differences of tracked files) is taken at start and end, and the two differ, meaning the results do not belong to one version and must be rerun (exit 1). New untracked files are not in the fingerprint; outside Git, `sources.available` is false. Each item can have `proves`, saying what a pass means and what it does not, carried into the result as is. `--report PATH` also saves the whole result as a receipt file (overwriting the old one), with the path relative to the folder the command runs in. A wrong working folder is still an error before anything runs, because that is a configuration error, not a missing tool.
