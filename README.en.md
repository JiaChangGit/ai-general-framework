# ai-general-framework

[繁體中文](README.md) · English

You write code with an AI tool such as Claude Code or Codex. The next day you open a new conversation, and it does not remember where yesterday ended. It says a change works, but it never ran it. Sometimes it pushes something before asking you.

ai-general-framework (AGF) is a set of rules and small tools that you install into a project folder to deal with this. After that:

- A new conversation starts with three lines: where you stopped, what comes next, and whether something is waiting for you.
- The AI asks first about anything that changes the result. It runs its changes, and says so when it did not.
- For pushing, deleting files or changing the system you can connect one more check, which stops the AI when it tries this on its own. This check is called the guard.

AGF is not a model. Keep using the AI tool you already have: Claude Code, Codex, OpenCode and Antigravity all work, on Linux, WSL and Windows.

## Install it

You need Git and one AI tool. You do not need Python. Paste this line, with your project folder instead of `my-project`:

```console
git clone https://github.com/JiaChangGit/ai-general-framework.git ~/ai-general-framework && sh ~/ai-general-framework/install.sh my-project
```

On Windows, paste this line in PowerShell:

```console
git clone https://github.com/JiaChangGit/ai-general-framework "$HOME\ai-general-framework"; powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\install.ps1" my-project
```

It looks at the folder and lists what it is going to install. Nothing is written until you press Enter. Then it asks whether to connect the guard. The guard changes the settings of the AI tools for the whole computer, so press `n` when you are not sure. You can connect it later with one line.

## Try it once

Open a new conversation in the project and ask the AI for one small thing. When it is done, say "write this down, we continue tomorrow". Open another new conversation and say anything. It first tells you where you stopped, and you do not have to explain it again.

## Remove it

```console
sh ~/ai-general-framework/scripts/agf.sh install uninstall --computer
```

On Windows, paste this into PowerShell:

```console
powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\scripts\agf.ps1" install uninstall --computer
```

It first lists what it will take away, and does nothing until you agree. It asks once whether to keep your work notes and preferences. Files that you changed always stay. At the end it gives you one line that deletes the folder of AGF itself. To remove it from one project only, see [setup](docs/en/setup.md).

## Before you install

- It writes only into the folder you name. When a file with the same name is already there, it stops and tells you, and does not replace it. A Git project also gets a check that keeps the AI's files and signatures out of the history. Add `--keep-ai-traces` if you do not want that.
- The AI may give small jobs to free models of other companies. **Files that are not public yet may be sent too**, and those companies may use them to improve their products. If you do not want this, add `--data-mode off` at the end of the install line. For a company's project or a product that you sell, choose [strict](docs/en/setup.md#loose-and-strict) when the installer asks: you then decide who sees the files and which sites may be reached. Passwords, keys and personal data are never sent.
- There are no usage statistics, and AGF does not update itself. There is one exception: when a tool that it downloaded has a serious hole, it changes to a repaired version and tells you. To switch that off, run `agf check alerts --by-itself off`. [This table](docs/details/network.md) (Chinese) lists every command that uses the network.

## When you are stuck

- It says that the folder already exists. AGF is already downloaded, so paste only the second half, `sh ~/ai-general-framework/install.sh my-project`.
- To see the screens in Chinese, paste `AGF_LANG=zh sh ~/ai-general-framework/install.sh my-project`.
- For anything else, [tell us](https://github.com/JiaChangGit/ai-general-framework/issues/new?template=stuck.yml) what you typed and what you saw.

## Read on

| You want to know | Look here |
|---|---|
| How to connect the guard, update, or move to another computer | [Setup](docs/en/setup.md) |
| What the AI asks you first | [What it asks first](docs/en/delivery.md) |
| Every command | [Commands](docs/en/cli.md) |
| Everything else, when you need it | [Details](docs/en/details/README.md) |

The license is [MIT](LICENSE).
