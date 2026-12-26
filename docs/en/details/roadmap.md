# What it does now, what is missing, where it is heading

> Translated from the Traditional Chinese [original](../../details/roadmap.md) on 2026-12-15. When the two differ, the Chinese version is current.

Updated 2026-12-15. This page is an overview for first-time readers; for how to operate it see the [CLI guide](../cli.md), and for what each round changed see the [CHANGELOG](../../../CHANGELOG.md).

The framework is made of three things: rules and skills for the AI to read, hooks that can actually stop operations, and a set of small tools (`agf`). It is not a model and does not direct models by itself; the work is still done by tools such as Claude Code and Codex CLI, which the documents call "hosts".

## What it can do now

### Installing into a project

| Feature | Entry point |
|---|---|
| One line installs it: the files show what kind of product it is, and only the core and the packs it needs go in; the AI adds a missing pack halfway; a newer version is compared first, with advice | `install.sh` (`install.ps1` on Windows), `agf install` |
| Connects the guard: asked once at the first install, tried right after it is written; one line takes it out | `agf install guard` |
| Preview, install, update, roll back; files you edited are never overwritten | `agf install plan / install / update / rollback` |
| Take out one skill or the whole framework; files you changed stay and are listed | `agf install remove --skill`, `agf install uninstall` |
| Vet, approve and install skills by others, also without `module.json`; approval needs the user's grant | `agf install module vet / approve`, `--module` |
| Check whether installed files were changed and entry files are connected | `agf install status` |
| 11 modules and 2 skills, installed only when chosen; new projects get no skill by default | `agf install module list`, `--skill`, `--module` |
| Claude Code, Codex CLI, Antigravity (`agy`) and OpenCode | `--host` (`gemini` for `agy`) |
| People who use only Claude Code can install the skills as a plugin; the guard is a second plugin | `/plugin install agf-skills --marketplace JiaChangGit/ai-general-framework` |
| Your own working habits live in your personal profile and are appended to the project rules at install time | `rules` in the user profile |

An install writes only rules, skills and guides. The default "no AI traces" mode also writes a block into `.git/info/exclude` and a commit-msg hook in Git projects; the preview lists them under `outside_managed_files`, and `--keep-ai-traces` writes neither. The guard is connected only after the user says yes, and never by an AI that installs for someone; connect the continuity hook yourself following the [delivery guide](delivery.md).

### Helping the AI get things right

- **Ask before acting**: questions that change the result are asked together at the start, each with a recommendation. To go through every decision one by one before work starts, invoke `align-with-me`.
- **Review**: `agf ask review` has another vendor's model read the commits and run the tests itself, and says so when nothing was reviewed.
- **Research and teaching**: `agf read` reads a specification by section and table and checks citations; `agf make page` turns a folder of Markdown and drawings into teaching pages and compares every source with its PDF; `agf limits fresh` follows a README in a new container.
- **Databases**: `review-sql`.

### Stopping dangerous operations

- **Guard hook**: before a command runs, it stops direct pushes, `gh` and `glab` commands other than reads, MCP tools that change GitHub, sudo, skipped checks, deleting files in target projects, and shell edits of settings files. It guards against slips by the AI; **a manipulated AI can get around it with a script**. Known limits are listed in the [delivery guide](delivery.md).
- **Temporary grants**: the user types a password in their own terminal to open a grant limited by path and kind, for at most 48 hours. The AI cannot forge one.
- **Back up first**: `agf safe git`, `agf safe push`, `agf safe delete`; `agf safe backups` lists and restores.
- **Secret scan before a push**: the whole history being pushed is scanned, and any finding stops the push with file, line and commit. A second scan of the commits the remote does not have ignores the project's own exceptions; anything that passes only through an exception needs the user's grant. The preview shows the real push address.
- **Third-party content**: `agf install module vet` pins the version, scans, runs a sandboxed trial and then needs a human review; `agf safe scan` runs Gitleaks, Trivy, Semgrep and Zizmor.
- **No AI traces**: new setups keep AI tool files out of version control by default and refuse AI attribution in commits. `agf check traces` finds leftovers. When the other project requires disclosure of AI use, follow its rules.

### Carrying on across models and conversations

- Hand-off rules, `agf start handoff`, and a hook that keeps a record when quota runs out or the conversation is compacted (content that looks like a key is masked before saving).
- `agf ask review`: a formal review of commits by the Codex CLI, which reads a clean copy, may run the tests, and says when no review took place.
- `agf ask`: hands first-pass reviews, summaries and quick lookups to other models, deciding by data class what may be sent. Private data with a recognisable shape is never sent (keys, passwords, e-mail addresses, phone numbers, card numbers, Taiwanese ID numbers); names, addresses and customer lists cannot be recognised. Use `--data-mode commercial` for commercial products.
- `agf start pack`, `agf start unpack`: for a new computer, preferences, working habits, hand-offs and notes go into one file that you carry yourself.
- `agf start lesson`: records mistakes so others can understand them; they enter the rules only after approval.

