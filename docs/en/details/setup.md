# Setup details

[繁體中文](../../details/setup.md) · English

Installing with one line, updating, removing and moving to another computer are in [Setup](../setup.md). This page has the other ways to install, and what every option means.

Run the commands in the AGF folder and replace `../my-project` with your project. On Windows, write `python` instead of `python3`.

## What the installer does

| Situation | What it does |
|---|---|
| No Python 3.11 or newer on the computer | Downloads one into `.tools/` in the AGF folder, about 140 MB. It checks the download first and stops if it does not match. No administrator rights, no change to system settings |
| No AI tool on the computer | Lists the official install commands of four vendors and whether they cost money. It does not install them for you |
| GitHub cannot be reached | Says where it stopped. The project is not left half changed. With Python 3.11 already installed there is nothing to download |
| Which language | The language of the computer; if that is not Chinese, it asks once. To change it later, put `AGF_LANG=zh` or `AGF_LANG=en` in front of a command |
| An AI installs it for you | It does not connect the guard by itself. It comes back and asks you |

On 2026-12-26 it was installed and removed again on Debian, Ubuntu, Kali and Alpine without Python, on Fedora, and on Windows 11. macOS is not supported yet.

Windows normally refuses to run a downloaded `.ps1`. The `-ExecutionPolicy Bypass` in the install line applies to that one run only.

## Choosing the parts yourself

The installer guesses which packs you need. To write it out yourself, use these two lines; the first only lists what would be done:

```console
python3 scripts/agf.py install plan --target ../my-project --host opencode --skill review-sql
python3 scripts/agf.py install exact --target ../my-project --host opencode --skill review-sql --apply
```

| Option | Meaning |
|---|---|
| `--host` | The AI tool you use: `claude`, `codex`, `gemini` (also for Antigravity) or `opencode`. You can give it more than once |
| `--skill` | Adds a skill. `review-sql` looks at slow queries and database changes. `align-with-me` talks through every decision before the work starts; asking to be questioned first is enough to call it |
| `--data-mode` | Only what `agf ask` may send. `personal` lets unpublished files go, `commercial` keeps them from the free models, `off` sends nothing. In a strict project it follows by itself |
| `--keep-ai-traces` | Do not keep AI files and signatures out of Git |
| `--tools copy` | Copies the tools into the project, for a computer without a network. Normally all projects share the AGF folder |
| `--source` | Points to the AGF folder after it was moved |

`python3 scripts/agf.py install module list` shows what there is to choose from.

Your own habits, such as the language of the answers, go into `rules` in `~/.config/ai-general-framework/profile.json`. The installer adds them after the project rules, and they do not go into Git.

A `CLAUDE.md` or `GEMINI.md` that was already in the project is not changed, so the AI does not read AGF's rules by itself. If you want it to read them every time, add the line `@.agf/managed/project-rules.md`.

## The options of strict

They follow `agf install PROJECT`. When the project is strict already, name only what you want to change; the rest stays.

