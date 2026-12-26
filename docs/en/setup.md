# Installation and settings in detail

[繁體中文](../setup.md) · English

> Translated on 2026-12-22. When the two differ, the Chinese version is current.

For a first try, the five minutes in the [README](../../README.en.md) are enough. This page has the other ways to install, what each option means, and how to connect the guard. Run the commands in the framework folder; on Windows, write `python` instead of `python3`.

At a terminal, `agf` commands print short text. In a pipe, or with `--json` as the first or the last word, they print the full JSON.

## One line

The line in the [README](../../README.en.md) does two things: it prepares Python when that is needed, and then runs `agf install`. Which packs a project gets, how the guess works, how a pack is added halfway and how a newer version is compared is under "Putting it into a project" in the [CLI guide](cli.md).

`install.sh` downloads something only when there is no Python 3.11 or later: one fixed version of uv (its SHA-256 is compared first; if it differs the file is deleted and the script stops), and through uv Python 3.13. Both go into `.tools/` in the framework folder (about 140 MB), without sudo and without touching PATH or shell settings; delete `.tools/` and they are gone. On 2026-12-26 it went from installing to removing in containers without Python (Debian 13, Ubuntu 24.04, Kali, Alpine) and in Fedora 45 with its own Python, in about 10 seconds; not tried on macOS.

**Windows** has `install.ps1`, which does the same and leaves the registry alone. Paste this line in PowerShell, with your project folder instead of `my-project`; only Git is needed, not Python:

```powershell
git clone https://github.com/JiaChangGit/ai-general-framework "$HOME\ai-general-framework"; powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\install.ps1" my-project
```

`-ExecutionPolicy Bypass` counts for this one start; Windows does not run a downloaded `.ps1` by default. Later commands look like `powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\scripts\agf.ps1" install status --target my-project`. Tried on Windows 11 on 2026-12-26 with its Python hidden: 10 seconds, and after removal the project was as before.

**It asks about the guard**: once the project is done, it names the settings files it would change and asks whether to connect the guard (see "Connect the guard" below). After a no it does not ask again on this computer. When an AI installs for you, it does not connect the guard by itself; it comes back with the question.

**Chinese or English**: the screens follow the language of the computer. When that is not Chinese and you never said, the first installation asks once and keeps the answer in `~/.config/ai-general-framework/language` (on Windows in `%APPDATA%\ai-general-framework`). `AGF_LANG=zh` or `AGF_LANG=en` in front of a command comes before everything else.

**No AI tool on the computer**: it lists the official install commands of four tools and which cost money. It does not install them.

**GitHub cannot be reached**: it says where it stopped, and the project is not left half changed. With your own Python 3.11 or later, uv and Python are not downloaded at all.

What follows spells out every choice by hand.

## Each project gets only what it needs

By default the framework's tools are shared; a project receives only the rules, on-demand guides and the skills you pick. Without `--skill`, no skill entry points are installed. Once picked, the host considers them automatically when a request fits.

For a first try, leave skills out. The example below is a project that touches a database, so it adds `review-sql`; replace the target folder with your own.

```console
python3 scripts/agf.py install plan --target ../my-project --host opencode --skill review-sql
python3 scripts/agf.py install exact --target ../my-project --host opencode --skill review-sql --apply
```

**Private projects and commercial products**: the default is `personal`, in which `agf ask` may send unpublished project content to the free models in `adapters/models.json`; the terms of some of those providers allow them to use it to improve their products. Without a gateway, `agf ask` has only its fallback, Claude Haiku through your own Claude Code account, at most 1 US dollar a day. When you run `agf ask review`, the commits under review go to Codex (OpenAI); the other two modes refuse. For a commercial product, or when you handle other people's data, add `--data-mode commercial` (the free models get only published files, and unpublished ones can go only to the fallback, Claude Haiku; the project rules also ask for every third-party licence and its obligations before it is used) or `--data-mode off` (nothing is sent):

```console
python3 scripts/agf.py install exact --target ../my-product --host opencode --data-mode commercial --apply
```

