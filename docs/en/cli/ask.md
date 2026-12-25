# agf ask

[Back to the 8 commands](../cli.md) · Chinese original: [ask.md](../../cli/ask.md)

Hand small work to another vendor's model, or have it review commits.

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf ask`

Hand quick lookups, summaries, format checks and first reviews to measured models

`agf ask`

| Option | What it does |
|---|---|
| `--task TASK` | review, summary, quick-check or check (see --list) |
| `--file FILE` | A file to send (repeatable); private files stop the call |
| `--prompt PROMPT` | The instruction; or --prompt-file |
| `--prompt-file PROMPT_FILE` | A file with the instruction |
| `--root ROOT` | The project whose data mode applies (default: current directory) |
| `--model MODEL` | One model from models.json instead of the task's order |
| `--no-fallback` | Do not fall back to Claude Haiku |
| `--dry-run` | Check the data and show the order without sending |
| `--timeout TIMEOUT` | Seconds each model has for its whole answer (default 300) |
| `--deadline DEADLINE` | Seconds for the whole call, all models and pieces together; models and pieces left when it is reached are not tried (default: no total limit) |
| `--split` | --task review: offer the whole change to the order first; only when no model answers it, send it in pieces that fit the models' token limits, each with an index of the whole change; give one --file per feature, since only a file that alone does not fit is cut |
| `--index INDEX` | With --split: a short index of every function in the whole change (name, file, one-line purpose); generated from the files, names only, when missing |
| `--piece-tokens PIECE_TOKENS` | With --split: the most tokens a piece may have (default: the smallest limit in models.json among the models this call may use) |
| `--models MODELS` | Another models.json (tests) |
| `--list` | Show tasks, models and today's fallback spend |

### `agf ask review`

A formal review of commits by the Codex CLI

`agf ask review --base BASE --intent-file INTENT_FILE`

| Option | What it does |
|---|---|
| `--repo REPO` | The Git repository (default: this folder) |
| `--base BASE` | The last commit that was already reviewed; the changes after it are reviewed |
| `--head HEAD` | The last commit to review (default: HEAD) |
| `--intent-file INTENT_FILE` | What the change is meant to do, point by point, and where to look |
| `--looked-at FILE` | A changed file that looks as if it held a key and does not (repeatable) |
| `--looked-at-unchanged` | The same for all files these commits did not change; look at the list once per project |
| `--model MODEL` | A model of the Codex CLI (default: the account's default) |
| `--effort {low,medium,high}` | How hard the model thinks: low, medium or high |
| `--timeout TIMEOUT` | Seconds for the whole review (default 1500) |
| `--out OUT` | Also write the answer to this file |
| `--dry-run` | Check everything and show the prompt; nothing is copied or sent |

<!-- agf commands: end -->

## Details and known pitfalls

### Handing work to free models

```console
python scripts/agf.py ask --list
python scripts/agf.py ask --task review --deadline 900 --file change.diff --prompt "List real defects, each with line number and consequence"
python scripts/agf.py ask --task review --deadline 900 --split --file guard.diff --file backup.diff --index review-index.md --prompt "List real defects, each with line number and consequence"
python scripts/agf.py ask --task summary --file notes/article.md --dry-run
python scripts/agf.py install update --target ../my-project --data-mode commercial --apply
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
  - **The whole change first**: the whole change is first sent in order, and if any model in the order accepts and answers (for example Gemini 3.5 Flash with its large context), nothing is split. Only when no model in the order answers is it cut into pieces, each sent in order. Piece sizes and the index are computed before splitting, and a configuration error stops the whole call before anything is sent. This was changed on 2026-12-12 following [Z9](../../../studies/research-2026-11/Z9-split-index.md) (Chinese): with split input, models tend to treat functions in other pieces as non-existent.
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

**The project's data mode** is recorded as `data_mode` in the manifest and set by `agf install exact/update --data-mode`. `ask` looks upward from `--root` for the nearest `.agf/manifest.json`; when the files sent belong to different projects, the strictest mode applies. A manifest without a mode, an unreadable one, or one with another value counts as `off`; outside any agf install it counts as `personal`, the result says `"data_mode_from": "default"`, and it reminds you to use commercial for commercial products.

- `personal`: public and project data may go to any model in models.json. Used when a new project does not specify one; `agf install` says so plainly and reminds you to add `--data-mode commercial` for commercial products. When installing for a user, ask first whether the project is a commercial product: the program cannot tell.
- `commercial`: outside models receive only public data; project data goes only to Claude (the Haiku fallback). The project rules also get one more sentence: before using any third-party code, package, asset, model or dataset, list its licence and its obligations for a commercial product and have the user confirm (since 2026-12-15).
- `off`: nothing is sent. An AI that adds the `other-models` pack later does not turn it on again; only a `--data-mode` written by you does.

Both personal and commercial install the `other-models` pack, which adds the sentence "hand mechanical work to `agf ask` first" to the resident rules. The module declares the `network`, `run_commands` and `read_secrets` permissions: when the policy file forbids them, set up with `--data-mode off`.

The gateway key is read from a file with mode 600, and refused when others can read it. The project's event log records only task, model, success, data class and token counts, never the content sent. `--list` lists tasks, models, measurement results, today's fallback spending, whether this computer has the gateway's key, and whether the gateway is reachable. Without a gateway it says that the command is optional; to run one, see [Setup](../setup.md).

OpenCode and Codex read AGENTS.md when a new session starts. In newly set up projects the framework-generated AGENTS.md points to the latest hand-off; an AGENTS.md you wrote yourself is never rewritten, and when it does not point to a hand-off file, `agf install status` reminds you under `handoff_notices`.

### A formal review by another model family

```console
python scripts/agf.py ask review --base LAST_REVIEWED_COMMIT --intent-file intent.md --out review.md
```

`agf ask --task review` is a cheap first pass over the files it sends. `agf ask review` is the formal one: the Codex CLI reads the commits after `--base` itself and may run the code and its tests.

- **It gets a clean copy**: the commits from `--base` to `--head` only, without older history, other branches, the names and addresses of the authors, files Git ignores and without uncommitted work (`uncommitted_not_reviewed` counts the files left out). The copy is deleted afterwards; the reviewer cannot change your project and has no network.
- **What this does not stop**: its sandbox can still read other files on this computer. `outside` lists the paths outside the copy that its commands named; files opened inside a program do not show there, and `../` is read from the top folder of the copy. The contents of submodules are not in the copy; those that changed are listed in `submodules_not_reviewed`.
- **What counts as a review**: a failed run, a timeout, a turn that did not complete, no command at all or no answer gives `NOT_A_REVIEW` and exit code 1.
- **What is never sent**: a project whose data mode is not `personal`; commits that hold a file named like a key; a changed file or a commit message that looks as if it held a password, or a file with personal data (the commit and the lines are named). A file that a later commit deleted counts too, because the history still holds it. Add `--looked-at FILE` only after you looked and it is not real. Files that these commits did not change are checked too and all listed the first time; once you looked at them, `--looked-at-unchanged` leaves only the changed files to check.
- **`--intent-file`** says, point by point, what the change is meant to do and where to look. `--dry-run` only checks and shows the text that would be sent.
