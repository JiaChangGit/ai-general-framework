# The 8 commands of AGF

> Chinese original: [cli.md](../cli.md).

Usually an AI types these commands; you say what you want done. Each command has its own page: all options first, then details and known pitfalls.

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

| Command | When | Example |
|---|---|---|
| [`agf install`](cli/install.md) | Put AGF into a project, add a pack, compare with a newer version, remove it | `agf install --add web` |
| [`agf start`](cli/start.md) | Pick up the work: where each project stands, leave a hand-off, record a lesson | `agf start handoff --done "..." --next "..." --append HANDOFF.md` |
| [`agf check`](cli/check.md) | Check a project, run a command and keep the evidence, traces of AI tools, security news | `agf check run --output-dir out -- make test` |
| [`agf ask`](cli/ask.md) | Hand small work to another vendor's model, or have it review commits | `agf ask --task summary --file notes.md --prompt "..."` |
| [`agf safe`](cli/safe.md) | Push, delete, Git commands that discard work: back up first, then do it | `agf safe push --repo . -- git push origin main` |
| [`agf read`](cli/read.md) | Read a small part of a specification or a large file, check a citation | `agf read outline spec.pdf` |
| [`agf make`](cli/make.md) | Make a teaching page, a diagram, a text or a film, and check it | `agf make page page.txt --out page.html` |
| [`agf limits`](cli/limits.md) | What this computer can take; run heavy work; follow a README in a clean container | `agf limits run --need 4g -- make -j2` |

<!-- agf commands: end -->

Two more pages: [reviewing the skills of others](cli/third-party.md) and [hooks, the guard and templates](cli/hooks.md). Which commands contact another computer, what they send and how to turn it off: [network list](../network.md) (Chinese).

## Running them

- **In the framework folder**: `python scripts/agf.py start`. Without a suitable Python use `sh scripts/agf.sh` (on Windows `scripts/agf.ps1`).
- **In a project with AGF**: the form that works there is in `.agf/managed/agf-cli.md`, which an AI reads first.
- **To type `agf` in any folder**: run `pipx install -e .` in the framework folder. It still reads the skills and guides from that folder, so keep it; pip downloads setuptools while installing.

## Finding a command

`agf --help` lists the 8 commands, `agf safe` lists everything below one of them, `agf safe push --help` lists its options. A mistyped name is answered with the nearest ones.

Help comes in Chinese and English. The order: the environment variable `AGF_LANG` (`zh` or `en`), `language` in your personal settings, the language of the computer. The names of JSON fields are always English.

Until 2026-12-25 there were 31 commands. The old names still work, and `renamed` in the result gives the new one; the full list is in the [CHANGELOG](../../CHANGELOG.md).

## Reading the result

- **A terminal** gets short text: the result, the main points, next steps ready to paste. **A pipe, an AI, or `--json`** (as the first or last word) gets the full JSON; the exit code is the same.
- Every JSON starts with `schema_version` (now 1), `command`, `status`, `exit_code`, `summary`, `findings`, `changes`, `paths`, `next_steps`. Where a name means two things, the command's own meaning counts: `exit_code` of `agf check run` is that of your command, `changes` of `agf read diff` is the list of differences.
- **Commands that change something** first list what they would do and do it with `--apply` (`agf install` asks once, or takes `--yes`).

| Exit code | Meaning |
|---|---|
| 0 | Done. `agf read diff` also returns 0 when it finds differences; read them |
| 1 | A check found problems |
| 2 | Wrong use, or a failed operation |
| 3 | A tool is missing, so that part was not done; this is not a pass |
| 5 | Refused by the project's policy or a security gate |
