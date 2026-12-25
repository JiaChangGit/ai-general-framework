# agf read

[Back to the 8 commands](../cli.md) · Chinese original: [read.md](../../cli/read.md)

Read a small part of a specification or a large file, check a citation.

```console
python scripts/agf.py read search timeout --root . --glob '*.py' --max-results 12 --max-chars 6000
python scripts/agf.py read lines agf/execution.py --start 1 --end 60 --max-chars 6000
python scripts/agf.py read text examples/research/mini-spec.md --query capacity
python scripts/agf.py read cite spec.pdf --page 375 --quote "in units of 100 milliseconds" --printed 349 --figure 338
python scripts/agf.py read cite spec.pdf --page 368-371 --figure 338 --field CTRATT,MDTS
python scripts/agf.py read cite spec.pdf --list citations.json
python scripts/agf.py read outline spec.pdf --find sanitize
python scripts/agf.py read outline spec.pdf --section 8.1.27.4
python scripts/agf.py read table spec.pdf --figure 338 --field SES,PI
```

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf read info`

Format, size and hash of a document, without its text

`agf read info INPUT`

| Option | What it does |
|---|---|
| `INPUT` | The file |

### `agf read text`

Read chosen pages or lines, or the places where some words stand

`agf read text INPUT`

| Option | What it does |
|---|---|
| `INPUT` | The file |
| `--query QUERY` | Words to look for, in any letter case; in a PDF also over line breaks |
| `--regex` | The query is a regular expression |
| `--pages PAGES` | Pages of a PDF, counted from 1: 686-689 or 2,4-6; a query looks only there |
| `--start-line START_LINE` | First line, counted from 1 |
| `--end-line END_LINE` | Last line |
| `--context CONTEXT` | Lines to show around each place |
| `--limit LIMIT` | The most items to show |
| `--max-chars MAX_CHARS` | The most characters to show |

### `agf read outline`

The sections of a PDF, or the text of one section

`agf read outline INPUT`

| Option | What it does |
|---|---|
| `INPUT` | The file |
| `--level LEVEL` | Show headings down to this level |
| `--find FIND` | Show headings that match this expression, at any level |
| `--section START` | Print the text of the section whose title starts with this, such as 8.1.27.4 |
| `--start START` | With --section: skip this many characters |
| `--max-chars MAX_CHARS` | The most characters to show |
| `--limit LIMIT` | The most items to show |

### `agf read table`

Rows of a table in a PDF, with bits and fields kept together

`agf read table INPUT`

| Option | What it does |
|---|---|
| `INPUT` | The file |
| `--pages PAGES` | Page of the file, counted from 1, or a range such as 208-209 |
| `--figure FIGURE` | Every page that carries this caption, and the pages its table runs on to: 217, or "Table 7-4" |
| `--field FIELD` | Only rows that define these fields, such as SES,PI or "Memory Space Enable" |
| `--width WIDTH` | Longest text shown for a row |

### `agf read cite`

Check a quote with its page and figure number

`agf read cite INPUT`

| Option | What it does |
|---|---|
| `INPUT` | The file |
| `--page PAGE` | Page of the file, counted from 1, or a range such as 147-149 |
| `--section SECTION` | Section number, such as 7.5.1.2.1: compared with the bookmarks, and enough without --page |
| `--quote QUOTE` | Text copied word for word; ... leaves text out |
| `--printed PRINTED` | The page number printed on that page |
| `--figure FIGURE` | Figure number, or "Table 3" |
| `--field NAMES` | Field names that must stand on the cited pages, separated by commas; tells which page defines them |
| `--list FILE` | JSON list of {page, section, quote, printed, figure, fields, document}; only problems are printed |
| `--conditions` | Also print the sentences around each quote that limit it (if, unless, only, permitted, ...), to compare with your own text |

### `agf read quotes`

Look up the quotes of another model's findings in the files

`agf read quotes ANSWER.json ...`

| Option | What it does |
|---|---|
| `ANSWER.json` | A list of findings, each with a file (or chapter) and a quote, or with several of them in a list |
| `--root ROOT` | The folder that the file names start from |

### `agf read names`

Abbreviations with more than one full name

`agf read names SOURCE ...`

| Option | What it does |
|---|---|
| `SOURCE` | The documents to learn the names from: PDF, HTML or text |
| `--page FILE` | Also show which full name this page uses (repeatable) |

### `agf read diff`

What changed between two versions of a document

`agf read diff BEFORE AFTER`

| Option | What it does |
|---|---|
| `BEFORE` | The older version |
| `AFTER` | The newer version |
| `--limit LIMIT` | The most items to show |
| `--max-chars MAX_CHARS` | The most characters to show |

### `agf read lines`

Read some lines of a file

`agf read lines PATH`

| Option | What it does |
|---|---|
| `PATH` | The file or folder |
| `--start START` | First line, counted from 1 |
| `--end END` | Last line |
| `--max-chars MAX_CHARS` | The most characters to show |
| `--max-lines MAX_LINES` | The most lines to show |
| `--encoding ENCODING` | Encoding of the file (default: UTF-8) |

### `agf read search`

Search source files, with a bounded result

`agf read search PATTERN`

| Option | What it does |
|---|---|
| `PATTERN` | The words or regular expression to look for |
| `--root ROOT` | The folder to search |
| `--glob GLOB` | Only files with names like this, such as *.c |
| `--max-results MAX_RESULTS` | The most places to show |
| `--max-chars MAX_CHARS` | The most characters to show |

### `agf read bytes`

A number at an offset of a binary file

`agf read bytes INPUT OFFSET SIZE`

| Option | What it does |
|---|---|
| `INPUT` | Saved regular file, any extension; opened read-only |
| `OFFSET` | Byte offset in the file; decimal or 0x hexadecimal |
| `SIZE` | 1 to 64 bytes, interpreted as one unsigned integer |
| `--endian {little,big}` | Byte order: little or big |

### `agf read bits`

Some bits of a binary file

`agf read bits INPUT OFFSET BIT_OFFSET NUM_BITS`

| Option | What it does |
|---|---|
| `INPUT` | Saved regular file, any extension; opened read-only |
| `OFFSET` | Byte offset in the file; decimal or 0x hexadecimal |
| `BIT_OFFSET` | 0 to 7; bit 0 is the first byte's LSB |
| `NUM_BITS` | 1 to 64, little-endian and LSB-first |

### `agf read dump`

A hex dump of a range

`agf read dump INPUT OFFSET LENGTH`

| Option | What it does |
|---|---|
| `INPUT` | Saved regular file, any extension; opened read-only |
| `OFFSET` | Byte offset in the file; decimal or 0x hexadecimal |
| `LENGTH` | 1 to 4096 bytes; raw dump has no byte order |

<!-- agf commands: end -->

## Details and known pitfalls

### Sources and files

`agf read search` uses the existing ripgrep; by default matched text is capped at 16,000 characters in total, adjustable with `--max-chars`; paths and JSON wrapping do not count. `text_truncated` means a single hit's text is incomplete, and `capture_truncated` means the underlying output was cut; when overlong lines leave no complete match to parse it returns an error rather than reporting no results. `agf read lines` reads only stored regular files, refuses devices, pipes and folders, and computes SHA-256 over the same opened file. The excerpt limit does not cap memory when reading long lines or the I/O for the whole-file hash; this is not resource isolation.

`agf read text` reads part of a document: `--pages 686-689` (or `2,4-6`) reads those pages of a PDF, and `--query "timer expires"` lists every place where the words stand with their surroundings; `matching_pages` names the pages, `printed` is the number the page itself shows when it differs, and `--regex` takes the query as a regular expression. In a PDF the words are also found over a line break, in any letter case. PDFs are read with poppler's `pdftotext` and `pdfinfo`, or with the optional pypdf when those are missing; with neither the status is `UNAVAILABLE`. `inspect` reports only the number of pages and the hash, and extracts no text. For web pages, use the host's own web tool: since 2026-12-15 the framework no longer has `source fetch`, since every host has one and the framework's own went unused (item 18 of the [inventory](../../../studies/records/inventory-2026-12-15.md), Chinese).

A quote needs at least 20 characters. From 10 Chinese characters on it also counts, when no other page of the document has it: official documents often repeat a sentence. When the text of the PDF came from OCR (the file names an OCR program, or one picture covers the page), the result has `text_from_ocr`: compare the picture of the page by eye before you call a quote wrong.

`agf read cite` checks citations against a PDF: whether the quote appears verbatim on that page, whether the printed page number is right, whether the figure or table caption is on that page, and when not, which page it is really on. `--page` is the file's page (the first page is 1), which often differs from the number printed on the page. `--page` also takes a range such as `147-149`. `--section 7.5.1` uses the PDF's bookmarks to check that the pages belong to that section; without `--page` the section's own pages are searched (needs the optional pdfminer.six). A place cited without a quote is checked with `--figure` or `--field`; when a field name is not on those pages, the result names the page that defines it, and `place_only` counts the citations whose place alone was checked. `--list` checks a JSON list at once, each item with `page` (or `pdf_page`) and `quote`, optionally `printed` (or `printed_page`), `figure`, `fields` and `document`; only problems are listed, and items whose `document` points to another file are skipped and counted separately. Status is `MATCH` (exit 0), `MISMATCH` (1) or `UNAVAILABLE` (3: neither `pdftotext` nor pypdf; nothing is installed automatically). Differences in spaces, line breaks, end-of-line hyphenation and quote shapes do not count as errors; a sentence continuing onto the next page counts as right; `...` means something was skipped, and the parts must appear in the original order on the same page. Captions are recognised in forms such as `Figure 3:`, `Fig. 3`, `Table A-1`, `圖 3` and `表 2`; a long table missing its caption on a page or two in the middle still counts as the same table, but continuation pages after the last caption are reported as not on that page. An 870-page spec takes about 5 seconds. It does not judge whether a quote supports a claim; it does not report when no printed page number can be found; pages without a text layer (scans) are reported as needing a check by eye. `--conditions` also lists, for each quote, the sentences from three before to four after it that carry a condition (if, unless, only, permitted, ...), to compare with your own text; when the quoted sentence ends with a colon ("the following conditions are met:"), the list after it is shown too; it only lists them and does not decide whether you left one out.

`agf read outline` uses the bookmarks of a PDF as its section tree: `--level` sets the depth, `--find` searches titles with a regular expression, and `--section` prints only that section (cut from its heading to the next one of the same level, without running headers, for which only 40 pages on each side are compared, so a header that stands in one chapter only may stay; it also works when the heading's number is missing from the text layer). When the number printed on a page differs from the page of the file, both are shown, such as `(p. 195, printed 169)`; a citation needs the printed one. `agf read table` reads a table from the lines drawn on the page: the last cell of each row is the content, and the cells before it form a path such as `331:328 > O > O > R > 29`; a table inside a cell carries the outer row, and `-` is an empty cell. `--field` lists only rows that define those fields, by abbreviation (`SES`) or full name (`"Memory Space Enable"`); `--figure` takes every page that carries the caption (`"Table 7-4"` for a table), follows a long table whose caption is printed only once until its heading row stops repeating, and returns in `before` the text between the section heading and the figure: the condition for the whole table is often stated only there. Both need the optional pdfminer.six (MIT) and answer `UNAVAILABLE` (3) without it; nothing is installed. A PDF without bookmarks gives `NO_OUTLINE`, a table without drawn lines or a scan `NO_TABLE` (both 1): look at the page. On two NVMe specifications (870 and 177 pages) all 27 bit fields kept from S24 match their own number; all 870 pages take about 45 seconds, one page less than a second.

To lower the risk of large or repetitive data exhausting resources, text sources are limited to 50 MB and 50,000 lines, HTML additionally to 50,000 text units; one PDF selection may not exceed 50,000 pages, and extracted text may not exceed 20 million characters in total. Exceeding a limit is an explicit error, and unread content is never presented as a complete result; shrink the file or select PDF pages, or use `agf read lines` when the line numbers are known. A `agf read diff` between different sources is further limited to 10,000 units on both sides combined and a product of counts of at most 4 million; identical normalised content can be compared directly. When over the limit, narrow the local comparison first. The output `--limit` is not a limit on run time or memory. A PDF parser may still use many resources before extracting a single page; these limits are not isolation.

### Binary files

`binary` needs only the standard library and reads stored files read-only, whatever the extension. Run the steps below in the framework root; in a configured project use the CLI path listed in `.agf/managed/agf-cli.md`. `offset` is the position in bytes from the start of the file; integer arguments may be decimal or `0x` hexadecimal.

First create an 8-byte teaching file; this only creates synthetic data and refuses to overwrite an existing file. The whole block can be pasted into PowerShell or a Linux shell:

```console
python -c "from pathlib import Path
p = Path('.agf/artifacts/bin-demo.bin')
p.parent.mkdir(parents=True, exist_ok=True)
with p.open('xb') as f:
    f.write(bytes.fromhex('34 12 AB 80 01 FF 00 41'))"
