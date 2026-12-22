# ai-general-framework

[繁體中文](README.md) · English

> Translated from the Traditional Chinese README on 2026-12-15. When the two differ, the Chinese version is current. Most other documents are only in Chinese; the translated ones are [CLI](docs/en/cli.md), [Delivery](docs/en/delivery.md) and [Overview](docs/en/roadmap.md).

A small set of narrowly scoped skills that work with the AI tools and project tools you already use, for development, learning and creative work. Models and roles can be swapped freely. Everyday work uses the host tool's own abilities; guides and helpers are loaded only when a task needs extra judgment or a reliable mechanical step.

The core needs only the Python 3.11+ standard library and runs on native Windows and on Linux/WSL. The [verification record](studies/records/verification.md) (Chinese) separates what was actually run, what only fixture tests cover, and what is not verified yet.

What exists today, what evidence backs it, what is missing and where it is heading: see the [Overview](docs/en/roadmap.md).

For a first walk-through, the [micro-os guide](docs/micro-os-guide.md) (Chinese) covers preparing the framework, setting up an existing or a new project, updating, rolling back and other uses.

Findings, fixes and remaining limits from the security review are in the [security review record](studies/records/security-review.md) (Chinese).

## Try one task first

Run these in the framework folder; on Linux the Python command may be `python3`.

```console
python scripts/agf.py doctor --root .
python examples/learning/queue_walkthrough.py
python scripts/agf.py context extract examples/learning/queue_walkthrough.py --start 1 --end 85
```

The queue example is for tracing code and spotting the state a failed batch leaves behind. The [learning examples](examples/learning/README.md) offer guided reading and experiments; the [spec examples](examples/research/README.md) show how to read conditions, order and sources.

## Install as a Claude Code plugin

If you use only Claude Code and want only the skills, type this inside Claude Code (one step on 2.1.275 or later):

```console
/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework
```

On older versions it takes two steps: `/plugin marketplace add JiaChangGit/ai-general-framework`, then `/plugin install agf-skills@ai-general-framework`.

The guard is a separate plugin you choose on purpose: `/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework`. It needs no other framework files; to protect paths, point `AGF_GUARD_CONFIG` at a guard config file. The plugins carry no resident rules, guides or `agf` tools; for those, use `project install` as in the next section. A plugin install copies the whole repository (about 10 MB).

## Install into other AI tools with npx skills

For tools such as Codex, OpenCode, Cursor and Gemini CLI, Vercel's [`skills`](https://github.com/vercel-labs/skills) (MIT, needs Node.js and git) installs the skills only:

```console
DISABLE_TELEMETRY=1 npx skills@1.11.0 add https://github.com/JiaChangGit/ai-general-framework/tree/main
```

In Windows PowerShell, run `$env:DISABLE_TELEMETRY = "1"` first, then the command above from `npx` on.

- By default `skills` reports installs to skills.sh (anonymous usage telemetry and security-audit lookups). `DISABLE_TELEMETRY=1` turns both off.
- Give the full URL with `/tree/main`. With only `JiaChangGit/ai-general-framework`, the skill files still download through skills.sh even with telemetry off; the URL makes it fetch them from GitHub with git. On 2026-12-18 every connection was logged in a container: written as above, it reached GitHub only.
- `1.11.0` is the vetted version: the npm release has provenance, no install scripts, and no known vulnerability in its dependencies. Its repository has no OpenSSF Scorecard result and no SECURITY.md, and its own CI does not pin actions to commits. Check again before moving to a newer version.
- It installs skills only, not the rules, the guard or the `agf` tools; for those, use `project install` as in the next section.

## Install skills written by others

Skill projects by others (for example superpowers or mattpocock/skills) usually have no `module.json`; you can still vet them first and then install:

```console
git clone https://github.com/OWNER/REPO ~/vendor/REPO
python scripts/agf.py module vet ~/vendor/REPO --skill SKILL_NAME --apply
python scripts/agf.py project update --target ../my-project --module REPO --apply
python scripts/agf.py project remove --target ../my-project --skill SKILL_NAME --apply
```