The preview's `outside_managed_files` lists what will be written outside the managed files: the default "no AI traces" mode writes a block into `.git/info/exclude` and a commit-msg hook in Git projects; `--keep-ai-traces` writes neither. Your own working habits (reply language, operations that need a special grant) go into `rules` in your personal profile `~/.config/ai-general-framework/profile.json`; installs append them to the end of the project rules, and they never enter the public framework.

Each skill is a module; `python3 scripts/agf.py install module list` lists every module, its declared permissions and the size of its resident text. Modules written by others must pass `agf install module vet` first (pinned commit, scans, sandboxed trial run, human review), and their hashes are checked again on every use; see "Security gate and third-party modules" in the [CLI guide](cli.md). `--host` and `--skill` can be repeated. The target folder must exist; the tool keeps existing rules, unmanaged files and local edits. Existing `CLAUDE.md` and `GEMINI.md` files are never rewritten, so they are not connected to the rules automatically; to load the rules in every session, add the line `@.agf/managed/project-rules.md` yourself. The tool entry point for the current environment is written to the project's `.agf/managed/agf-cli.md`, and the resident rules only point to it; you do not copy or hand-edit the tools.

After setup, run `python3 scripts/agf.py install status --target ../my-project`, then open a new conversation in the host from the target project and check that its skill list or discovery tool shows the chosen skills. `status` checks the managed files, the tool entry point and whether each host's entry file is connected to the rules (missing connections are listed under `warnings`); none of this proves the host actually loaded a skill. Then hand it a small task with real material, for example "trace this input to the returned result and show how the state changes along the way", and judge the behaviour from the host's load records and the actual result, not from the AI saying it is enabled. See [behaviour checks](../../evals/README.md) (Chinese).

Switching the main model makes the host re-read and re-bill the earlier context: switch after writing a hand-off at a milestone; when only one step needs another model (a review, say), use a subagent with that model. Before starting several subagents, a long-running command, or work that may run out of quota, write the hand-off first so the work survives a cut-off. See "Resuming, switching models and usage" in the [workflow guide](../workflow.md) (Chinese).

When you need offline or self-contained delivery, add `--tools copy` to copy the current tools into a snapshot inside the project. The everyday default is `--tools shared`; after the shared source moves, update the entry point with `--source`. Windows and WSL paths are checked separately, and the tool never silently runs across environments.

```console
python3 scripts/agf.py install update --target ../my-project
python3 scripts/agf.py install update --target ../my-project --apply
python3 scripts/agf.py install status --target ../my-project
python3 scripts/agf.py install rollback --target ../my-project
```

The update preview lists changed and retired managed skills. Only `--apply` writes; when managed files were edited locally, resolve the differences first. Rollback reverts the last framework setup, including the skill choice and tool mode. Older projects keep their snapshot mode until you add `--tools shared` explicitly.

Keep personal preferences in the user profile. The project's `.agf/` also holds local paths, backups and records; exclude it according to your version control before sharing: `.gitignore` for Git, the ignore property for SVN. The framework does not rewrite those files. The [tools and version control guide](../tools.md) (Chinese) explains the differences.

## Install as a Claude Code plugin

If you use only Claude Code and want only the skills, type this inside Claude Code (one step on 2.1.275 or later):

```console
/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework
```

On older versions it takes two steps: `/plugin marketplace add JiaChangGit/ai-general-framework`, then `/plugin install agf-skills@ai-general-framework`.

The guard is a separate plugin you choose on purpose: `/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework`. It needs no other framework files; to protect paths, point `AGF_GUARD_CONFIG` at a guard config file. The plugins carry no resident rules, guides or `agf` tools; for those, use `agf install exact` as above. A plugin install copies the whole repository (about 10 MB).

## Install into other AI tools with npx skills

For tools such as Codex, OpenCode, Cursor and Gemini CLI, Vercel's [`skills`](https://github.com/vercel-labs/skills) (MIT, needs Node.js and git) installs the skills only:

```console
cd ../my-project
DISABLE_TELEMETRY=1 npx -y skills@1.11.0 add https://github.com/JiaChangGit/ai-general-framework/tree/main --skill review-sql --agent codex -y
```

Run it in your project's folder. For another tool, replace `codex` with `opencode`, `cursor`, `gemini-cli`, `antigravity` or `claude-code`. In Windows PowerShell, run `$env:DISABLE_TELEMETRY = "1"` first, then the command above from `npx` on.

