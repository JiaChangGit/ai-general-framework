# agf make

[Back to the 8 commands](../cli.md) · Chinese original: [make.md](../../cli/make.md)

Make a teaching page, a diagram, a text or a film, and check it.

```console
python scripts/agf.py make text compare new.md --finished chapters/
python scripts/agf.py make text tone new.md --like approved.md
python scripts/agf.py make natural text new.md --kind explain
python scripts/agf.py make natural voice narration.wav --script script.txt --heard heard.json
python scripts/agf.py make natural motion moves.json
python scripts/agf.py make natural page cover.html
python scripts/agf.py make page example lessons
python scripts/agf.py make page check chapter.md --pdf B=spec.pdf --conditions
python scripts/agf.py make page chapter.md --out chapter.html
python scripts/agf.py make diagram examples/diagrams/files-transaction.json --format mermaid
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf make page`

Build a teaching page from one text file

`agf make page INPUT --out OUT`

| Option | What it does |
|---|---|
| `INPUT` | The text file of the page |
| `--out OUT` | Write the result to this file |
| `--edition EDITION` | Build this short edition (a block such as `--- en`) instead of the page |
| `--fragment` | Only the body, for a site that has its own frame and styles |
| `--force` | Replace an existing file |
| `--series SERIES` | The series file (default: series.json beside the input) |

### `agf make page check`

Check the drawings, figure numbers and every source

`agf make page check INPUT`

| Option | What it does |
|---|---|
| `INPUT` | The text file of the page |
| `--pdf NAME=FILE` | The PDF of a source; may be repeated |
| `--conditions` | Also print the sentences beside each source that limit it |
| `--series SERIES` | The series file (default: series.json beside the input) |

### `agf make page review`

The Codex CLI compares pages with their sources

`agf make page review PAGE ... --source NAME=FILE`

