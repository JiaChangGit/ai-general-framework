# ai-general-framework

[繁體中文](README.md) · English

> Translated from the Traditional Chinese README on 2026-12-23. When the two differ, the Chinese version is current. Most other documents are only in Chinese; the translated ones are [Setup](docs/en/setup.md), [CLI](docs/en/cli.md), [Delivery](docs/en/delivery.md) and [Overview](docs/en/roadmap.md).

ai-general-framework (AGF) is a set of rules and small tools that you install into a project, for AI tools such as Claude Code, Codex CLI, OpenCode and Antigravity.

What a project gets:

- **Working rules**: ask you first about anything that changes the result, run a change before calling it done, and say what was not checked.
- **Small tools**: have another vendor's model review your commits, follow a README in a clean container, check citations against the pages of a specification, and more. You and the AI can both run them.
- **A check** (the guard, connected separately): it looks at each command before the AI runs it and stops things like `git push`, `sudo` and changes in protected folders.

It is not a model and comes with no account; keep using the AI tool you already have. The programs run on Linux, WSL and Windows.

## Try it in five minutes

You need Git and an AI tool (Claude Code, Codex CLI, OpenCode or Antigravity).

1. Paste this line. Replace `my-project` at the end with your project's folder, which must exist:

   ```console
   git clone https://github.com/JiaChangGit/ai-general-framework.git ~/ai-general-framework && sh ~/ai-general-framework/install.sh my-project
   ```

   When this computer has no Python 3.11 or later, it prepares one of its own in `~/ai-general-framework/.tools` and leaves the system alone. On Windows, paste this line in PowerShell; it needs no Python either:

   ```console
   git clone https://github.com/JiaChangGit/ai-general-framework "$HOME\ai-general-framework"; powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\install.ps1" my-project
   ```

2. It looks at the files in the project, guesses what kind of product it is, and asks you whether that is right. The first time it also asks for your language. Nothing is written until you press Enter. The guess names the packs: firmware and systems, web, teaching, film and writing, other vendors' models, adopting open-source tools. A pack that is left out is added by the AI when the work needs it. It also says that small work may go to other vendors' models, unpublished files included; add `--data-mode off` if you do not want that, or `--data-mode commercial` for a product you sell. To choose yourself, add `--product web` (or `firmware`, `teaching`, `creative`) to the line.

   It then asks about the guard. That one changes the personal settings of your AI tools, for every project; if you are not sure, answer `n`, one line connects it later.

3. Start a new conversation in the project folder and try something that shows the difference at once. The end of the installation names examples for your kind of project; this one works everywhere:

   > Do something small and say "write this down, I will go on tomorrow". Then start a new conversation and say anything.

   The new conversation first tells you in three lines where the work stands, what comes next and what waits for you.

4. Remove it when you no longer want it. Files you changed and the records of your work stay, and are listed; there is a copy of everything it takes out:

   ```console
   sh ~/ai-general-framework/scripts/agf.sh install uninstall --target my-project --apply
   ```

AGF never updates a project by itself. After you update `~/ai-general-framework`, run the `install.sh` half of step 1 again: it lists what the new version changes for this project, says whether updating is worth it, and changes nothing until you agree.

The [step-by-step guide](docs/micro-os-guide.md) (Chinese) explains each step, updating and rolling back.

### Common questions

**A second project, or the first line says that the folder already exists.** AGF is already there; paste only the second half:

```console
sh ~/ai-general-framework/install.sh another-project
```

**The screen should be in Chinese (or English again).** Put `AGF_LANG=zh` (or `AGF_LANG=en`) before the install command once; later commands follow it.

**There is no AI tool on this computer yet.** AGF does nothing by itself. The installer lists the official command of each vendor and roughly what it costs; AGF does not install them for you.

**Will it change my own files?** No. When a file of the same name is already there, it stops and says which one.

Stuck at some step? [Tell us](https://github.com/JiaChangGit/ai-general-framework/issues/new?template=stuck.yml): what you typed and what you saw is enough; you do not need to find the cause.

## Do you need a skill?

A skill is a written way of working that the AI reads only when a matching task comes up. Start without one: AGF once had more than a dozen, and those that showed no benefit over no skill are gone. Two are left:

| What you want to do | Skill |
|---|---|
| Look into slow SQL or a schema change | `review-sql` |
| Settle every decision before work starts (only you can call it) | `align-with-me` |

To add one, put `--skill review-sql` after the install command above; for a project that already has AGF, run the same command again. How they were compared, and the limits of that, are in the [record](studies/records/default-on-skills-2026-12-23.md) (Chinese).

If you want only the skills, without rules and tools, use the plugin in Claude Code or `npx skills` for other tools; see [Setup](docs/en/setup.md).

## Connect the guard

Rules are text, and an AI may not follow them. What stops a command is the guard. In Claude Code this line is enough:

```console
/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework
```

It is there for slips and does not hold against an AI manipulated by hostile content. For other tools, for listing the folders to protect and for checking that it works, see "Connect the guard" in [Setup](docs/en/setup.md).

## What it writes and what it sends

- Installing writes only in the project folder you name. In a Git project it also writes `.git/info/exclude` and a commit-msg hook, which keep AI tool files and AI attribution out of the repository; `--keep-ai-traces` leaves these out.
- Three commands send project content to models elsewhere: `agf ask` (free models behind a gateway you run yourself; when none answers, Haiku through your own Claude Code account, at most 1 US dollar a day), `agf ask review` (your Codex account) and `agf make page review` (your Codex account too; it sends the documents a teaching page was written from, and only after you say `--sources-may-be-sent`).
- **Sending project content to other vendors' models is allowed by default**, and the installer says so plainly: an AI may hand small work to free models with `agf ask`, files that are not public included, and those companies may use them to improve their products. Passwords, keys, `.env` files and personal data are never sent. Add `--data-mode off` when installing if you do not want this.
- **For a product you sell, add `--data-mode commercial`**. It is stricter: the free models get only files that are already public, unpublished ones can go only to your own Claude account (the Haiku fallback), `agf ask review` does not run, every third-party addition is asked about with its licence, and the gateway is not used when its program has a serious known hole or nobody could look up its security news.
- Records stay on your computer. There are no usage statistics. Only a few commands contact another computer; [this list](docs/network.md) (Chinese) says whom they contact and what they send.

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
python3 scripts/agf.py check package
```

The first runs every test. The second checks the structure, the links, and that the commands and options named in the documents still exist. Read the [maintenance guide](docs/maintenance.md) (Chinese) before changing things.

The licence is [MIT](LICENSE).
