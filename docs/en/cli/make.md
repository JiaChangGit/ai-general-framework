# agf make

[Back to the 8 commands](../cli.md) · Chinese original: [make.md](../../cli/make.md)

Make a teaching page, a diagram, a text or a film, and check it.

```console
python scripts/agf.py make text compare new.md --finished chapters/
python scripts/agf.py make text tone new.md --like approved.md
python scripts/agf.py make natural text new.md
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

Build teaching pages from a folder of Markdown and drawings (VitePress, D2)

`agf make page FOLDER`

| Option | What it does |
|---|---|
| `FOLDER` | The folder with the pages, from agf make page example |
| `--out OUT` | Where the finished site goes (default: .vitepress/dist in the folder) |
| `--base /PATH/` | The path the site gets on its server, such as /project/ on GitHub Pages; ./ makes pages that open from the folder without a server |

### `agf make page check`

Compare every source on the pages with its PDF

`agf make page check INPUT`

| Option | What it does |
|---|---|
| `INPUT` | One page, or the folder with all of them |
| `--pdf NAME=FILE` | The PDF of a source; may be repeated |
| `--conditions` | Also print the sentences beside each source that limit it |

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

List the broken links of a site (lychee)

`agf make page site BASE`

| Option | What it does |
|---|---|
| `BASE` | Its address, such as https://name.github.io, or the folder it was built into |
| `--public ADDRESS` | With a folder: links that start with this address belong to the site |
| `--outside` | Also open the links to other sites |
| `--show SHOW` | Show at most this many of each kind (default 40) |

### `agf make page example`

Write a small example to start from

`agf make page example FOLDER`

| Option | What it does |
|---|---|
| `FOLDER` | A new folder |

### `agf make page steps`

Write a page that shows a recorded run one step at a time

`agf make page steps FOLDER`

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
| `--limit LIMIT` | How many sentences to show |

### `agf make natural motion`

The timing of an animation

`agf make natural motion FILE`

| Option | What it does |
|---|---|
| `FILE` | The file |

### `agf make natural voice`

Misread words, pauses and speed of a narration

`agf make natural voice FILE`

| Option | What it does |
|---|---|
| `FILE` | The file |
| `--script SCRIPT` | The text that should be read, for the speed |
| `--heard HEARD` | What speech recognition heard, from templates/voice/listen.py; a misread word exits with 1 |
| `--limit LIMIT` | How many pauses to show |

### `agf make natural page`

Habits of machine-made web pages

`agf make natural page FILE`

| Option | What it does |
|---|---|
| `FILE` | The file |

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

`natural` points at the places in a work that look machine-made and gives no score: in the blind vote of 2026-12-22 the score did not agree with what the user felt, and texts rewritten to lower it did not read better. `agf make natural text` lists the sentences with three habits ("not … but …", lists of three or more, quotation marks for emphasis; next to works by people, models showed these clearly more often) and two mistakes (`WARN`): half-width punctuation between Chinese characters, and two colons in one sentence. `agf make natural motion` reads a Lottie file or a list of moves (JSON: `element`, `property`, `start`, `duration`, `easing`) and names the length and the pause used most and the moves that start together. `agf make natural voice` reads a 16-bit WAV and lists every pause and the speed; with `--heard` (what `templates/voice/listen.py` heard) it compares the words, and one that sounds different gives `MISREAD` and exit code 1, because that is a mistake and not a style; the listener mishears too, so listen to those places. Numbers always come back as "2024", whether read as a year or an amount, so they are listed under `listen_yourself`. `agf make natural page` uses [Impeccable](https://github.com/pbakaus/impeccable) (Apache-2.0, container, no network) to find common looks of machine-made pages; without the image it exits with 3. A habit never blocks; **it does not prove who made the work**, people write like this too.

`agf make page FOLDER` turns a folder of Markdown and drawings into a site: [VitePress](https://vitepress.dev/) makes the pages and [D2](https://d2lang.com/) draws the figures. Light and dark themes and phone widths are covered, and nothing is loaded from elsewhere. The first use downloads both tools (fixed versions, kept only when the checksum on the list matches); without a recent Node.js on the computer it downloads one for AGF alone. `--base /PROJECT/` is for GitHub Pages, and `--base ./` makes pages that open without a server. An `--out` folder that holds something else stops the build, because VitePress empties it first. The folder's own configuration is run, so use it only for folders you trust.

`agf make page check` compares every source with its PDF: section, page, caption of a figure or table, and the words in `<!-- -->`. A source it cannot read is listed. Something wrong gives `PROBLEMS`, a source without a PDF `INCOMPLETE` (both exit 1); without text from the PDF it never says that all is well. It cannot tell whether a figure or a sentence means the right thing. `agf make page example` writes a small site to change. The format is described in [teaching-page.md](../../teaching-page.md) (Chinese).

`agf make page steps` writes a page that is read with a Next button: a small program really runs once, every step is kept in `steps.json`, and the page plays it back. `python record.py --check` compares what is kept with a new run; `node walk.mjs .` goes through every step at three widths (it needs Node.js 22 or later and Chrome or Chromium; without a browser it says that nothing was checked, which is no pass).

`agf make page site` finds broken links and missing anchors with [lychee](https://lychee.cli.rs/) and lists the pages that no other page links to. It takes a built folder or an address; for an address it reads every page of `sitemap.xml`, and without that file only the first page, with `INCOMPLETE`. Links to other sites are followed only with `--outside`.

`agf make page review` asks another vendor's model (Codex CLI) to compare teaching pages with their sources; it takes several pages and several sources (`--source NAME=FILE`: PDF, HTML, plain text or program code). Only these files are put into a temporary folder, the reviewer can only read and has no network, and for every statement it has to give the page and the exact words. The program then looks each quote up itself: on that page (`on-the-page`; for a source without pages the line is given as `line`), on another page (`on-another-page`), or nowhere (`not-found`, listed in `not_counted` and not counted). `to_decide` holds what the reviewer thinks is wrong, `pages_without_a_statement` the pages nobody looked at. When no quote is found, no command printed text of a source, or it did not finish, the status is `NOT_A_REVIEW` (exit 1). **The whole text of the sources is sent**, which many specifications and papers do not allow, so without `--sources-may-be-sent` the answer is `BLOCKED` (5) and nothing goes out; `--dry-run` only shows the prompt. Pages with something that looks like a key or personal data, and projects not in `personal` mode, are not sent either; for a source that was stopped, `blocked` says whether its name or its content was the reason, with the line numbers (`lines`) but never what the line holds. `--focus "what to look at first, what is settled"` is added to the prompt. It checks whether the source says so; whether the page is right is still yours to read.

`agf make diagram` turns a JSON model of a flowchart, sequence or state diagram into diagram source; `--format mermaid` uses `look: neo` by default. The model needs 1–15 nodes, each label 1–12 display characters (not counting `<br/>` line breaks); beyond that, split the diagram or map to short aliases explicitly; nothing is truncated automatically. Flowchart nodes can use `"shape": "decision"` to draw a diamond, and all its outgoing edges need non-empty condition labels; draw.io keeps the diamond too. For other diagram types edit the [diagram templates](../../../templates/diagrams/README.md) directly; there is no separate JSON syntax for them. mermaid-cli makes the picture: `mmdc -i FILE.mmd -o FILE.svg`; meaning and layout still have to be looked at. The [diagram examples](../../../examples/diagrams/README.md) list what they observe.
