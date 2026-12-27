# What AGF can do today, and what is missing

[繁體中文](../../details/roadmap.md) · English

Updated: 2026-12-26. How to use each command is in the [command list](../cli.md); what changed each time is in the [CHANGELOG](../../../CHANGELOG.md) (in Chinese).

AGF has three parts: rules that the AI reads, a guard that checks a command before the AI runs it, and a set of small tools called `agf`. The work itself is still done by the tool you already use: Claude Code, Codex, Antigravity or OpenCode.

## What it can do

| What you want | What to use |
|---|---|
| Put it in a project, only the parts you need | `install.sh`, `agf install`. You can go back, and files you changed are not overwritten |
| The AI asks before it acts | It does so once installed. To talk through every decision one at a time, ask it to use `align-with-me` |
| The AI does not push, delete or use administrator rights by itself | The guard, `agf install guard`. When you want one of these done, you open a permission of at most 48 hours |
| A backup before deleting, a scan for secrets before pushing | `agf safe delete`, `agf safe push`, `agf safe backups` |
| A new conversation, or another vendor's AI, can carry on | `agf start step` notes every finished step; a new conversation reads that page first |
| Another vendor's AI reviews the code, or a cheaper model does small things | `agf ask review`, `agf ask` |
| Read a long specification, check pages and quotes | `agf read` |
| Look up what was done before when debugging or changing an earlier decision | `agf read recall`, with the optional pack "What was done before". For Claude Code and Codex CLI so far |
| Turn notes into teaching pages, or into a page to step through | `agf make page`, `agf make page steps` |
| Be sure that a command really worked, and keep the record | `agf check run` |
| Check a skill written by someone else before installing it | `agf install module vet` |
| Security news about the tools in use | `agf check alerts` |
| Move to another computer | `agf start pack`, `agf start unpack` |

| How much is in it | |
|---|---|
| 12 modules and 2 skills | Only what you choose is installed. A new project gets no skills by default |
| 404 [outside resources](../../ecosystem/README.md) (in Chinese) | Each with its licence, what it sends, and its limits |

## Is it really better?

Each row compares the same work done with AGF and without it.

| What was compared | Result |
|---|---|
| 24 short tasks, Opus 5.5 | With AGF 15.8 points more on average, out of 100. Nearly all of it comes from "ask before acting" and "carry on in a new conversation"; elsewhere no difference was seen |
| 9 tasks, 3 times each, Opus 5.6 | For texts, judges who did not know which was which chose AGF 16 times out of 18. Most code tasks got full marks either way ([record](../../../studies/records/three-kinds-2026-12-25.md), in Chinese) |
| Repairing firmware bugs, a kernel module, explaining a large program: four tasks | Without the pack, Codex once in three times said that a bug was repaired when it was not; with it, both times were right, but took 3 to 5 times as long. Claude Sonnet 5.6 repaired the bugs with and without it, and wrote the kernel module right both times, in a fifth of the time with it ([record](../../../studies/records/firmware-pack-2026-12-27.md), in Chinese) |
| Cost | **It costs more: about 1.6 times for short tasks.** Long tasks were not measured |
| The cheap model Haiku 5.5 | No benefit seen, and it also costs more |
| 9 other skills | Not better than going without, so all were removed ([record](../../../studies/records/default-off-skills-2026-12-23.md), in Chinese) |
| Handing over to Antigravity | With AGF it carried on 6 times out of 6, without it 1 out of 6 |
| Handing over to Codex | After one rule was changed, 11 times out of 12 |

The tasks are short and were not repeated often, and a new model means measuring again. For anything not in the table, tests show that the program does what it was designed to do, but nobody measured whether it helps. All records are in [studies](../../../studies/README.md) (in Chinese).

## What it cannot do

- **The guard stops slips, not intent.** If the AI writes a script that pushes or deletes, the guard does not see it. To really stop that, keep the push credentials away from the AI, as described in [permission and guard details](delivery.md).
- It does not recognise names, addresses or customer lists. It does recognise keys, email addresses, phone numbers, card numbers and Taiwanese ID numbers.
- macOS is not supported.
- The guard cannot be connected to Codex and Antigravity in their Windows desktop versions.
- For slides, voice and film there is only a description of how to work; other tools make the files.

## Not confirmed yet

- Someone who has never seen AGF installing and using it. The author followed the README on a new Kali Linux, which does not replace a stranger.
- Scanned pages in Chinese, and paper that is crooked, stained or handwritten.
- Whether a record is kept when the AI tool compacts a long conversation by itself. After a manual compaction it is.
- Long real work on web sites, server operation and creative writing.

## What comes next

The ten directions of December 2026 are finished; what counted as done and what came out is in [this record](../../../studies/records/directions-2026-12.md) (in Chinese). Since then came the index of earlier records, and one item-by-item look that removed what overlapped or was never used. A computer that never had AGF followed the guide from installing to removing, each project can be loose or strict, and the way of working for firmware and the kernel became one pack. Next: use it in a real project, and then decide on the next pack.

Not planned: a program of our own that directs models, a separate set of the same skills for every kind of work, skills written automatically by the AI, and claims of savings that nobody measured.
