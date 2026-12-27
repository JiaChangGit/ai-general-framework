# Setup, guard, updates, removal

[繁體中文](../setup.md) · English

To install it the first time, paste the one line in the [README](../../README.en.md). This page is about what comes after. Run the commands in the AGF folder (`~/ai-general-framework`), with your project instead of `../my-project`. On Windows, write `python` instead of `python3`.

## Connect the guard

Rules are only text, and the AI may not follow them. The guard is a small program that the AI tool asks every time before it runs a command or writes a file. It stops `git push`, `sudo`, and changes in the folders that you list.

```console
python3 scripts/agf.py install guard
python3 scripts/agf.py install guard --apply
python3 scripts/agf.py install guard --remove --apply
```

The first line only lists the settings files it would change. The second line changes them. The third line takes the guard out, and only you can run it. Run it too before you delete the AGF folder.

- Codex says at its next start that a hook needs your review. Press `t` to trust it. The guard does nothing before that.
- To see that it works, open a new conversation and ask the AI to run `git push --dry-run`. It works when you see "agf guard refused this call".

The guard is there for slips. An AI that is led by hostile content can write a program and get around it.

## Update, or go back

```console
git pull
python3 scripts/agf.py install update --target ../my-project
python3 scripts/agf.py install update --target ../my-project --apply
```

The second line lists what the new version affects, and the third line updates. Files that you changed are not replaced.

If you do not like the update, you can go back. Look first at what would be undone, and add `--apply` when it is right. It undoes the most recent change, so right after installing, that is the installation itself.

```console
python3 scripts/agf.py install rollback --target ../my-project
```

## Remove it

The first line takes AGF off the whole computer. The second takes it out of one project, and the others go on as before.

```console
python3 scripts/agf.py install uninstall --computer
python3 scripts/agf.py install uninstall --target ../my-project --apply
```

The first line shows a list and does nothing until you agree, so pasting it deletes nothing yet.

| What | What happens |
|---|---|
| The files that AGF put into each project | They go. Files that you changed stay, and it names them |
| The guard in the settings of the AI tools | Only that part goes; your other settings stay |
| Tools that AGF downloaded, search indexes, state of past runs | They are deleted; AGF can fetch them again |
| Your work notes, preferences and lessons, and earlier backups | It asks once whether they stay. Enter keeps them |
| The folder of AGF itself | It gives you one line at the end, and only you delete it |

It looks for projects in your home folder, five levels deep, without hidden folders. For a project elsewhere, add `--target` and its folder to the first line. When something cannot be removed, it says why; repair that and run the line again. An AI cannot run the first line for you; it only shows you the list.

## Loose and strict

Each project is loose or strict. The installer asks once, and Enter means loose. Loose fits your own small projects; strict fits a company's project or a product that you sell.

| | Loose | Strict |
|---|---|---|
| Files that are not public yet | Free models may help with them | Only the AIs you choose see them, or only your company's own model |
| The web | Every site | You choose: every site, all but a few, only a few, or none |
| Other people's code and material | AGF checks the licence | The licence is listed first and waits for your yes |
| The text of a specification | May go into notes | Never copied, only the section number and own words |

Passwords, keys and personal data are never sent in either. You can change it at any time, and AGF then lists what becomes different:

```console
python3 scripts/agf.py install ../my-project --standard strict --readers claude --web only --site docs.kernel.org
python3 scripts/agf.py install ../my-project --standard loose
```

The first line makes it strict: only Claude sees it, and only `docs.kernel.org` may be reached. The second makes it loose again. An AI can make a project strict for you, but only you can make it loose again.

Strict needs the guard. Without it, it is only a rule for the AI to read. The guard sees which file the AI reads and which site it goes to, but not where a program goes once it runs. What must never leave belongs on a computer without a network.

## Move to another computer

Your notes, your preferences and where you stopped are kept out of Git on purpose. The first line packs them into one file on the old computer. Take it to the new computer and run the second line:

```console
python3 scripts/agf.py start pack ~/src --apply
python3 scripts/agf.py start unpack agf-我的東西-2026-12-26.zip ~/src --apply
```

The file is not encrypted and holds private notes, so keep it safe. `~/src` is the folder with your projects. Use the file name that the first line prints.

## Only the skills

A skill is a written way of working that the AI reads when it meets that kind of work. AGF has two: `review-sql` looks into slow SQL, and `align-with-me` settles every decision before work starts. In Claude Code, type:

```console
/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework
```

Every option, other ways to install, skills written by others and the settings for free models are in the [setup details](details/setup.md).