- The files go to `.agents/skills/review-sql/` (`.claude/skills/review-sql/` for Claude Code), and `skills-lock.json` is added. To take it out, run `npx -y skills@1.11.0 remove review-sql -y` and delete `skills-lock.json` yourself.
- Without `--skill`, `--agent` and the last `-y` it shows a menu: press space to select, then Enter. With nothing selected, Enter does not go on.

- By default `skills` reports installs to skills.sh (anonymous usage telemetry and security-audit lookups). `DISABLE_TELEMETRY=1` turns both off.
- Give the full URL with `/tree/main`. With only `JiaChangGit/ai-general-framework`, the skill files still download through skills.sh even with telemetry off; the URL makes it fetch them from GitHub with git. On 2026-12-18 every connection was logged in a container: written as above, it reached GitHub only.
- `1.11.0` is the vetted version: the npm release has provenance, no install scripts, and no known vulnerability in its dependencies. Its repository has no OpenSSF Scorecard result and no SECURITY.md, and its own CI does not pin actions to commits. Check again before moving to a newer version.
- It installs skills only, not the rules, the guard or the `agf` tools; for those, use `agf install exact` as above.

## Connect the guard

The guard is a checking program that the AI tool asks before every command or file write. It stops a direct `git push`, `sudo`, `gh` and `glab` commands other than reads, MCP tools that change GitHub, writes into folders you list, and settings files edited from a shell. It is there for slips: it reads the text of a command, not what a program does once it runs, and a manipulated AI can get around it with a script.

One line connects every AI tool on this computer (Claude Code, Codex, Antigravity, OpenCode). Without `--apply` it only shows which files would change:

```console
python3 scripts/agf.py install guard
python3 scripts/agf.py install guard --apply
python3 scripts/agf.py install guard --remove --apply
```

- **What it does**: it makes a backup, adds only the guard's own entry and keeps the rest of your settings. Then it shows the guard a `git push --dry-run`; if that is not refused, the settings go back to what they were and you are told.
- **The third line takes it out.** Only you can do that; the guard refuses it for an AI. Do it before you delete the framework folder too, or Claude Code will refuse ordinary commands as well.
- **Codex needs one more step**: start `codex`: it says that a hook needs review. Look at it and press `t` to trust it; until then the guard does not run.
- **Claude Code only**: the plugin works too, `/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework`. It finds the Python that AGF prepared; when there is none at all, it refuses every command and says why. On Windows it needs the Git Bash that comes with Git for Windows (AGF needs Git anyway); without it, use the line above.
- **Windows**: Claude Code runs most commands there with its PowerShell tool, which the guard did not look at before 2026-12-26. If you connected it earlier, run `install guard --apply` again.
- **What it does not see in PowerShell**: files written with .NET methods, paths known only when the command runs, and what stands inside a PowerShell script file.

- **To paste the settings yourself**: `install template` with `claude-guard-settings`, `codex-guard-hooks`, `antigravity-guard-hooks` or `opencode-guard-plugin` prints the block. In a project's `.claude/settings.json`, Claude Code's counts only when started from that folder.
- **Folders to protect**: write a JSON file such as `{"protected_paths": ["/path/to/repo"]}` and add `--guard-config THAT_FILE` to the command; with the plugin, set the environment variable `AGF_GUARD_CONFIG` to its absolute path.
- **What the guard cannot stop in each tool**: see [Delivery](delivery.md).
- **Check that it works**: start a new conversation and ask the AI to run `git push --dry-run`. Only the message "agf guard refused this call" counts.

When the matcher includes `mcp__.*`, MCP tools are checked too: commands it can recognise in the arguments follow the Bash rules, paths of files to write follow the rules for writing, and anything it cannot read is let through.

## Move to another computer

Git carries the projects. Your preferences, working habits, hand-off pages, recorded steps and what Claude Code remembers stay out of Git on purpose, so a new computer has none of them. These two lines put them into one file that you carry yourself:

```console
python3 scripts/agf.py start pack ~/src --apply
python3 scripts/agf.py start unpack agf-我的東西-2026-12-26.zip ~/src --apply
```