- `module vet` pins the commit, checks that the licence is on the list, scans, lists what can run, and compares each skill's declared permissions with the scripts and commands it ships; `--skill` reviews only the ones you want.
- When something needs a person, read it, then run `module approve REPO --by YOUR_NAME --apply`. That needs an install grant for the folder, which you open with sudo, so a model cannot approve code for itself.
- `project remove` takes a skill out and `project uninstall` the whole framework; files you changed stay and are listed. Details are in [CLI operations](docs/en/cli.md), "Security gate and third-party modules".

## Each project gets only what it needs

By default the framework's tools are shared; a project receives only the rules, on-demand guides and the skills you pick. Without `--skill`, no skill entry points are installed. Once picked, the host considers them automatically when a request fits.

Start with one or two that match the task in front of you: `trace-code` to follow one input through the code; `review-change` to review a change; `guide-learning` to learn an unfamiliar project or tool, with `trace-code` added when you need to follow a concrete path. Ordinary feature work can start without any skill. The example below suits a project where you need to trace code and review changes; replace the target folder and choices with your own.

```console
python scripts/agf.py project plan --target ../my-project --host opencode --skill trace-code --skill review-change
python scripts/agf.py project install --target ../my-project --host opencode --skill trace-code --skill review-change --apply
```

**Private projects and commercial products**: the commands above use the default `personal` mode, in which `agf ask` may send unpublished project content to the free models in `adapters/models.json`; the terms of some of those providers allow them to use it to improve their products. When you run `agf review`, the commits under review go to Codex (OpenAI); the other two modes refuse. For a commercial product, or when you handle other people's data, add `--data-mode commercial` (only published files are sent, and the project rules ask for every third-party licence and its obligations before it is used) or `--data-mode off` (nothing is sent):

```console
python scripts/agf.py project install --target ../my-product --host opencode --skill trace-code --data-mode commercial --apply
```

The preview's `outside_managed_files` lists what will be written outside the managed files: the default "no AI traces" mode writes a block into `.git/info/exclude` and a commit-msg hook in Git projects; `--keep-ai-traces` writes neither. Your own working habits (reply language, operations that need a special grant) go into `rules` in your personal profile `~/.config/ai-general-framework/profile.json`; installs append them to the end of the project rules, and they never enter the public framework.

Each skill is a module; `python scripts/agf.py module list` lists every module, its declared permissions and the size of its resident text. Modules written by others must pass `module vet` first (pinned commit, scans, sandboxed trial run, human review), and their hashes are checked again on every use; see "Security gate and third-party modules" in the [CLI guide](docs/en/cli.md). `--host` and `--skill` can be repeated. The target folder must exist; the tool keeps existing rules, unmanaged files and local edits. Existing `CLAUDE.md` and `GEMINI.md` files are never rewritten, so they are not connected to the rules automatically; to load the rules in every session, add the line `@.agf/managed/project-rules.md` yourself. The tool entry point for the current environment is written to the project's `.agf/managed/agf-cli.md`, and the resident rules only point to it; you do not copy or hand-edit the tools.

After setup, run `python scripts/agf.py project status --target ../my-project`, then open a new conversation in the host from the target project and check that its skill list or discovery tool shows the chosen skills. `status` checks the managed files, the tool entry point and whether each host's entry file is connected to the rules (missing connections are listed under `warnings`); none of this proves the host actually loaded a skill. Then hand it a small task with real material, for example "trace this input to the returned result and show how the state changes along the way", and judge the behaviour from the host's load records and the actual result, not from the AI saying it is enabled. See [behaviour checks](evals/README.md) (Chinese).

Switching the main model makes the host re-read and re-bill the earlier context: switch after writing a hand-off at a milestone; when only one step needs another model (a review, say), use a subagent with that model. Before starting several subagents, a long-running command, or work that may run out of quota, write the hand-off first so the work survives a cut-off. See "Resuming, switching models and usage" in the [workflow guide](docs/workflow.md) (Chinese).

When you need offline or self-contained delivery, add `--tools copy` to copy the current tools into a snapshot inside the project. The everyday default is `--tools shared`; after the shared source moves, update the entry point with `--source`. Windows and WSL paths are checked separately, and the tool never silently runs across environments.

```console
python scripts/agf.py project update --target ../my-project
python scripts/agf.py project update --target ../my-project --apply
python scripts/agf.py project status --target ../my-project
python scripts/agf.py project rollback --target ../my-project
```