| Option | What it does |
|---|---|
| `PAGE` | The pages, as text files |
| `--source NAME=FILE` | A document the pages were written from: PDF, HTML, text or program code (repeatable) |
| `--sources-may-be-sent` | You know that the whole text of these documents may go to Codex (OpenAI) |
| `--focus FOCUS` | What to look at first, what is already settled, what is out of scope |
| `--model MODEL` | A model of the Codex CLI (default: the account's default) |
| `--effort {low,medium,high}` | How hard the model thinks: low, medium or high |
| `--timeout TIMEOUT` | Seconds for the whole review (default 1500) |
| `--out OUT` | Also write the compared statements to this file, as JSON |
| `--dry-run` | Check everything and show the prompt; nothing is sent |

### `agf make page site`

Follow every link of a site and list the broken ones

`agf make page site BASE`

| Option | What it does |
|---|---|
| `BASE` | Its address, such as https://name.github.io, or the folder it was built into |
| `--public ADDRESS` | With a folder: links that start with this address belong to the site |
| `--most MOST` | Stop after this many files (default 5000) |
| `--show SHOW` | Show at most this many of each kind (default 40) |

### `agf make page example`

Write a small example to start from

`agf make page example FOLDER`

| Option | What it does |
|---|---|
| `FOLDER` | A new folder |

### `agf make diagram`

Write a Mermaid or draw.io diagram from a short description

`agf make diagram INPUT --format {mermaid,drawio}`

| Option | What it does |
|---|---|
| `INPUT` | JSON that describes the nodes and lines |
| `--format {mermaid,drawio}` | Format of the diagram |
| `--output OUTPUT` | Write the result to this file |

### `agf make diagram validate`

Check a diagram's content

`agf make diagram validate INPUT --format {mermaid,drawio}`

| Option | What it does |
|---|---|
| `INPUT` | The file |
| `--format {mermaid,drawio}` | Format of the diagram |

### `agf make diagram render`

Render a diagram with an installed tool

`agf make diagram render INPUT --format {mermaid,drawio} --output OUTPUT`

| Option | What it does |
|---|---|
| `INPUT` | The file |
| `--format {mermaid,drawio}` | Format of the diagram |
| `--output OUTPUT` | Write the result to this file |
| `--tool TOOL` | The installed program that draws, such as mmdc |
| `--tool-arg TOOL_ARG` | Argument before renderer flags; e.g. the JS entrypoint when --tool is node.exe |
| `--timeout TIMEOUT` | Seconds until it is stopped |
| `--execute` | Run the tool; without this the command is only shown |

### `agf make diagram transitions`

Count the state transitions in a log

`agf make diagram transitions INPUT --state-column STATE_COLUMN`

| Option | What it does |
|---|---|
| `INPUT` | A table with one state in each row |
| `--state-column STATE_COLUMN` | The column with the state |
| `--group-column GROUP_COLUMN` | Independent stream/session column; prevents stitching across groups |
| `--delimiter {comma,tab,pipe}` | comma, tab or pipe |
| `--output OUTPUT` | Write statistics and graph model as JSON; refuse existing output |

### `agf make diagram trace`

Turn a GDB or ftrace log into a diagram

`agf make diagram trace INPUT --format {gdb,ftrace}`

| Option | What it does |
|---|---|
| `INPUT` | The saved log |
| `--format {gdb,ftrace}` | gdb or ftrace |
| `--output OUTPUT` | Write the result to this file |
| `--limit LIMIT` | The most items to show |

### `agf make text compare`

Compare a new part with the finished ones

`agf make text compare NEW --finished FILE_OR_FOLDER`

| Option | What it does |
|---|---|
| `NEW` | The new part |
| `--finished FILE_OR_FOLDER` | The finished parts (repeatable) |
| `--name NAME` | Only these names, separated by commas |
| `--common COMMON` | Leave out names the finished parts use in more sentences than this |
| `--sentences SENTENCES` | How many sentences to show for each name |
| `--limit LIMIT` | The most items to show |
| `--skip SKIP` | Names to leave out |

### `agf make text tone`

Compare the tone with a text the user approved

`agf make text tone TEXTS ... --like APPROVED_TEXT`

| Option | What it does |
|---|---|
| `TEXTS` | The texts to compare |
| `--like APPROVED_TEXT` | A text the user approved |
| `--margin MARGIN` | How many more per 1000 characters count as drift |

### `agf make natural text`

Sentences in a Chinese text that read as machine-written

`agf make natural text FILES ...`

| Option | What it does |
|---|---|
| `FILES` | The texts |
| `--kind KIND` | news, explain, speech, essay or story (default: explain) |
| `--limit LIMIT` | How many sentences to show |
| `--reference FILE` | Compare with your own works instead: the --output of agf make natural learn |

### `agf make natural motion`

The timing of an animation

`agf make natural motion FILE`

| Option | What it does |
|---|---|
| `FILE` | The file |
| `--kind KIND` | A kind of your own --reference (default: vector) |
| `--reference FILE` | Compare with your own works instead: the --output of agf make natural learn |

### `agf make natural voice`

Pauses, speed and pitch of a narration

`agf make natural voice FILE`

| Option | What it does |
|---|---|
| `FILE` | The file |
| `--script SCRIPT` | The text that should be read, for the speed |
| `--heard HEARD` | What speech recognition heard, from templates/voice/listen.py; a misread word exits with 1 |
| `--limit LIMIT` | How many pauses to show |
| `--kind KIND` | A kind of your own --reference (default: narration) |
| `--reference FILE` | Compare with your own works instead: the --output of agf make natural learn |

### `agf make natural page`

Habits of machine-made web pages

`agf make natural page FILE`

| Option | What it does |
|---|---|
| `FILE` | The file |

### `agf make natural vote`

Write a blind vote

`agf make natural vote PAIRS --output OUTPUT`

| Option | What it does |
|---|---|
| `PAIRS` | JSON list of questions with "id", "kind", "people" and "machine"; a side holds text, html, audio or image, and may hold its score |
| `--output OUTPUT` | Write the result to this file |
| `--seed SEED` | Another number shuffles the questions and sides another way |
| `--overwrite` | Replace an existing file |

### `agf make natural tally`

Count the answers of a blind vote

`agf make natural tally KEY --answers NAME=CODE`

| Option | What it does |
|---|---|
| `KEY` | The key file that agf make natural vote wrote |
| `--answers NAME=CODE` | The first voter is the one the others are compared with |

### `agf make natural learn`

Measure a reference from your own works

`agf make natural learn WORKS`

| Option | What it does |
|---|---|
| `WORKS` | JSON lines with "kind", "by", "pair" and "text", "moves" or "file" |
| `--old KIND` | Kinds whose works of people are all old: a habit counts there only when another kind shows it too |
| `--output OUTPUT` | Write the result to this file |
| `--overwrite` | Replace an existing file |

### `agf make film`

Write the plan of a film and list what is still open

`agf make film FOLDER`

| Option | What it does |
|---|---|
| `FOLDER` | The folder of the film |
| `--title TITLE` | Title of the film |

### `agf make film check`

Compare the finished film with its plan

`agf make film check FOLDER`

| Option | What it does |
|---|---|
| `FOLDER` | The folder of the film |
| `--image IMAGE` | A container image with ffmpeg, when it is not installed; it runs without network and is never downloaded |
| `--open-sources` | Open the source of every fact (this uses the network) and look for its quote |

<!-- agf commands: end -->

## Details and known pitfalls

### Films: ask first, check afterwards

```console
python scripts/agf.py make film my-film --title "Give way"
python scripts/agf.py make film check my-film
python scripts/agf.py make film check my-film --image AN_IMAGE_WITH_FFMPEG
```

`agf make film` writes a `film.json` and lists nine questions for the user (what a viewer knows afterwards, for whom, where it goes, length, shape, look, who speaks, captions, what to leave out). Run it again and it lists only the open ones. Drawing, sound and editing use other open-source tools; the order of work is in the [creative guide](../../packs/creative.md) (Chinese).

`beats` in `film.json` is the story: at least three, each saying who does what, what is different because of it, and what moves by itself in the picture.

`agf make film check` compares the finished film with `film.json` and changes nothing:

| What | Stops (exit code 1) | Only mentions |
|---|---|---|
| Plan | Open questions; fewer than three `beats`, or one that does not say what changed | A part where only the camera moves |
| Film file | Length or shape differ from the plan; a format phones cannot play; a local path or an e-mail address in its description fields | Loudness far from what web films use, too loud; black, still or silent parts; a file that must be downloaded whole before it plays |
| Captions (.srt) | Overlapping times; longer than the film; parts a player cannot read | Too fast to read, a line too long, Simplified characters mixed in |
| Facts | No source | A number in the captions that the plan does not have; marked as invented but looks like a real number |
| Materials | No licence or source; no commercial use or no changes allowed; CC BY without the author; files in `materials/` that are not listed | Share-alike; an unknown licence |
| Real people | A living person without their own consent | |

It can run before anything is drawn: without a film file, the plan, captions and materials are still checked. ffmpeg measures the film. When it is not installed, name a container image with `--image`: no network, read-only, nothing is downloaded. With neither, everything else is checked and the exit code is 3. It cannot see whether the film is any good, nor whether a source tells the truth; `not_checked` in the result lists this.

### Teaching pages, diagrams and texts

`agf make text compare` finds the technical names a new text uses (fields, statuses, commands) and shows what the finished parts say about the same name, rarest first; `--name` picks names and `--common` sets when a name is too common to list. It does not decide whether they contradict each other. `agf make text tone` counts twelve habits of machine-written Chinese per 1000 characters and compares them with a text the user approved; a habit at least twice as frequent and `--margin` above it is listed (`DRIFTED`, exit 1); so is a much larger share of bold text (Markdown and HTML marks without headings; bold from a stylesheet is not seen). It does not measure quality. The kinds follow [speak-human-tw](https://github.com/Raymondhou0917/speak-human-tw) and [stop-slop](https://github.com/hardikpandya/stop-slop) (both MIT); the patterns are our own.

`natural` compares a work with works of the same kind made by people and shows how many habits of models it has. `agf make natural text FILE --kind news|explain|speech|essay|story` gives a score from 0 to 100: of 100 works of that kind by people, how many show these habits less. 90 and more returns `WARN`, with the habits, the sentences and the most machine-like part; below 200 Chinese characters there is no score. `agf make natural motion` reads a Lottie file or a list of moves (JSON: `element`, `property`, `start`, `duration`, `easing`) and looks at how much the lengths and the gaps vary. `agf make natural voice` reads 16-bit WAV and shows pauses, breath groups and pitch next to the usual range of people; it gives no score, since readers differ so much that a new set of recordings could not be told apart. With `--heard` (written by `templates/voice/listen.py`) it checks for misread words and returns `MISREAD` with exit code 1, since that is a mistake and not a style; speech recognition mishears too, so listen to those places. It writes a number as 2024 whichever way it was read, so numbers are listed under `listen_yourself` for you to hear. `agf make natural page` runs [Impeccable](https://github.com/pbakaus/impeccable) (Apache-2.0, in a container without network) to find the usual machine-made looks of a page; without the image it returns 3. The score warns and never blocks. **It measures habits and does not prove who made a work**; works of people reach 90 too (`checked.people_at_90`).

`agf make natural vote PAIRS.json --output vote.html` makes a blind test page: two works side by side, which one looks more machine-made; the answers go to `vote.key.json` and are not in the page. `agf make natural tally vote.key.json --answers ME=CODE OTHER=CODE` shows how often each voter was right, how likely that is by guessing, and whether the score agrees with the voter; an AI of another vendor may stand in for a person only after both answered at least 12 questions and agree in 75 percent. `agf make natural learn WORKS.jsonl` measures the reference anew from your own works (every row has `kind`, `by`, `pair` and one of `text`, `moves`, `file`; at least 10 works by people and 10 by models of every kind); `--reference FILE` then compares with it. Where the numbers come from and what they do not show is in [tools.md](../../tools.md) (Chinese).

`agf make page` turns one text file into a single HTML teaching page: a situation, numbered drawings, sections with their sources, easily confused points and questions. Light and dark themes and phone widths are covered, and nothing is loaded from elsewhere. `--edition en` writes a short edition instead, and `--fragment` only the body, for a site with its own frame. `agf make page check` works without a browser: text wider than its box, texts on top of each other, lines through text, overlapping boxes, gaps in the figure numbers, and the limits set in `series.json` (bold passages and sources per section, patterns to avoid); with `--pdf NAME=FILE` every source is compared with its page. Problems give `PROBLEMS` (exit 1). Text widths are estimates, and it cannot tell whether a drawing or a sentence is right. `agf make page example` writes an example chapter. The format is described in [teaching-page.md](../../teaching-page.md).

`agf make page review` asks another vendor's model (Codex CLI) to compare teaching pages with their sources; it takes several pages and several sources (`--source NAME=FILE`: PDF, HTML, plain text or program code). Only these files are put into a temporary folder, the reviewer can only read and has no network, and for every statement it has to give the page and the exact words. The program then looks each quote up itself: on that page (`on-the-page`; for a source without pages the line is given as `line`), on another page (`on-another-page`), or nowhere (`not-found`, listed in `not_counted` and not counted). `to_decide` holds what the reviewer thinks is wrong, `pages_without_a_statement` the pages nobody looked at. When no quote is found, no command printed text of a source, or it did not finish, the status is `NOT_A_REVIEW` (exit 1). **The whole text of the sources is sent**, which many specifications and papers do not allow, so without `--sources-may-be-sent` the answer is `BLOCKED` (5) and nothing goes out; `--dry-run` only shows the prompt. Pages with something that looks like a key or personal data, and projects not in `personal` mode, are not sent either; for a source that was stopped, `blocked` says whether its name or its content was the reason, with the line numbers (`lines`) but never what the line holds. `--focus "what to look at first, what is settled"` is added to the prompt. It checks whether the source says so; whether the page is right is still yours to read.

`agf make diagram` turns a JSON model of a flowchart, sequence or state diagram into diagram source; `--format mermaid` uses `look: neo` by default. The model needs 1–15 nodes, each label 1–12 display characters (not counting `<br/>` line breaks); beyond that, split the diagram or map to short aliases explicitly; nothing is truncated automatically. Flowchart nodes can use `"shape": "decision"` to draw a diamond, and all its outgoing edges need non-empty condition labels; draw.io keeps the diamond too. For other diagram types edit the [diagram templates](../../../templates/diagrams/README.md) directly; there is no separate JSON syntax for them.

`agf make diagram transitions INPUT --state-column NAME [--group-column NAME] [--delimiter comma|tab|pipe] [--output FILE]` computes state transitions first, and `agf make diagram FILE --format mermaid` then draws them. The input must be a UTF-8 delimited table with a unique header, whatever the extension; free-text logs must be normalised explicitly first. Limits are 20 MB, 100,000 records and 15 distinct states; exceeding them is an error. A state must be 1–12 characters; whitespace is not trimmed and states are not merged. Records are taken in file order within each group, and adjacent repeated states are counted; it does not sort by time or infer legality, causality or how long the last state lasted. The output holds the source SHA-256, groups, record count, transition counts and a compatible model; without an output only JSON is returned, and an existing output file is never overwritten.

`agf make diagram validate` recognises the three types above, block / block-beta, timeline, gantt and front matter; it checks only the declaration and reports hints about the neo header, does not parse the full syntax, and does not count nodes or characters in hand-written diagrams. Only `render ... --execute` starts the native tool; `--tool` and repeated `--tool-arg` name the real executable or JS entry, and existing output is kept. Without `mmdc` it reports UNAVAILABLE, and it neither installs it nor falls back to AI-generated images; a successful output still needs a check of meaning and layout. The [diagram examples](../../../examples/diagrams/README.md) and [trace examples](../../../examples/trace/README.md) list what each observes.