### Reading material and keeping evidence

- `agf read`: bounded search and excerpts of text, PDF and binary files; `agf read cite` checks quotes, page numbers and figure numbers; `agf read outline` and `agf read table` find sections from the bookmarks and read tables from their drawn lines.
- `agf make page`: makes teaching pages with figures and sources with VitePress and D2, and compares every source with its PDF; `agf make page site` finds broken links with lychee.
- `agf make text`: shows what finished parts say about the names a new text uses, and compares writing habits with an approved text.
- `agf make diagram`: produces Mermaid and draw.io; `agf check`, `agf check run`: run commands and checks, keeping exit codes and output.
- `agf check alerts`: security news about the third-party tools in use, and which version to update or go back to.
- `agf start`: every project in a folder at once, and what waits for a person; `agf check framework`, `agf check package`, `agf check tools`: check projects, the framework itself and the environment.
- The [ecosystem database](../../ecosystem/README.md) (Chinese): licences, data flows and limits for 365 tools and projects.

## Evidence

| What was measured | Result | Caveats |
|---|---|---|
| With vs. without, 24 short tasks in four groups, Opus 5.5 | 15.8 percentage points higher on average (interval +1.0 to +30.7) | Almost all from "ask before acting" and "taking over across conversations"; drop either group and it no longer holds. The other two groups (following evidence, engineering judgment) show no difference |
| After the hand-off rules changed, the 6 takeover tasks again | Gap of +96.7 points (the takeover group above was +23.3) | One run per side |
| Cost of the same tasks | About 1.57 times per task with the framework; about 7% less after shortening the rules | The saving is certain; "the score did not get worse" failed the pre-set criterion and passed only after more runs, so treat it as indicative. Long tasks were not measured |
| Without, before and after the slimming; 9 tasks from three kinds of work, 3 runs each, Opus 5.6 | Texts judged blind: after against without 16 wins, 1 tie, 1 loss; after against before 16 wins, 2 ties. Points by program 163, 171 and 171 of 171; the difference is only in "ask before acting" and "remember what was decided for later" | The judges are two Sonnet sessions, from the same vendor as the subject; the cost is still 1.6 times, so slimming did not make short tasks cheaper; the firmware and web tasks were perfect in all groups; [record](../../../studies/records/three-kinds-2026-12-25.md) (Chinese) |
| Same tasks, Haiku 5.5 | No benefit seen; cost also about 1.54 times | A cheaper model cannot stand in for Opus on this task set |
| The 9 skills added on 2026-11-29 against no skill | In their latest measurement none did better, so all were retired; the last five were measured with Sonnet 5.6, and without them the main result was already reached 5 times out of 6 or more | 2 or 3 runs per task, short tasks; a new model needs a new measurement, since `test-first` did help with Sonnet 5.5; [record](../../../studies/records/default-off-skills-2026-12-23.md) (Chinese) |
| `agy` taking over | 6/6 with, 1/6 without | One run per task |
| Codex taking over | First round 5/6 missed the bar; 11/12 after fixing one rule | The two rounds are not pooled |

Details and the original verdicts are in [studies/](../../../studies/README.md) (Chinese). Features not in the table have tests showing the code runs as designed, but no measurement of whether they help results.

