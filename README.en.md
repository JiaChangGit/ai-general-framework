# ai-general-framework

[繁體中文](README.md) · English

> Translated from the Traditional Chinese README on 2026-12-23. When the two differ, the Chinese version is current. Most other documents are only in Chinese; the translated ones are [Setup](docs/en/setup.md), [CLI](docs/en/cli.md), [Delivery](docs/en/delivery.md) and [Overview](docs/en/roadmap.md).

ai-general-framework (AGF) is a set of rules and small tools that you install into a project, for AI tools such as Claude Code, Codex CLI, OpenCode and Antigravity.

What a project gets:

- **Working rules**: ask you first about anything that changes the result, run a change before calling it done, and say what was not checked.
- **Small tools**: have another vendor's model review your commits, follow a README in a clean container, check citations against the pages of a specification, and more. You and the AI can both run them.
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
   python3 scripts/agf.py project plan --target ../my-project --host claude
   ```

3. Install when the preview looks right:

   ```console
   python3 scripts/agf.py project install --target ../my-project --host claude --apply
   ```

4. Start a new conversation in the project folder and give it something small, such as "Review my last commit". To know whether the rules were loaded, look at the tool's own record, not only at what the AI says.

5. Remove it when you no longer want it. Files you changed stay, and are listed:

   ```console
   python3 scripts/agf.py project uninstall --target ../my-project --apply
   ```

The [step-by-step guide](docs/micro-os-guide.md) (Chinese) explains each step, updating and rolling back.

Stuck at some step? [Tell us](https://github.com/JiaChangGit/ai-general-framework/issues/new?template=stuck.yml): what you typed and what you saw is enough; you do not need to find the cause.

## Do you need a skill?

A skill is a written way of working that the AI reads only when a matching task comes up. Start without one: AGF once had more than a dozen, and those that showed no benefit over no skill are gone. Two are left:

| What you want to do | Skill |
|---|---|
| Look into slow SQL or a schema change | `review-sql` |
| Settle every decision before work starts (only you can call it) | `align-with-me` |

To add one, put `--skill review-sql` after the install command above. How they were compared, and the limits of that, are in the [record](studies/records/default-on-skills-2026-12-23.md) (Chinese).

If you want only the skills, without rules and tools, use the plugin in Claude Code or `npx skills` for other tools; see [Setup](docs/en/setup.md).

## Connect the guard

Rules are text, and an AI may not follow them. What stops a command is the guard. In Claude Code this line is enough:

```console
/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework
```

It is there for slips and does not hold against an AI manipulated by hostile content. For other tools, for listing the folders to protect and for checking that it works, see "Connect the guard" in [Setup](docs/en/setup.md).

## What it writes and what it sends

- Installing writes only in the project folder you name. In a Git project it also writes `.git/info/exclude` and a commit-msg hook, which keep AI tool files and AI attribution out of the repository; `--keep-ai-traces` leaves these out.
- Three commands send project content to models elsewhere: `agf ask` (free models behind a gateway you run yourself; when none answers, Haiku through your own Claude Code account, at most 1 US dollar a day), `agf review` (your Codex account) and `agf page review` (your Codex account too; it sends the documents a teaching page was written from, and only after you say `--sources-may-be-sent`).
- For commercial projects, install with `--data-mode commercial`: the free models then get only files that are already public, and unpublished ones can go only to your own Claude account (the Haiku fallback). With `--data-mode off` nothing is sent. Neither mode runs `agf review`.
- Records stay on your computer. There are no usage statistics. Only a few commands contact another computer; `agf network` lists them, whom they contact and what they send ([list](docs/network.md), Chinese).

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