```

Then read two bytes, read a field that crosses bytes, and look at the full raw layout:

```console
python scripts/agf.py read bytes .agf/artifacts/bin-demo.bin 0x0 2
python scripts/agf.py read bits .agf/artifacts/bin-demo.bin 0x3 7 2
python scripts/agf.py read dump .agf/artifacts/bin-demo.bin 0 8
python scripts/agf.py read bytes .agf/artifacts/bin-demo.bin 0 2 --endian big
```

The first result is `value_hex: "0x1234"`, `value_decimal: "4660"`; the second reads 2 bits starting at bit 7 of the first byte of `80 01`, giving `0x3` / `"3"`. The last one switches explicitly to big-endian and gives `0x3412` / `"13330"`. Each line of `dump_lines` holds the offset, up to 16 bytes of hex and the printable ASCII; control characters are shown as `.`, and the raw data is not changed.

| Command | Range and meaning |
|---|---|
| `agf read bytes FILE OFFSET SIZE [--endian little\|big]` | 1–64 bytes at once as an unsigned integer; little-endian by default |
| `agf read bits FILE OFFSET BIT_OFFSET NUM_BITS` | `BIT_OFFSET` 0–7, `NUM_BITS` 1–64; always little-endian / LSB-first, spanning at most 9 bytes |
| `agf read dump FILE OFFSET LENGTH` | 1–4096 bytes of raw hex/ASCII; no byte-order conversion |

Little-endian means the low byte comes first; LSB-first means counting starts from the lowest bit. These are two separate conventions: a big-endian file does not tell you where bit 0 is. When you have only a field name, a hardware address or signed / MSB numbering, check the spec against the file first rather than guessing arguments. Larger files can be read in pieces without scanning the whole file first.

Successful values include `raw_hex`, `value_hex`, the decimal string `value_decimal` and the actual `byte_order`; bits also list the bit order, start and width. Shared information includes the requested and obtained bytes, the size at open time and `range_sha256`, computed only over the piece actually read; it is not a whole-file hash and does not prove the source had no concurrent change. Decimals in JSON are strings, keeping values beyond normal JavaScript integer precision.

Negative values, zero lengths, values over the limit, or `offset + length` beyond a signed 64-bit file position are refused before reading. When `bytes`/`bits` run short at the end of the file they return ERROR with a non-zero exit code and no fake value; `dump` returns the lines read, `PARTIAL` and the requested and obtained lengths, with exit code 1. Changing the demo above to `dump ... 0 16` gives a partial result of 8 of 16 bytes; callers must check the status and exit code. Missing files, unreadable files and ordinary operation errors are non-zero; argument parsing errors use the standard help and error output.

The file is checked to be regular both before and after opening, and on POSIX systems a non-blocking flag is added where available, so a file swapped for a FIFO (named pipe) does not hang; symlinks to regular files still follow the system's normal reading behaviour. Virtual or network file systems may also present regular files, and a type check does not prove the content is a static snapshot. This is not a sandbox, and it does not guarantee isolation from races or special paths on every file system. Without `python`, use the installed `python3` or Windows `py -3`; no interpreter is installed automatically. Byte-order semantics follow [Python `int.from_bytes`](https://docs.python.org/3/library/stdtypes.html#int.from_bytes), and file operations follow [Python `os`](https://docs.python.org/3/library/os.html).