The update preview lists changed and retired managed skills. Only `--apply` writes; when managed files were edited locally, resolve the differences first. Rollback reverts the last framework setup, including the skill choice and tool mode. Older projects keep their snapshot mode until you add `--tools shared` explicitly.

Keep personal preferences in the user profile. The project's `.agf/` also holds local paths, backups and records; exclude it according to your version control before sharing: `.gitignore` for Git, the ignore property for SVN. The framework does not rewrite those files. The [tools and version control guide](docs/tools.md) (Chinese) explains the differences.

## Skills

| Skill | Purpose |
|---|---|
| `trace-code` | Understand the path, state, data and resource lifetimes for a given input |
| `review-change` | Review a given code change for problems worth fixing |
| `read-research` | Read papers or specs and compare literature; a short answer or a full guided reading, as asked |
| `guide-learning` | Learn a project, tool or concept, with demos and exercises at the right depth |
| `review-sql` | Analyse slow SQL and plans, indexes or schema changes, keeping test, review and deployment boundaries; not needed for ordinary queries |
| `align-with-me` | Invoked only by you (in Claude Code, type `/align-with-me`): settle every decision that would change the result, round by round, each with a recommendation, before work starts. The model cannot invoke it: in measurement S14 the model saw its file and tried once, and Claude Code blocked it as configured |

Five modules added on 2026-11-29 are off by default (all Draft: triggering was measured, and over two Sonnet 5.5 runs they were used 16 of 18 times when they should have been and 0 of 14 times when they should not, see [results](evals/host/results-2026-12-04.md); whether they improve results is not measured). Install them with `--module` on `project install` or `update`:

| Module | Skills | Purpose |
|---|---|---|
| `engineering-workflow` | `test-first`, `finish-branch` | Write the failing test first, finish a branch without pushing it yourself (retired on 2026-12-18: `write-plan`, `receive-review`, `isolate-work`, and `delegate-work` with its `multi-agent` module; in measurements they did no better than no skill) |
| `web-ui` | `design-ui` | Design pages and UI from the content, with a reason for every choice and without the usual AI look |
| `writing-plus` | `humanize-text` | Make machine-sounding text natural, using the author's own samples, without adding facts the draft lacks |
| `skill-authoring` | `write-skill` | For framework maintainers: show how work fails without a skill first, then write the smallest skill that fixes it |

`model-routing` (Draft) was also added on 2026-11-29. It is on by default for new setups and uses `agf ask` to hand quick lookups, summaries, link and format checks and first-pass reviews to measured free models; `--data-mode` sets what may be sent (personal: public and project data; commercial: public data only; off: nothing). Private data with a recognisable shape is never sent: keys, passwords, e-mail addresses, phone numbers, card numbers, Taiwanese ID numbers. Names, addresses and customer lists cannot be recognised by rules. Use commercial for commercial products. Details are under "Handing work to free models" in the [CLI guide](docs/en/cli.md).

Everyday development, alignment, writing, multi-model work and tool choice use the short [workflow guide](docs/workflow.md), the [short writing guide](docs/writing-short.md), the full [writing and creative guide](docs/writing.md), the [tools guide](docs/tools.md) and the [delivery guide](docs/en/delivery.md); four sections moved out of the resident rules (changing code, tools, resuming, prose) are in the very short [practices](docs/practices.md). These are in Chinese except the delivery guide. There is no separate skill set per domain (apps, trading programs, kernel, Boost, STM32, fiction, music, video); domain conditions are looked up when a concrete task needs them.

By default the AI aligns with you using the material at hand, asks only about unknowns that change the result, and then gets on with it. Technical terms in questions are explained in plain words. Creative settings and engineering constraints you have set are respected; how to check the result depends on the purpose of the task.

## How the requested abilities are delivered