| Option | Meaning |
|---|---|
| `--standard` | `loose` or `strict` |
| `--readers` | Who may see files that are not public yet: `claude`, `codex`, `gemini` (Antigravity) or `local` (your company's own model). Repeatable |
| `--model-host` | The computer your company's model runs on, such as `llm.example.com`; `localhost` for this one |
| `--web` | `all` sites, all `except` the ones named with `--site`, `only` those, or `none` |
| `--site` | A site and everything below it; `search` stands for searching the web. Repeatable |

- **With only your company's model**, use OpenCode, or Claude Code with `ANTHROPIC_BASE_URL` set to your company's computer. The guard looks at where the model runs and not at the name of the tool, so pointing it elsewhere is refused too. Codex does not tell the guard which model it uses, so it cannot be used for such a project.
- **A conversation that has read a strict project keeps that project's rule for the web**, in other folders too, because the content is in the conversation. Start a new one for other work.
- The web search of Codex itself does not pass the guard, so AGF writes one line into the project's `.codex/config.toml`. A file of your own there is left alone, and AGF tells you which line to add.
- Of an MCP server (an add-on that lets the AI use an outside service) the guard understands only calls that carry an address. Do not connect one that a strict project does not need.

## Checking the installation

```console
python3 scripts/agf.py install status --target ../my-project
```

It checks whether files were changed and whether every AI tool is connected to the rules; what is not connected is listed in `warnings`. Whether the AI really reads them shows only in a new conversation.

## More about the guard

The commands to connect and remove it are in [Setup](../setup.md). It makes a backup first, adds only its own part, and then tries `git push --dry-run` at once. If that is not stopped, it puts your settings back.

| What you want | How |
|---|---|
| Keep the AI from changing a folder | Write a JSON file such as `{"protected_paths": ["/path/to/repo"]}` and add `--guard-config FILE` when connecting the guard |
| Paste the settings yourself | `install template claude-guard-settings` prints them. For other tools: `codex-guard-hooks`, `antigravity-guard-hooks`, `opencode-guard-plugin` |
| Use it in one project only | Put the part for Claude Code into the project's `.claude/settings.json`. It works when Claude Code is started from that folder |
| Connected on Windows before 2026-12-26 | Connect it again. The old one did not see PowerShell commands |

It also looks at MCP tools that change something on GitHub. What it cannot stop is in [permission and guard details](delivery.md).

## Without downloading all of AGF

**Claude Code plugins.** In Claude Code, the first line installs the skills and the second one the guard:

```console
/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework
/plugin install agf-guard --marketplace JiaChangGit/ai-general-framework
```

The plugins have no rules and no `agf` tools. On Windows the guard plugin needs the Git Bash that comes with Git for Windows.

**Other AI tools, skills only.** You need Node.js. Run this in your project:

```console
DISABLE_TELEMETRY=1 npx -y skills@1.11.0 add https://github.com/JiaChangGit/ai-general-framework/tree/main --skill review-sql --agent codex -y
```

`codex` can also be `opencode`, `cursor`, `gemini-cli`, `antigravity` or `claude-code`. On Windows, run `$env:DISABLE_TELEMETRY = "1"` first and then the part from `npx` on.

This tool is made by Vercel and normally sends a record of the installation; `DISABLE_TELEMETRY=1` turns that off. Write the full address: with only `JiaChangGit/ai-general-framework` the content comes from skills.sh. `1.11.0` is the version that was checked, so look at a newer one yourself before using it.

To remove it, run `npx -y skills@1.11.0 remove review-sql -y` and delete `skills-lock.json`.

## Skills written by others

The AI reads a skill as instructions, so check it before installing. Replace `OWNER/REPO` and `SKILL_NAME`:

```console
git clone https://github.com/OWNER/REPO ~/vendor/REPO
python3 scripts/agf.py install module vet ~/vendor/REPO --skill SKILL_NAME --apply
python3 scripts/agf.py install update --target ../my-project --module REPO --apply
```

The second line records the version, reads the licence, scans, and lists what the skill would run. If something needs a person to look at it, read it and then run `agf install module approve REPO --by YOUR_NAME --apply`. You have to open an install permission for that; the AI cannot approve it.

To remove it, run `agf install remove --target ../my-project --skill SKILL_NAME --apply`. The order of the checks and the reasons are on [this page](../../details/security-process.md) (in Chinese).

## A gateway for free models (optional)

`agf ask` hands lookups, summaries and checks to free models. It needs a gateway that you run yourself: a local service that passes requests on to the providers. Without one nothing is lost: `agf ask --list` says that this computer has none, and the AI does the work in the conversation.

To run one you need:

- A service at `127.0.0.1:4000` that accepts requests in the OpenAI format. The author uses LiteLLM in a container; the choice, the settings and the checks are in [this record](../../../studies/research-2026-11/Z4-phase4-gateway.md) (Chinese).
- The gateway's key in `~/.config/agf/litellm.key`, with permission 600.
- Your own accounts and keys at the providers. The model names must match `adapters/models.json`; change that file when an address or a name differs.

Most free providers keep what they receive, and some use it to improve their products; the terms are noted in `adapters/models.json`. There is no one-step installation, and this section has not been followed on a new computer.