Outside research points the same way: the more rule files and skills are added, the higher the cost, and the benefit is often not measurable (for example the [AGENTS.md evaluation](https://arxiv.org/html/2602.11988), [SWE-Skills-Bench](https://arxiv.org/html/2603.15401), [SkillsBench](https://arxiv.org/html/2602.12670v1)). So the framework does not chase feature counts.

## Not done yet, or done but not verified

**Missing features**
- A package that can be published on its own. The Claude Code plugins carry only the skills and the guard; the rules, guides and `agf` tools still need a checkout.
- Engines that produce slides, voice-over and video; there are only guides, and production relies on existing tools.
- Results from a real stranger. On 2026-12-22 the README was followed once on a new Kali Linux, and the five problems found there are fixed; since 2026-12-23 `agf limits fresh` runs a README's commands in a new Ubuntu container. Neither replaces a person. The plugins were installed into an empty Claude Code configuration, and the skills and the guard worked there; see the [verification record](../../../studies/records/verification.md) (Chinese).

**What it cannot stop**
- What a program does after it starts, such as a script that pushes or deletes files. The guard is not a sandbox; while push credentials sit where programs run by the AI can reach them, a deliberate push cannot be stopped. Only the sandbox described under "Keeping push credentials away from the model" in the [delivery guide](delivery.md) stops it.
- Aliases defined and used on the same line, `busybox sh -c`, subcommands read by `xargs`: such deliberate forms will not be chased further.
- Codex and Antigravity on the Windows desktop: not connected.

**Code exists but has not been verified in real use**
- Whether `review-sql` helps: compared on 2026-12-23, 100% of the points against 92% without it, which missed the bar set beforehand (10 points). It was the largest difference of the five, and the user decided to keep it. The PostgreSQL rules were checked against the documentation only, not on a real database. `align-with-me` was compared on 2026-12-18 (3/4 against 0/4).
- Citation checks on real documents from a scanner or copier. On 2026-12-23 two two-column English papers, three Chinese official documents, and two files turned into pictures and read back with OCR were measured; see the [verification record](../../../studies/records/verification.md) (Chinese).
- Real tasks in web, DevOps and creative work.
- The continuity hook when compaction starts by itself, in a conversation that got too long. Before and after a manual compaction, a failed request, and a model switch were all seen in the real Claude Code on 2026-12-23; see the [verification record](../../../studies/records/verification.md) (Chinese).
- macOS: **not supported yet**. Tried on GitHub's CI on 2026-12-15: the first run failed 96 tests, and after four rounds of fixes the same day one remained and was fixed too, but the next two runs got no macOS machine from GitHub. The user decided to leave it for now, so CI runs Linux and Windows only; to support it, add macOS back to the `os` line in `.github/workflows/ci.yml`.

## Directions

These are ordered directions, not promised dates; each step says what counts as done, and no improvement is claimed without it.

| Order | What | Done when |
|---|---|---|
| 1 | Fix the holes in the guard, the push scan and outbound data, and correct the documents | Every hole has a test that fails before the fix and passes after (done 2026-12-15) |
| 2 | Keep push credentials away from the AI: narrower token scopes, an operating-system sandbox, grants that record the push address | Scripts run by the AI cannot push; pushes through `agf safe push` work (sandbox templates and address-recording grants done 2026-12-15; sandbox-runtime and the Claude Code sandbox template both tried on a real project; real pushes by `agf safe push` from outside the sandbox made many times since) |
| 3 | Let others install it: Claude Code plugins, English docs, macOS in CI; the author's own preferences move out of the public rules | An empty container can install it and use a skill by following only the README (plugins, macOS CI, moving the preferences, the English README and three main documents, and the empty-container install done 2026-12-15; macOS not run yet) |
| 4 | Vet, install and remove skills others have written | All three steps work for a few existing skill projects (done 2026-12-19 with superpowers, mattpocock/skills and humanizer) |
| 5 | Cut the fixed cost: remove one piece of the rules at a time | Cost goes down and the "ask before acting" and "takeover" scores do not get worse (closed 2026-12-19 with the rules unchanged: dropping two more sections would save an estimated 1.7%, not worth measuring; see the [round 5 spec](../../../studies/records/round5-spec-2026-12-19.md), Chinese) |
| 6 | One domain at a time, accepted on real tasks, starting with papers and specs | Criteria written first; if it is not better than going without, it is not kept (specifications and teaching text done 2026-12-22: the NVMe question bank and 20 PCIe chapters of a public site; for the question bank a few volumes were compared with volumes written without the framework, see the [comparison](../../../studies/records/round6-site-comparison-2026-12-19.md) (in Chinese); PCIe had no such comparison. Films and a novel were tried as samples; on 2026-12-25 the user decided to stop there, the tools and the guide stay) |
| 7 | Get smaller and save tokens: look at every command, guide and template, whether anyone uses it and whether it helps; remove or merge the rest | Less is read at the start of every session, short tasks cost less than the present 1.57 times, and the "ask before acting" and "takeover" scores do not get worse (four rounds done 2026-12-25: the scores held and the texts got better, but the cost is still 1.6 times, so that part was not reached; see the [record](../../../studies/records/three-kinds-2026-12-25.md), Chinese) |
| 8 | Easier to take over the next day: hand-off, lessons and the user's habits on one page | A new session, or another vendor's AI, continues after reading that page only (`agf start step` and the hook for three hosts done 2026-12-25; Claude Code, Codex and Antigravity took over from one another in a small public project and all could go on, each case tried once; see the [record](../../../studies/records/takeover-2026-12-25.md), Chinese) |
| 9 | Debugging and root causes: reproduce first, write the evidence down, then fix | Compared on a few real bugs: the cause is fixed, not the symptom (a command `agf check bug` was made on 2026-12-25; it tells a false repair from a real one; compared with not using it in 18 pairs on a real project, it repaired no more and was slower, so it was taken out on 2026-12-26 and one reminder stays, see the [record](../../../studies/records/bug-compare-2026-12-26.md), Chinese) |
| 10 | Easy to install, on other computers too | The user installs it on Kali from the README and uses it, and what stopped them is fixed (done 2026-12-26: the user followed the README on Kali, installing, using and removing it all worked, and what stopped them is fixed; five blank Linux systems and Windows install, the installer asks about the guard, personal things go into one file) |

Not planned: a model orchestrator of our own, a duplicate skill set per domain, skills generated automatically by the AI, and claims of savings based on unmeasured numbers. Reasons are in the [design notes](../../details/design.md) and [capability decisions](../../../studies/records/capability-decisions.md) (Chinese).