The first line is for the old computer, the second for the new one, after AGF is installed there. `~/src` is the folder with your projects. Without `--apply`, both only show the list.

- No website is contacted. The file is not encrypted, and it holds private notes.
- Only the notes and settings on the list go in, no login files. When a line in a note looks like a key or a password, that file stays behind and you are told which line; not every spelling can be recognised, so look at the list before you pack.
- Files that the new computer already has are not replaced. For a project that is not there yet it prints the clone command; run the second line again afterwards.

## Install skills written by others

Skill projects by others (for example superpowers or mattpocock/skills) usually have no `module.json`; you can still vet them first and then install:

```console
git clone https://github.com/OWNER/REPO ~/vendor/REPO
python3 scripts/agf.py install module vet ~/vendor/REPO --skill SKILL_NAME --apply
python3 scripts/agf.py install update --target ../my-project --module REPO --apply
python3 scripts/agf.py install remove --target ../my-project --skill SKILL_NAME --apply
```

- `agf install module vet` pins the commit, checks that the licence is on the list, scans, lists what can run, and compares each skill's declared permissions with the scripts and commands it ships; `--skill` reviews only the ones you want.
- When something needs a person, read it, then run `agf install module approve REPO --by YOUR_NAME --apply`. That needs an install grant for the folder, which you open with sudo, so a model cannot approve code for itself.
- `agf install remove` takes a skill out and `agf install uninstall` the whole framework; files you changed stay and are listed. Details are in [CLI operations](cli.md), "Security gate and third-party modules".

## A gateway for free models (optional)

`agf ask` hands lookups, summaries and checks to free models. It needs a gateway that you run yourself: a local service that passes requests on to the providers. Without one nothing is lost: `agf ask --list` says that this computer has none, and the AI does the work in the conversation.

To run one you need:

- A service at `127.0.0.1:4000` that accepts requests in the OpenAI format. The author uses LiteLLM in a container; the choice, the settings and the checks are in [this record](../../studies/research-2026-11/Z4-phase4-gateway.md) (Chinese).
- The gateway's key in `~/.config/agf/litellm.key`, with permission 600.
- Your own accounts and keys at the providers. The model names must match `adapters/models.json`; change that file when an address or a name differs.

Most free providers keep what they receive, and some use it to improve their products; the terms are noted in `adapters/models.json`. There is no one-step installation, and this section has not been followed on a new computer.

## Skills

| Skill | Purpose |
|---|---|
| `review-sql` | Analyse slow SQL and plans, indexes or schema changes, keeping test, review and deployment boundaries; not needed for ordinary queries |
| `align-with-me` | Invoked only by you (in Claude Code, type `/align-with-me`): settle every decision that would change the result, round by round, each with a recommendation, before work starts. The model cannot invoke it: in measurement S14 the model saw its file and tried once, and Claude Code blocked it as configured |

Nine skills added on 2026-11-29, off by default, have all been retired: in their latest measurement against no skill, none did better (four went on 2026-12-18, the last five on 2026-12-23: `test-first`, `finish-branch`, `design-ui`, `humanize-text`, `write-skill`; [record](../../studies/records/default-off-skills-2026-12-23.md), in Chinese). The five recommended ones were measured the same day, and `trace-code`, `review-change`, `read-research` and `guide-learning` were retired too ([record](../../studies/records/default-on-skills-2026-12-23.md), in Chinese). `agf install update` removes them from projects that have them.

With the `other-models` pack (Draft) a project uses `agf ask` to hand quick lookups, summaries, link and format checks and first-pass reviews to measured free models; `--data-mode` sets what may be sent (personal: public and project data; commercial: public data only for the free models, project data only for Claude; off: nothing). Private data with a recognisable shape is never sent: keys, passwords, e-mail addresses, phone numbers, card numbers, Taiwanese ID numbers. Names, addresses and customer lists cannot be recognised by rules. Use commercial for commercial products. Details are under "Handing work to free models" in the [CLI guide](cli.md).

