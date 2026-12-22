# ai-general-framework

[繁體中文](README.md) · English

> Translated from the Traditional Chinese README on 2026-12-22. When the two differ, the Chinese version is current. Most other documents are only in Chinese; the translated ones are [Setup](docs/en/setup.md), [CLI](docs/en/cli.md), [Delivery](docs/en/delivery.md) and [Overview](docs/en/roadmap.md).

ai-general-framework (AGF) is a set of rules, skills and small tools that you install into a project, for AI tools such as Claude Code, Codex CLI, OpenCode and Antigravity. A skill is a written way of doing one kind of work; the AI reads it only when that work comes up.

What a project gets:

- **Working rules**: ask you first about anything that changes the result, run a change before calling it done, and say what was not checked.
- **Skills for particular work**: tracing code, reviewing changes, reading papers and specifications, teaching and others. You install only the ones you want.
- **A check** (the guard, connected separately): it looks at each command before the AI runs it and stops things like `git push`, `sudo` and changes in protected folders.

It is not a model and comes with no account; keep using the AI tool you already have. The programs need only the Python standard library and run on Linux, WSL and Windows.

## Try it in five minutes

You need Python 3.11 or later, Git and an AI tool. The example uses Claude Code; for another tool, replace `--host claude` with `codex`, `opencode` or `gemini` (Antigravity). On Windows, replace `python3` with `python`.

1. Download it and see whether this computer lacks anything:

   ```console
   git clone https://github.com/JiaChangGit/ai-general-framework.git
   cd ai-general-framework
   python3 scripts/agf.py doctor
   ```

2. Preview the files it would write. This step changes nothing. Replace `../my-project` with your project's folder, which must exist:

   ```console
   python3 scripts/agf.py project plan --target ../my-project --host claude --skill review-change
   ```

3. Install when the preview looks right:

   ```console
   python3 scripts/agf.py project install --target ../my-project --host claude --skill review-change --apply
   ```

4. Start a new conversation in the project folder and give it something small, such as "Review my last commit". To know whether the AI really used the skill, look at the tool's own record of what it loaded, not only at what it says.

5. Remove it when you no longer want it. Files you changed stay, and are listed:

   ```console
   python3 scripts/agf.py project uninstall --target ../my-project --apply
   ```

The [step-by-step guide](docs/micro-os-guide.md) (Chinese) explains each step, updating and rolling back.

Stuck at some step? [Tell us](https://github.com/JiaChangGit/ai-general-framework/issues/new?template=stuck.yml): what you typed and what you saw is enough; you do not need to find the cause.

## Start with one or two skills

| What you want to do | Skill |
|---|---|
| Understand how one input travels through a program | `trace-code` |
| Review a change | `review-change` |
| Learn an unfamiliar project, tool or idea | `guide-learning` |
| Read a paper or a specification | `read-research` |
| Look into slow SQL or a schema change | `review-sql` |
| Settle every decision before work starts (only you can call it) | `align-with-me` |
| Write the failing test first, finish a branch | `test-first`, `finish-branch` |
| Design pages and interfaces, make prose sound natural | `design-ui`, `humanize-text` |

Ordinary feature work needs no skill. `python3 scripts/agf.py module list` lists every module.

If you want only the skills, without rules and tools, use the plugin in Claude Code or `npx skills` for other tools; see [Setup](docs/en/setup.md).

## Connect the guard

Rules are text, and an AI may not follow them. What stops a command is the guard. In Claude Code this line is enough:

```console
/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework
```

It is there for slips and does not hold against an AI manipulated by hostile content. For other tools, for listing the folders to protect and for checking that it works, see "Connect the guard" in [Setup](docs/en/setup.md).

## What it writes and what it sends

- Installing writes only in the project folder you name. In a Git project it also writes `.git/info/exclude` and a commit-msg hook, which keep AI tool files and AI attribution out of the repository; `--keep-ai-traces` leaves these out.
- Two commands send project content to models elsewhere: `agf ask` (free models behind a gateway you run yourself; when none answers, Haiku through your own Claude Code account, at most 1 US dollar a day) and `agf review` (your Codex account).
- For commercial projects, install with `--data-mode commercial`: the free models then get only files that are already public, and unpublished ones can go only to your own Claude account (the Haiku fallback). With `--data-mode off` nothing is sent. Neither mode runs `agf review`.
- Records stay on your computer. There are no usage statistics.

## Read on

| To learn | See |
|---|---|
| Other ways to install, every option, the guard, free models | [Setup](docs/en/setup.md) |
| Every command | [CLI](docs/en/cli.md) |
| What it can do today and what is missing | [Overview](docs/en/roadmap.md) |
| What was really run and what is not verified | [Verification record](studies/records/verification.md) (Chinese) |
| Which actions need your approval, and temporary grants | [Delivery](docs/en/delivery.md) |
| Why it is designed this way | [Design notes](docs/design.md) (Chinese) |
| What the security review found | [Security review record](studies/records/security-review.md) (Chinese) |

## Change the framework

```console
python3 scripts/run_tests.py
python3 scripts/agf.py audit
```

The first runs every test. The second checks the structure, the links, and that the commands and options named in the documents still exist. Read the [maintenance guide](docs/maintenance.md) (Chinese) before changing things.

The licence is [MIT](LICENSE).