| Need | Current approach |
|---|---|
| Several models, cross-team work | The [workflow guide](docs/workflow.md) aligns the result, interfaces and failure behaviour first; models and roles are interchangeable, and hand-offs keep verification, next steps, boundaries and the check commands the next person runs; switching models, subagents and usage limits are covered under "Resuming, switching models and usage" |
| Personalisation, natural prose, teaching | `profile show --root DIR` merges preferences; the [writing guide](docs/writing.md) keeps cause and effect and the real reasons for changes; the tracing and teaching skills pick diagrams and demos for the reader |
| Lower token use | [Fetch data per question](docs/tools.md), with limits on hits and text, and reuse scripts. To learn how much the framework actually adds or saves, `evals/host/impact.py` runs paired sessions with and without it (tokens split into input, cache and output, plus hidden checks for success); see [evals/host/README.md](evals/host/README.md) |
| Fewer bugs | Smallest change, checks in proportion to risk, and `review-change`; verify with the original failure and related regressions |
| Efficient root-cause work | The bug-fix flow in the [workflow guide](docs/workflow.md): reproduce, find the cause, write a test that reproduces it, then fix. The dedicated `debug-root-cause` skill was retired on 2026-12-18: in a measurement it did no better than no skill, even when loaded |
| "Grill me", aligning ideas | Normally [alignment](docs/workflow.md) asks only about unknowns that change a decision; invoke `align-with-me` for a thorough pass |
| Catching omissions and misunderstandings | Point out contradictions and missing conditions that affect the result; check the material first and ask only when a trade-off is needed |
| No overthinking | Deliver once the relevant checks are enough; when more attempts add nothing, say what is missing instead of retrying forever |
| Small and easy to update | Narrow skills, on-demand references, shared tools; the [maintenance guide](docs/maintenance.md) asks for changes in the narrowest place |
| Security, privacy, CI/CD, hook boundaries | [Grants follow what an operation does](docs/en/delivery.md), using only the data needed. What text cannot stop goes to a hook: `templates/claude-guard-hook.py` stops `git push` visible on the command line, `gh`/`glab` commands other than reads, MCP tools that change GitHub, `pkill -f`, writes into protected paths, and shell edits of settings files; its tests show what is covered. It guards against slips by the AI; a manipulated AI can get around it with a script, and the real defence is keeping push credentials away from the AI. `project install` does not install it; you connect it yourself. It cannot see what a program does after it starts, and it is not a sandbox |
| Judging MCP servers and tool quality | The [tools guide](docs/tools.md) explores connected abilities per task, checking source, security and user feedback first; token-saving tools are compared on whole tasks for real usage and quality |

The host agent chooses MCP servers after reading the rules, through its own tool discovery. Source checks, test scope and trade-offs for tools such as RTK are kept in the [research record](studies/records/research.md), which is not a permanent recommendation list.

## What the scripts add beyond native tools

`context` and `source` give bounded excerpts and source locations; `binary` reads byte values, bit fields and hex dumps from saved binary files within limits; `diagram` produces Mermaid, draw.io and trace views. `run` and `check` return bounded summaries, and `run --output-dir DIR` saves the captured raw output so a command need not be rerun to get its diagnostics back. With an output byte limit, the saved output may be incomplete; check the result status. `task` hand-offs are optional; for Git, GitHub, GitLab and SVN work use `git`, `gh`, `glab`, `svn` and the project's own process directly.

When asked for a flow, architecture or state diagram, the AI first picks a [diagram template](templates/diagrams/README.md), writes only Mermaid text, and renders SVG or PNG with mermaid-cli. One diagram has at most 15 nodes; larger ones are split. To turn data into a state diagram, count with `diagram transitions` first and draw only the transitions actually observed. No extra drawing skill or rendering dependency is added.

Slides follow the [on-demand presentation guide](templates/presentations/README.md): give the AI a topic, an Excel or CSV file or a link to existing work; it edits your work through connected tools or hands the content to an existing layout tool, and checks numbers, missing values, layout and what is really editable. Voice-over, video and sharing need the matching tools and permissions; the framework has no built-in slide engine or extra skill.

To turn data into PDF, HTML, text, audio, songs or video, read the [cross-format output guide](templates/outputs/README.md) when needed: confirm the content and assets once, check a small representative sample first, then check the actual result in the delivery format. Tools are picked when used; no creative platform is preinstalled. Overlaps, adoptions and rejections among the reference sources the user supplied are in the [trade-off record](studies/records/link-study.md) (Chinese).

When quota runs out, the conversation is compacted or the model is switched, the continuity hooks write the Git state, errors, the AI's last message and the compaction summary to `.agf/checkpoints/latest.md`, and remind the next session to read the hand-off and the checkpoint first; before a model switch they show the estimated cost of re-reading. With `save_prompts` on they also keep what the user said (off by default). For a short record at each milestone, use `task checkpoint`. How to get and install them: see the [CLI guide](docs/en/cli.md).
`.github/workflows/skill-triggers.yml` can run the skill-trigger check manually on GitHub Actions (it needs an `ANTHROPIC_API_KEY` secret and costs money on every run).

