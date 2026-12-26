"""agf make page: a folder of Markdown becomes teaching pages, and every source on them is compared with its document.

VitePress builds the pages and D2 draws the figures from text; templates/site is a plain VitePress project that also builds without
AGF. What is AGF's own is the check of the sources, which neither of them has. The way to write is in docs/teaching-page.md.

Until 2026-12-26 AGF had a page format, a drawing language and a builder of its own here (700 lines)."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess

from . import outside
from .common import AgfError, read_json, write_text

TEMPLATE = Path(__file__).resolve().parents[1] / "templates/site"
STEPS = TEMPLATE.parent / "steps"
NODE = ((20, 19), (22, 12))  # VitePress 2: 20.19 or later in the 20.x line, or anything from 22.12 on
SOURCES = "sources.json"
# - 範例規格 1.0 §2.1 圖 4 第 3-4 頁：what to look for <!-- words on that page -->
PLACE = re.compile(r"(?:§\s*(?P<section>[\w.-]*\w))|(?:(?P<kind>圖|表|Figure|Fig\.?|Table)\s*(?P<number>[0-9A-Z](?:[0-9A-Za-z.-]*[0-9A-Za-z])?))"
                   r"|(?:第\s*(?P<a>\d+)(?:\s*[-–~至到]\s*(?P<b>\d+))?\s*頁)|(?:pp?\.\s*(?P<c>\d+)(?:\s*[-–]\s*(?P<d>\d+))?)", re.I)
BLOCK = re.compile(r"^:::\s*details\s+.*(?:原文|出處|source|where to read)", re.I)
FALLBACK = ',"Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif'  # D2 brings letters of its own, and none for Chinese


# ---- building -----------------------------------------------------------------------------------------------------

def _run(words: list[str], folder: Path, what: str, seconds: int = 900, **settings: str) -> str:
    try:
        done = subprocess.run(words, cwd=folder, env=outside.environment(**settings), stdin=subprocess.DEVNULL, capture_output=True, timeout=seconds)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AgfError(f"{what} did not finish: {exc}") from exc
    said = re.sub(r"\x1b\[[0-9;]*m", "", (done.stdout + done.stderr).decode("utf-8", "replace")).strip()
    if done.returncode:
        said = "\n".join(line for line in said.splitlines() if not re.match(r"\s+at ", line))  # where in its own code it stopped helps nobody
        raise AgfError(f"{what} stopped with {done.returncode}:\n{said[-2000:]}")
    return said


def _npm(node: Path) -> Path | None:
    """npm as a JavaScript file: on Windows `npm` itself is a batch file, which is not started here."""
    found = shutil.which("npm")
    places = [node.parent / "node_modules/npm/bin/npm-cli.js", node.parent.parent / "lib/node_modules/npm/bin/npm-cli.js", *([Path(found).resolve()] if found else [])]
    return next((place for place in places if place.name == "npm-cli.js" and place.is_file()), None)


def _node() -> tuple[str, str]:
    """(node, npm-cli.js): the ones of this computer when they are new enough, else a copy of AGF's own."""
    if found := shutil.which("node"):
        try:
            said = subprocess.run([found, "--version"], capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            said = ""
        version = tuple(int(part) for part in re.findall(r"\d+", said)[:2])
        npm = _npm(Path(found).resolve())
        if npm and version and (version >= NODE[1] or version[0] == NODE[0][0] and version >= NODE[0]):
            return found, str(npm)
    own = Path(outside.program("node"))
    return str(own), str(_npm(own))


def draw(folder: Path) -> list[str]:
    """Every NAME.d2 becomes NAME.svg beside it; a file whose name starts with _ is a piece that others use."""
    drawn, folder = [], folder.resolve()
    for source in sorted(folder.rglob("*.d2")):
        if source.name.startswith("_") or {"node_modules", ".vitepress"} & set(source.relative_to(folder).parts):
            continue
        target = source.with_suffix(".svg")
        if target.is_symlink() or target.exists() and b"data-d2-version=" not in target.read_bytes():
            raise AgfError(f"{target.relative_to(folder)} was not drawn by D2, and {source.name} would replace it; give one of the two another name.")
        _run([outside.program("d2"), str(source), str(target)], source.parent, f"D2, {source.relative_to(folder)},", 120)
        text = target.read_text(encoding="utf-8")
        # In a rule the name of the font gets others behind it; where the font itself is defined (src:) the name stays alone.
        text = re.sub(r"\{([^{}]*)\}", lambda rule: rule[0] if "src:" in rule[1] else re.sub(r"(font-family:\s*\"?d2-[\w-]+\"?)", rf"\1{FALLBACK}", rule[0]), text)
        target.write_text(text, encoding="utf-8", newline="\n")
        drawn.append(target.relative_to(folder).as_posix())
    return drawn


def _site(given: str) -> Path:
    folder = Path(given).resolve()
    if not (folder / ".vitepress").is_dir() or not (folder / "package-lock.json").is_file():
        raise AgfError(f"{given} is not a VitePress folder with a package-lock.json. `agf make page example FOLDER` writes one to start from.")
    return folder


def _prepare(folder: Path, node: str, npm: str) -> bool:
    """Install exactly what package-lock.json names, each compared with its checksum by npm; no package runs a script of its own."""
    lock = hashlib.sha256((folder / "package-lock.json").read_bytes()).hexdigest()
    mark = folder / "node_modules/.agf-lock"
    if mark.is_file() and mark.read_text() == lock:
        return False
    _run([node, npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], folder, "npm ci", npm_config_update_notifier="false")
    mark.write_text(lock)
    return True


def _version(folder: Path) -> str:
    return read_json(folder / "package-lock.json").get("packages", {}).get("node_modules/vitepress", {}).get("version", "?")


def build(args) -> dict:
    folder = _site(args.folder)
    out = Path(args.out or folder / ".vitepress/dist").resolve()
    if folder.is_relative_to(out):
        raise AgfError(f"{out} holds the pages themselves, and VitePress empties the folder it writes to; nothing was built.")
    # hashmap.json is the last file that VitePress writes: an index.html alone could be anybody's work (review 2026-12-26).
    earlier = (out / "hashmap.json").is_file() and not any((out / name).exists() for name in ("package.json", ".vitepress", ".git", "src"))
    if (args.out or out != folder / ".vitepress/dist") and out.exists() and not earlier and any(out.iterdir()):
        raise AgfError(f"{out} holds something else than a site that VitePress made, and VitePress empties the folder it writes to; nothing was built.")
    try:
        drawn, (node, npm) = draw(folder), _node()
    except outside.Unavailable as exc:
        return outside.unavailable(exc)
    fetched = _prepare(folder, node, npm)
    _run([node, str(folder / "node_modules/vitepress/bin/vitepress.js"), "build", str(folder), "--outDir", str(out), *(["--base", args.base] if args.base else [])], folder, "VitePress")
    ours, theirs = _version(TEMPLATE), _version(folder)
    pages = [path.relative_to(out).as_posix() for path in sorted(out.rglob("*.html"))]
    return {"status": "BUILT", "out": str(out), "pages": pages, "drawings": drawn, "vitepress": theirs, **({"packages_installed": True} if fetched else {}),
            **({"other_version": f"AGF now comes with VitePress {ours}: copy package.json and package-lock.json from templates/site when that is newer."} if ours != theirs else {}),
            "next_steps": [f"agf make page check {args.folder}", f"agf make page site {out}{' --public https://HOST' + args.base.rstrip('/') if (args.base or '').startswith('/') else ''}",
                           f"cd {folder} && {node} node_modules/vitepress/bin/vitepress.js dev"],
            "limitation": "Nobody has looked at the pages yet. Look at every figure once in a wide and once in a narrow window: D2 places the boxes, it does not know whether the figure is right."}


def _start(target: Path, template: Path) -> list[str]:
    files = {target / (".gitignore" if name.name == "gitignore" else name): path for path in sorted(template.rglob("*"))
             if (name := path.relative_to(template)) and path.is_file() and not {"node_modules", "dist", "cache", "__pycache__"} & set(name.parts)}
    if there := [str(name) for name in files if name.exists() or name.is_symlink()]:
        raise AgfError(f"Nothing was written, because these files are already there: {', '.join(there)}")
    return [str(write_text(name, path.read_text(encoding="utf-8"))) for name, path in files.items()]


def example(args) -> dict:
    """A small site with one chapter, one figure and one source, to start from."""
    return {"status": "CREATED", "files": _start(Path(args.folder), TEMPLATE), "next_steps": [f"agf make page {args.folder}"]}


def steps(args) -> dict:
    """A page that shows a recorded run one step at a time. How to make one: docs/step-page.md."""
    return {"status": "CREATED", "files": _start(Path(args.folder), STEPS),
            "next_steps": [f"cd {args.folder}", "python record.py", "python -m http.server --bind 127.0.0.1 8000", "node walk.mjs ."]}


# ---- the sources --------------------------------------------------------------------------------------------------

def _line(text: str, names: list[str]) -> dict | str | None:
    """One line of a page as a source; a text says why it cannot be read; None: it is something else."""
    item = re.match(r"\s*[-*]\s+(.*)", text)
    name = next((name for name in names if item and item[1].startswith(name)), None)
    if not name:
        return None
    words = re.search(r"<!--\s*(.*?)\s*-->", item[1])
    place, colon, look = re.sub(r"<!--.*?-->", "", item[1])[len(name):].partition("：" if "：" in item[1] else ": ")
    found: dict = {"source": name, "section": "", "figure": "", "pages": None, "look": look.strip(), "words": words[1] if words else ""}
    for match in PLACE.finditer(place):
        if match["section"]:
            found["section"] = match["section"]
        elif match["kind"]:
            found["figure"] = f"{'Table' if match['kind'].lower() in ('表', 'table') else 'Figure'} {match['number']}"
        else:
            first = int(match["a"] or match["c"])
            found["pages"] = (first, int(match["b"] or match["d"] or first))
    rest = re.sub(r"[\s,，、()（）]", "", PLACE.sub("", place))
    if rest or not found["pages"] or found["pages"][0] > found["pages"][1] or not colon:
        return f"a source reads \"- {name} §2.1 表 4 第 3-4 頁：去看什麼 <!-- 那一頁的一段原文 -->\"" + (f"; {rest!r} was not understood" if rest else "; it needs a page and a colon")
    return found


def _read(path: Path, names: list[str]) -> tuple[list[dict], list[dict], list[str]]:
    """(sources, findings, sections without a source) of one page."""
    found, wrong, bare, section, inside, code = [], [], [], None, False, None
    for number, text in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        fence = re.match(r"\s*(?:[-*>]\s+)*(`{3,}|~{3,})(.*)", text)
        if code:  # it ends at the same sign, at least as often, with nothing behind it
            code = None if fence and fence[1][0] == code[0][0] and len(fence[1]) >= len(code[0]) and not fence[2].strip() else code
            continue
        if fence and not (fence[1][0] == "`" and "`" in fence[2]):
            code = fence[1], number
            continue
        if text.startswith("## "):
            section = text[3:].strip()
            bare.append(section)
        inside = bool(BLOCK.match(text)) or inside and not re.match(r":::\s*$", text)
        source = _line(text, names)
        if isinstance(source, dict):
            found.append({"file": path, "line": number, **source})
            if section in bare:
                bare.remove(section)
        elif source or inside and re.match(r"\s*[-*]\s", text):
            wrong.append({"file": path, "line": number, "kind": "source-unreadable", "message": source or f"this source starts with no name from {SOURCES}"})
        if re.search(r"!\[\s*\]\(", text):
            wrong.append({"file": path, "line": number, "kind": "figure", "message": "a figure needs words in ![...] that say what it shows, for those who cannot see it"})
    if code:
        wrong.append({"file": path, "line": code[1], "kind": "source-unreadable", "message": "this block of code never ends, so nothing below it was read"})
    return found, wrong, bare


def compare(items: list[dict], sources: dict, files: dict[str, Path], conditions: bool = False) -> tuple[list[dict], dict, dict]:
    """Every source with its document: findings, the limiting sentences beside each place, and what was not compared."""
    from . import citations
    found, limits, skipped = [], {}, {}
    for name in sorted({item["source"] for item in items}):
        mine = [item for item in items if item["source"] == name]
        if name not in files:
            skipped[name] = f"{len(mine)} places, no PDF given"
            continue
        offset = sources[name].get("offset", 0)
        wanted = [{"page": tuple(number + offset for number in item["pages"]), "quote": item["words"], "figure": item["figure"], "section": item["section"]} for item in mine]
        try:
            compared = citations.check(files[name], wanted, offset)
        except citations.NoReader as exc:
            skipped[name] = str(exc)
            continue
        if compared["sections_not_compared"]:
            skipped[f"{name}, sections"] = compared["sections_not_compared"]
        for item, result in zip(mine, compared["citations"]):
            found += [{"file": item["file"], "line": item["line"], "kind": f"source-{problem['kind']}", "message": problem["message"]} for problem in result["problems"]]
            if item["figure"] and not item["words"]:
                found.append({"file": item["file"], "line": item["line"], "kind": "source-words", "message": "only the place was compared; add words of that page in <!-- -->"})
        if conditions:
            for item, near in zip(mine, citations.limits(files[name], wanted)):
                limits[f"{item['file'].name} line {item['line']}: {item['look']}"] = near
    return found, limits, skipped


def check(args) -> dict:
    given = Path(args.input).resolve()
    if not given.exists():
        raise AgfError(f"No such page or folder: {args.input}")
    folder = given if given.is_dir() else next((place for place in given.parents if (place / SOURCES).is_file()), given.parent)
    chapters = [given] if given.is_file() else [path for path in sorted(given.rglob("*.md")) if not {"node_modules", ".vitepress"} & set(path.relative_to(given).parts)]
    listed = folder / SOURCES
    sources = read_json(listed) if listed.is_file() else {}
    if not isinstance(sources, dict) or not all(isinstance(item, dict) and set(item) <= {"file", "offset"} and type(item.get("offset", 0)) is int for item in sources.values()):
        raise AgfError(f'{listed} is an object such as {{"範例規格 1.0": {{"file": "example-spec.pdf", "offset": 0}}}}; offset: how many pages the file runs ahead of the printed numbers')
    files = {name: path for name, item in sources.items() if item.get("file") and (path := folder / item["file"]).is_file()}
    for pair in args.pdf:
        name, equals, value = pair.partition("=")
        if not equals or name not in sources or not Path(value).is_file():
            raise AgfError(f"--pdf takes NAME=FILE with a name from {SOURCES} and an existing PDF, not {pair!r}")
        files[name] = Path(value)
    items, findings, bare = [], [], {}
    for path in chapters:
        found, wrong, alone = _read(path, sorted(sources, key=len, reverse=True))
        items, findings = items + found, findings + wrong
        bare |= {path.name: alone} if alone and found else {}
    wrong, limits, skipped = compare(items, sources, files, args.conditions)
    findings = [{**item, "file": os.path.relpath(item["file"], folder)} for item in sorted(findings + wrong, key=lambda item: (str(item["file"]), item["line"]))]
    return {"status": "PROBLEMS" if findings else "INCOMPLETE" if skipped or not items else "CLEAN", "findings": findings, "pages": len(chapters), "sources": len(items),
            **({"not_compared": skipped} if skipped else {}), **({"sections_without_a_source": bare} if bare else {}), **({"conditions": limits} if limits else {}),
            "_exit_code": 1 if findings or skipped or not items else 0,
            "limitation": "A source that matches shows that the words are on the page, not that the text says what they mean."}


def register(subparsers) -> None:
    group = subparsers.add_parser("page", help="Build teaching pages with VitePress and D2 from a folder of Markdown, and check their sources")
    commands = group.add_subparsers(dest="page_operation", required=True)
    item = commands.add_parser("build", help="Draw the figures and build the site; this runs the settings of that folder, so only build one you trust")
    item.add_argument("folder")
    item.add_argument("--out", help="Where the finished site goes (default: .vitepress/dist in the folder)")
    item.add_argument("--base", metavar="/PATH/", help="The path the site gets on its server, such as /project/ on GitHub Pages; ./ makes pages that open from the folder without a server")
    item.set_defaults(func=build)
    item = commands.add_parser("check", help="Compare every source on a page with its PDF")
    item.add_argument("input", help="One page, or the folder with all of them")
    item.add_argument("--pdf", action="append", default=[], metavar="NAME=FILE", help="The PDF of a source; may be repeated")
    item.add_argument("--conditions", action="store_true", help="Also print the sentences beside each source that limit it")
    item.set_defaults(func=check)
    from . import page_review
    page_review.register(commands)
    from . import web
    item = commands.add_parser("site", help="Follow the links of a finished site with lychee: broken links, missing anchors, pages that nobody links to")
    item.add_argument("base", help="Its address, such as https://name.github.io, or the folder it was built into")
    item.add_argument("--public", metavar="ADDRESS", help="With a folder: links that start with this address belong to the site")
    item.add_argument("--outside", action="store_true", help="Also open the links to other sites")
    item.add_argument("--show", type=int, default=40, help="Show at most this many of each kind (default 40)")
    item.set_defaults(func=web.site)
    item = commands.add_parser("example", help="Write a small site to start from into a folder")
    item.add_argument("folder")
    item.set_defaults(func=example)
    item = commands.add_parser("steps", help="Write a small page that shows a recorded run one step at a time, to start from")
    item.add_argument("folder")
    item.set_defaults(func=steps)