Everyday development, alignment, writing, multi-model work and tool choice use the short [workflow guide](../workflow.md), the [writing guide](../writing.md), the [tools guide](../tools.md) and the [delivery guide](delivery.md); four sections moved out of the resident rules (changing code, tools, resuming, prose) are in the very short [practices](../practices.md). These are in Chinese except the delivery guide. There is no separate skill set per domain (apps, trading programs, kernel, Boost, STM32, fiction, music, video); domain conditions are looked up when a concrete task needs them.

By default the AI aligns with you using the material at hand, asks only about unknowns that change the result, and then gets on with it. Technical terms in questions are explained in plain words. Creative settings and engineering constraints you have set are respected; how to check the result depends on the purpose of the task.

## How the requested abilities are delivered

| Need | Current approach |
|---|---|
| Several models, cross-team work | The [workflow guide](../workflow.md) aligns the result, interfaces and failure behaviour first; models and roles are interchangeable, and hand-offs keep verification, next steps, boundaries and the check commands the next person runs; switching models, subagents and usage limits are covered under "Resuming, switching models and usage" |
| Personalisation, natural prose, teaching | `agf install profile show --root DIR` merges preferences; the [writing guide](../writing.md) covers two things only: add nothing without a source, and start from a situation in plain words; how to teach is in the [learning guide](../learning.md) |
| Lower token use | [Fetch data per question](../tools.md), with limits on hits and text, and reuse scripts. To learn how much the framework actually adds or saves, `evals/host/impact.py` runs paired sessions with and without it (tokens split into input, cache and output, plus hidden checks for success); see [evals/host/README.md](../../evals/host/README.md) |
| Fewer bugs | Smallest change, checks in proportion to risk, and `agf ask review` for a second opinion from another vendor's model; verify with the original failure and related regressions |
| Efficient root-cause work | The bug-fix flow in the [workflow guide](../workflow.md): reproduce, find the cause, write a test that reproduces it, then fix. The dedicated `debug-root-cause` skill was retired on 2026-12-18: in a measurement it did no better than no skill, even when loaded |
| "Grill me", aligning ideas | Normally [alignment](../workflow.md) asks only about unknowns that change a decision; invoke `align-with-me` for a thorough pass |
| Catching omissions and misunderstandings | Point out contradictions and missing conditions that affect the result; check the material first and ask only when a trade-off is needed |
| No overthinking | Deliver once the relevant checks are enough; when more attempts add nothing, say what is missing instead of retrying forever |
| Small and easy to update | Narrow skills, on-demand references, shared tools; the [maintenance guide](../maintenance.md) asks for changes in the narrowest place |
| Security, privacy, CI/CD, hook boundaries | [Grants follow what an operation does](delivery.md), using only the data needed. What text cannot stop goes to a hook: `templates/claude-guard-hook.py` stops `git push` visible on the command line, `gh`/`glab` commands other than reads, MCP tools that change GitHub, `pkill -f`, writes into protected paths, and shell edits of settings files; its tests show what is covered. It guards against slips by the AI; a manipulated AI can get around it with a script, and the real defence is keeping push credentials away from the AI. `agf install exact` does not install it; you connect it yourself. It cannot see what a program does after it starts, and it is not a sandbox |
| Judging MCP servers and tool quality | The [tools guide](../tools.md) explores connected abilities per task, checking source, security and user feedback first; token-saving tools are compared on whole tasks for real usage and quality |

The host agent chooses MCP servers after reading the rules, through its own tool discovery. Source checks, test scope and trade-offs for tools such as RTK are kept in the [research record](../../studies/records/research.md), which is not a permanent recommendation list.

## What the scripts add beyond native tools

`agf read` gives bounded excerpts with their source locations, and byte values, bit fields and hex dumps of saved binary files; `agf make diagram` produces Mermaid, draw.io and trace views. `agf check` and `agf check run` return bounded summaries, and `agf check run --output-dir DIR` saves the captured raw output so a command need not be rerun to get its diagnostics back. With an output byte limit, the saved output may be incomplete; check the result status. The task records of `agf start` are optional; for Git, GitHub, GitLab and SVN work use `git`, `gh`, `glab`, `svn` and the project's own process directly.

When asked for a flow, architecture or state diagram, the AI first picks a [diagram template](../../templates/diagrams/README.md), writes only Mermaid text, and renders SVG or PNG with mermaid-cli. One diagram has at most 15 nodes; larger ones are split. To turn data into a state diagram, count with `diagram transitions` first and draw only the transitions actually observed. No extra drawing skill or rendering dependency is added.