To make Claude Code stop pushes and writes into protected folders whichever folder it starts in, use the guard hook:

```console
python scripts/agf.py integration template claude-guard-hook
python scripts/agf.py integration template claude-guard-settings
```

It also checks MCP tools: when the matcher includes `mcp__.*`, commands it can read in the arguments (command, cmd, script and so on) are checked with the Bash rules, path arguments of write tools with the file-write rules, and anything it cannot read is let through. Save the first output as a file and add it, following the second, to `~/.claude/settings.json` (every session) or to a project's `.claude/settings.json` (only sessions started there), then list the protected paths in a JSON file: `{"protected_paths": ["/path/to/repo"]}`. It reads only the command line and cannot see what a program does afterwards (for example a file written by `python3 -c`); the limits are described at the top of the file.

Projects built with the framework leave no AI traces by default: AI tool files stay out of version control and commits carry no AI attribution (a commit-msg hook enforces it); `agf traces check` finds leftovers. How and why: "Projects without AI traces" in the [delivery guide](docs/en/delivery.md).

Full commands, permission scopes, shared tools and hooks are in the [CLI guide](docs/en/cli.md). The [design notes](docs/design.md) and the [research record](studies/records/research.md) (Chinese) explain what was adopted and what was cut. Before improving the framework or choosing an outside tool, check the [ecosystem database](docs/ecosystem/README.md) (Chinese): over three hundred projects, skills, MCP servers and tools with their licences, data flows, limits and review dates, plus comparisons and trial results; in the framework root, `python -m agf.ecosystem find KEYWORD` searches it. The shared creative guides help with fiction, music and slide-style video; pick the available tools when you actually use them, and keep plans, drafts and playable results apart.

The inventory, merges and deferrals of candidate tools are in [capability decisions](studies/records/capability-decisions.md) (Chinese). The [tool-selection reference](templates/tool-selection/README.md) is for cross-source or costly tasks and need not be loaded every time. For database work, add `--skill review-sql`; it reviews the SQL or plans you provide without any outside service or environment variable. Only when you adopt a service such as PawSQL or Bytebase do you check its settings and permissions for the interface you use; credentials stay in the host's login, environment variables or a secret manager, never in the framework.

New projects can use the `project plan` / `project install --apply` commands above with `--skill review-sql`. To add it to a configured project, preview with `project update --target DIR --skill review-sql`, then add `--apply`; existing skills are kept, and `project status` checks the result afterwards. To remove it right after setup, preview `project rollback --target DIR` and add `--apply` once checked; this reverts the whole last setup, not a single skill. There is no command yet to remove a single managed skill; deleting files by hand shows up as drift in `project status`, and rollback is not a general uninstaller.

## Maintenance and verification

```console
python scripts/run_tests.py
python scripts/agf.py audit
```

`run_tests.py` runs the tests in several processes at once; the same as `python -X utf8 -m unittest discover -s tests`.

`audit` checks only structure, links and syntax, and whether the `agf` subcommands, options and framework paths named in the documents still exist (stale names fail the audit; it cannot tell whether a described behaviour is right). The [behaviour cases](evals/README.md) look at whether choices are appropriate and add no burden. Read the [maintenance guide](docs/maintenance.md) (Chinese) before changing the framework, and keep the protections and tests that help; file counts, skill counts and unmeasured token ratios are not evidence of quality. The project is under the MIT licence.

## Checks before publishing

In the project folder, check the files, staging area and commit history you are about to publish:

```console
git status --short --untracked-files=all
git ls-files
git diff --cached --name-only
git log --format="%h %an <%ae>"
```

`.agf/` is excluded by this project's `.gitignore`, but the local paths, diagnostics and test output in it may still hold private data; common `.env` files and key extensions are excluded too. `.env.example` may be tracked, but make sure it holds only placeholders. Ignore rules do not remove data that is already tracked or in old commits; if you find credentials or history that should not be public, deal with it first and decide whether a leaked credential must be revoked, rather than pushing. Check that you are willing to publish the author name and e-mail shown on each commit. When needed, choose a trustworthy secret scanner following the [tools guide](docs/tools.md) and check its scope; no scan can guarantee it finds all private data.