Slides follow the [on-demand presentation guide](../../templates/presentations/README.md): give the AI a topic, an Excel or CSV file or a link to existing work; it edits your work through connected tools or hands the content to an existing layout tool, and checks numbers, missing values, layout and what is really editable. Voice-over, video and sharing need the matching tools and permissions; the framework has no built-in slide engine or extra skill.

To turn data into PDF, HTML, text, audio, songs or video, read the [cross-format output guide](../../templates/outputs/README.md) when needed: confirm the content and assets once, check a small representative sample first, then check the actual result in the delivery format. Tools are picked when used; no creative platform is preinstalled. Overlaps, adoptions and rejections among the reference sources the user supplied are in the [trade-off record](../../studies/records/link-study.md) (Chinese).

When quota runs out, the conversation is compacted or the model is switched, the continuity hooks write the Git state, errors, the AI's last message and the compaction summary to `.agf/checkpoints/latest.md`, and remind the next session to read the hand-off and the checkpoint first; before a model switch they show the estimated cost of re-reading. With `save_prompts` on they also keep what the user said (off by default). For a short record at each milestone, use `agf start handoff`. How to get and install them: see the [CLI guide](cli.md).
`.github/workflows/skill-triggers.yml` can run the skill-trigger check manually on GitHub Actions (it needs an `ANTHROPIC_API_KEY` secret and costs money on every run).

Projects built with the framework leave no AI traces by default: AI tool files stay out of version control and commits carry no AI attribution (a commit-msg hook enforces it); `agf check traces` finds leftovers. How and why: "Projects without AI traces" in the [delivery guide](delivery.md).

Full commands, permission scopes, shared tools and hooks are in the [CLI guide](cli.md). The [design notes](../design.md) and the [research record](../../studies/records/research.md) (Chinese) explain what was adopted and what was cut. Before improving the framework or choosing an outside tool, check the [ecosystem database](../ecosystem/README.md) (Chinese): over three hundred projects, skills, MCP servers and tools with their licences, data flows, limits and review dates, plus comparisons and trial results; in the framework root, `python -m agf.ecosystem find KEYWORD` searches it. The shared creative guides help with fiction, music and slide-style video; pick the available tools when you actually use them, and keep plans, drafts and playable results apart.

The inventory, merges and deferrals of candidate tools are in [capability decisions](../../studies/records/capability-decisions.md) (Chinese). The [tool-selection reference](../../templates/tool-selection/README.md) is for cross-source or costly tasks and need not be loaded every time. For database work, add `--skill review-sql`; it reviews the SQL or plans you provide without any outside service or environment variable. Only when you adopt a service such as PawSQL or Bytebase do you check its settings and permissions for the interface you use; credentials stay in the host's login, environment variables or a secret manager, never in the framework.

New projects can use the `agf install plan` / `agf install exact --apply` commands above with `--skill review-sql`. To add it to a configured project, preview with `agf install update --target DIR --skill review-sql`, then add `--apply`; existing skills are kept, and `agf install status` checks the result afterwards. To remove it right after setup, preview `agf install rollback --target DIR` and add `--apply` once checked; this reverts the whole last setup, not a single skill. There is no command yet to remove a single managed skill; deleting files by hand shows up as drift in `agf install status`, and rollback is not a general uninstaller.

## Checks before publishing

In the project folder, check the files, staging area and commit history you are about to publish:

```console
git status --short --untracked-files=all
git ls-files
git diff --cached --name-only
git log --format="%h %an <%ae>"
```

`.agf/` is excluded by this project's `.gitignore`, but the local paths, diagnostics and test output in it may still hold private data; common `.env` files and key extensions are excluded too. `.env.example` may be tracked, but make sure it holds only placeholders. Ignore rules do not remove data that is already tracked or in old commits; if you find credentials or history that should not be public, deal with it first and decide whether a leaked credential must be revoked, rather than pushing. Check that you are willing to publish the author name and e-mail shown on each commit. When needed, choose a trustworthy secret scanner following the [tools guide](../tools.md) and check its scope; no scan can guarantee it finds all private data.
