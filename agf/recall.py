"""What was done before, in one search: lessons, hand-offs, documents, code and the reasons in commits. And who calls a function.

The text files stay the original. The index is the full-text search that SQLite has built in, so nothing is installed; it is made again
when a file changed, and it stays on this computer (~/.cache/agf/recall; deleting that folder loses nothing). Chinese goes in as pairs of characters, because
SQLite does not know where a Chinese word ends and most of them have two. Nothing here calls a model or the network, except that
`callers` fetches codegraph once. What was compared, and why this one stayed: studies/records/memory-database-2026-12-26.md.

.agf/recall.json, all of it optional, in a project or in the folder that holds several:
  {"projects": ["micro-os"], "skip": ["micro-os/docs/en/"], "notes": ["PLAN.md"], "shared_notes": ["likes.md"]}
`skip` is a part of a path as the results show it.

Whoever finds a passage sends it to the company of its model. So `notes`, lessons, steps and the other projects are for Claude only;
every other tool gets `shared_notes` and the files in Git of the project it stands in, which it can read anyway. Whatever is not
surely Claude counts as another one. This keeps an accident from happening; it does not lock the files."""

from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
from urllib.parse import urlsplit

from . import outside
from .ask import looks_secret, private_lines
from .common import AgfError, FileLock, user_folder
from .profiles import PRIVATE

MAKERS = tuple(Path(__file__).with_name(name) for name in ("recall.py", "ask.py", "profiles.py"))  # how pieces are cut and what is private: a change makes the index again
LOGIN = re.compile(r"passw|passphrase|\bpwd\b|secret|credential|(?:private|api|access)[ _-]?key|(?:^|[_-])token$", re.I)  # names of a value that opens something
LIMIT = 3000  # characters of one record
SHOWN = 420  # characters of it that are shown
DOCUMENTS = (".md", ".txt", ".rst")
CODE = (".c", ".h", ".S", ".s", ".cpp", ".hpp", ".cc", ".rs", ".go", ".py", ".sh", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".java", ".kt", ".swift", ".ps1", ".sql")
SKIP = re.compile(r"(^|/)(node_modules|vendor|third_party|dist|build)/|\.min\.js$")
BEGINS = re.compile(r"(async def |def |class |fn |pub |func |static |struct |void |int |unsigned |function |export |\.global )")
WORD = re.compile(r"[\u3400-\u9fff]+|[A-Za-z0-9_]+")


def tokens(text: str, ends: bool = False):
    """Chinese as overlapping pairs; a name like task_exception also as its parts. `ends` adds the last character of a run, for the index:
    a search for one character looks for what begins with it."""
    for run in WORD.findall(text):
        if "\u3400" <= run[0] <= "\u9fff":
            yield from [run] if len(run) == 1 else (run[at:at + 2] for at in range(len(run) - (not ends)))
        else:
            yield run.lower()
            parts = re.findall(r"[a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", run).lower())
            if len(parts) > 1:
                yield from parts


def _git(folder: Path, *words: str) -> str:
    run = subprocess.run(["git", "-C", str(folder), "-c", "core.quotepath=off", *words], capture_output=True, stdin=subprocess.DEVNULL)
    if run.returncode:
        raise AgfError(f"git {words[0]} failed in {folder}: {run.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return run.stdout.decode("utf-8", "replace")


def _top(folder: Path) -> Path | None:
    run = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True, stdin=subprocess.DEVNULL)
    return Path(run.stdout.decode("utf-8", "replace").strip()).resolve() if run.returncode == 0 and run.stdout.strip() else None


class Place:
    """What belongs to a search from this folder: the nearest .agf/recall.json above it, or its own project."""

    def __init__(self, start, here=None) -> None:
        """`start` says which settings count; `here`, the folder the caller stands in, says which project is its own."""
        start = Path(start).resolve()
        if not start.is_dir():
            raise AgfError(f"No such folder: {start}")
        self.standing = _top(Path(here or Path.cwd()).resolve())
        self.root = next((folder for folder in (start, *start.parents) if (folder / ".agf/recall.json").is_file()), None) or _top(start)
        if self.root is None:
            raise AgfError(f"{start} is not in a Git project, and no folder above it has .agf/recall.json, so there is nothing to search.")
        try:
            given = json.loads((self.root / ".agf/recall.json").read_text(encoding="utf-8")) if (self.root / ".agf/recall.json").is_file() else {}
        except ValueError as error:
            raise AgfError(f"{self.root / '.agf/recall.json'} is not valid JSON: {error}") from error
        known = {"projects", "skip", "notes", "shared_notes"}
        if not isinstance(given, dict) or set(given) - known or not all(isinstance(value, list) and all(isinstance(item, str) for item in value) for value in given.values()):
            raise AgfError(f"{self.root / '.agf/recall.json'} takes lists of texts named {', '.join(sorted(known))}.")
        # Settings that came with somebody's repository must not fetch files from elsewhere on this computer.
        self.foreign = bool(given) and subprocess.run(["git", "-C", str(self.root), "ls-files", "--error-unmatch", ".agf/recall.json"], capture_output=True, stdin=subprocess.DEVNULL).returncode == 0
        folders = [self._path(item) for item in given.get("projects", [])] or [self.root]
        if missing := [str(folder) for folder in folders if _top(folder) is None]:
            raise AgfError(f"Not a Git project: {', '.join(missing)}. Correct projects in {self.root / '.agf/recall.json'}.")
        self.projects: dict[str, Path] = {}
        for folder in folders:
            name = self._name(folder)
            self.projects[folder.as_posix() if name in self.projects else name] = folder
        self.skip = given.get("skip", [])
        private, shared = ([file for item in given.get(key, []) for file in self._files(item)] for key in ("notes", "shared_notes"))
        own = {file.resolve() for file in private}  # a file that both lists name is private
        self.notes = [(file, True) for file in private] + [(file, False) for file in shared if file.resolve() not in own]
        self.store = user_folder("XDG_CACHE_HOME", ".cache") / "agf/recall" / hashlib.sha256(str(self.root).encode()).hexdigest()[:16]

    def _path(self, item: str) -> Path:
        path = Path(item).expanduser()
        path = path if path.is_absolute() else self.root / path
        if self.foreign and not path.resolve().is_relative_to(self.root):
            raise AgfError(f"{self.root / '.agf/recall.json'} is in Git and names {item}, outside its project. Keep such settings out of Git.")
        return path.resolve()

    def _name(self, folder: Path) -> str:
        try:
            return folder.relative_to(self.root).as_posix() if folder != self.root else folder.name
        except ValueError:
            return folder.name

    def _files(self, item: str) -> list[Path]:
        path = Path(item).expanduser()
        path = path if path.is_absolute() else self.root / path
        found = sorted(file for file in (path.parent.glob(path.name) if "*" in path.name else [path]) if file.is_file())
        for file in found:
            self._path(str(file))
        return found

    def tracked(self, project: str) -> list[str]:
        folder = self.projects[project]
        return [name for name in _git(folder, "ls-files", "-z").split("\0")
                if name.endswith(DOCUMENTS + CODE) and not SKIP.search(name) and not any(part in f"{project}/{name}" for part in self.skip)
                and (folder / name).is_file() and not (folder / name).is_symlink() and (folder / name).resolve().is_relative_to(folder)]  # a link can lead out

    def own(self, folder: Path) -> list[Path]:
        """Records that AGF keeps beside a project and that are not in Git."""
        return [*sorted((folder / ".agf/lessons").glob("*.json")), *[file for file in [folder / ".agf/steps.jsonl"] if file.is_file()]]

    def rules(self) -> str:
        """What decides who may get what. An index made under other rules is not used at all, not even as the last resort."""
        seen = hashlib.sha256(json.dumps([self.skip, {name: str(folder) for name, folder in self.projects.items()}, [(str(file), private) for file, private in self.notes]]).encode())
        for file in MAKERS:
            seen.update(file.read_bytes())
        return seen.hexdigest()

    def state(self) -> str:
        """Changes when a file, a commit or the rules do."""
        seen = hashlib.sha256(self.rules().encode())
        for name, folder in self.projects.items():
            head = subprocess.run(["git", "-C", str(folder), "rev-parse", "-q", "--verify", "HEAD"], capture_output=True, stdin=subprocess.DEVNULL).stdout
            seen.update(name.encode() + head)
            files = [folder / file for file in self.tracked(name)] + self.own(folder)
            for file in files:
                info = file.stat()
                seen.update(f"{file} {info.st_mtime_ns} {info.st_size}\n".encode())
        for file, private in self.notes + [(file, True) for file in self.own(self.root)]:
            info = file.stat()
            seen.update(f"{file} {private} {info.st_mtime_ns} {info.st_size}\n".encode())
        return seen.hexdigest()


def _short(line: str):
    """A long line, such as a paragraph without line breaks, in parts. Of a line made by a program only the beginning."""
    for _ in range(20):
        if len(line) <= LIMIT:
            break
        at = line.rfind(" ", LIMIT // 2, LIMIT) + 1 or LIMIT - 1
        yield line[:at] + "\n"
        line = line[at:]
    yield line if len(line) <= LIMIT else line[:LIMIT] + "\n"


def _cut(lines: list[str], begins):
    """Pieces that begin where a heading or a function does and stay short: (first line, text)."""
    piece, first, size = [], 1, 0
    for number, line in ((number, part) for number, line in enumerate(lines, 1) for part in _short(line)):
        if piece and (begins(line) or size + len(line) > LIMIT):
            yield first, "".join(piece)
            piece, first, size = [], number, 0
        piece.append(line)
        size += len(line)
    if piece:
        yield first, "".join(piece)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return ""


def _file(text: str, shown: str, document: bool = True):
    """(where, title, text) of each piece; the text is None where something looks like a key, which only the whole file shows."""
    lines = text.split("\n")
    secret = private_lines(text)
    trail: dict[int, str] = {}
    for first, piece in _cut([line + "\n" for line in lines], re.compile(r"#{1,4} ").match if document else BEGINS.match):
        head = re.match(r"(#{1,4}) (.+)", piece) if document else None
        if head:
            trail = {level: name for level, name in trail.items() if level < len(head[1])} | {len(head[1]): "" if first in secret else head[2].strip()}
        if secret & set(range(first, first + piece.count("\n"))):
            yield f"{shown}:{first}", "", None
        elif len(piece.strip()) >= 12:  # a whole sentence in Chinese can be that short
            yield f"{shown}:{first}", " > ".join(name for name in trail.values() if name), piece.strip()


def _own_record(path: Path, shown: str):
    """A lesson, or the steps of start step: what happened, why, and what was decided."""
    try:
        text = path.read_bytes().decode("utf-8", "replace")  # half a character at the end of a line that was not finished costs only that line
    except OSError:
        return
    def handed_over(value, named: bool = False) -> bool:
        """Whether a password or key stands under a name that says so."""
        if isinstance(value, dict):
            return any(handed_over(item, named or bool(LOGIN.search(str(name)))) for name, item in value.items())
        if isinstance(value, list):
            return any(handed_over(item, named) for item in value)
        return named and isinstance(value, str) and re.fullmatch(r"\S{6,}", value.strip()) is not None and not value.strip().isdigit()

    def words(value) -> list[str]:
        return [value] if isinstance(value, str) else [text for item in (value.values() if isinstance(value, dict) else value if isinstance(value, list) else []) for text in words(item)]
    for number, raw in enumerate(text.split("\n") if path.suffix == ".jsonl" else [text], 1):
        try:
            row = json.loads(raw)
        except ValueError:  # an empty line, or one that a stopped program left half written: the others still count
            continue
        if isinstance(row, dict):
            day, where = str(row.get("at") or row.get("recorded_on") or "")[:16], shown + (f":{number}" if path.suffix == ".jsonl" else "")
            if looks_secret(raw) or handed_over(row):  # only here a password still stands beside its name
                yield where, "", None
                continue
            yield where, day, "\n".join(words({key: value for key, value in row.items() if key not in ("schema", "id", "files", "recurrence")}))[:2 * LIMIT]


def _commits(folder: Path, name: str):
    try:
        log = _git(folder, "log", "--format=%x00%h%x00%ad%x00%B%x00", "--date=short", "--name-only")  # a message can hold any other character
    except AgfError:  # no commit yet
        return
    parts = log.split("\0")[1:]
    for number, day, body, files in zip(*(parts[at::4] for at in range(4))):
        body = body.strip()
        yield f"{name} commit {number}", f"{day} {body.partition(chr(10))[0]}", f"{body}\n{' '.join(files.split()[:40])}"[:2 * LIMIT]


def _records(place: Place):
    """(owner, where, title, text). Owner: 'all', 'claude' for Claude only, or 'in ' and a project for whoever works in it."""
    for name, folder in place.projects.items():
        for file in place.tracked(name):
            yield from ((f"in {name}", *row) for row in _file(_read(folder / file), f"{name}/{file}", file.endswith(DOCUMENTS)))
        yield from ((f"in {name}", *row) for row in _commits(folder, name))
        for file in place.own(folder):
            yield from (("claude", *row) for row in _own_record(file, f"{name}/{file.relative_to(folder).as_posix()}"))
    if place.root not in place.projects.values():
        for file in place.own(place.root):
            yield from (("claude", *row) for row in _own_record(file, file.relative_to(place.root).as_posix()))
    for file, private in place.notes:
        shown = next((f"{sign}{file.relative_to(top).as_posix()}" for top, sign in ((place.root, ""), (Path.home(), "~/")) if file.is_relative_to(top)), str(file))
        # An address, a home folder or a token keeps its line at home, also in a shared file. Looked for in the whole file: a long line is cut into parts.
        text = _read(file)
        closed = {number for _, pattern in PRIVATE for match in pattern.finditer(text)
                  for number in range(text.count("\n", 0, match.start()) + 1, text.count("\n", 0, match.end()) + 2)}
        for where, title, piece in _file(text, shown):
            first = int(where.rpartition(":")[2])
            own = private or any(pattern.search(f"{title}\n{piece}") for _, pattern in PRIVATE) or closed & set(range(first, first + (piece or "").count("\n") + 1))
            yield "claude" if own else "all", where, title, piece


def _build(place: Place, file, state: str) -> None:
    with closing(sqlite3.connect(file)) as base:
        base.execute("create virtual table records using fts5(title, body, owner unindexed, place unindexed, text unindexed, tokenize='unicode61')")
        base.execute("create table about(state, rules, records, left_out)")
        count = left_out = 0
        for owner, where, title, text in _records(place):
            if text is None or looks_secret(f"{title}\n{text}"):
                left_out += 1
                continue
            count += 1
            base.execute("insert into records values(?,?,?,?,?)", (" ".join(tokens(f"{title} {where}", True)), " ".join(tokens(text, True)), owner, where, text))
        base.execute("insert into about values(?,?,?,?)", (state, place.rules(), count, left_out))
        base.commit()


def _open(file: Path):
    """To read only. An index is replaced and never written to again, so SQLite needs no lock, which a read-only sandbox refuses."""
    return closing(sqlite3.connect(f"{file.as_uri()}?mode=ro&immutable=1", uri=True))


def _about(file: Path) -> tuple[str | None, str | None]:
    """The state and the rules an index was made under."""
    try:
        with _open(file) as base:
            return base.execute("select state, rules from about").fetchone() or (None, None)
    except sqlite3.Error:
        return None, None


def _clear(store: Path) -> None:
    """What a program that was stopped halfway left behind. Only with the lock, so that nobody else is still using it."""
    for left in [*store.glob(".code-*"), *store.glob(".new-*")]:
        shutil.rmtree(left, ignore_errors=True) if left.is_dir() else left.unlink(missing_ok=True)


def _index(place: Place) -> tuple[Path, bool]:
    """The index and whether it is up to date. A tool in a sandbox may not write: it gets the last one, and is told."""
    file, state = place.store / "index.sqlite", place.state()
    if _about(file)[0] == state:
        return file, True
    try:
        place.store.mkdir(parents=True, exist_ok=True, mode=0o700)
        with FileLock(place.store / ".lock"):
            if _about(file)[0] == state:
                return file, True
            _clear(place.store)
            handle, name = tempfile.mkstemp(prefix=".new-", dir=place.store)  # readable by this account only
            os.close(handle)
            try:
                _build(place, name, state)
                os.replace(name, file)
            finally:
                Path(name).unlink(missing_ok=True)
        return file, True
    except (OSError, sqlite3.OperationalError) as error:
        if _about(file)[1] != place.rules():
            raise AgfError(f"There is no index for these settings yet, and none can be written here ({error}). Run this once outside the sandbox.") from error
        return file, False


# Claude Code itself, by its name or the place of its program (the installer and the desktop app name the file after the version).
CLAUDE = re.compile(r"/claude$|/claude/versions/[^/]+$|/\.claude/remote/ccd-cli/[^/]+$|/@anthropic-ai/claude-code[^/]*/(?:.*/)?cli\.js$")
SHELLS = {"sh", "bash", "dash", "zsh", "fish", "ash", "busybox"}
WRAPPERS = {"timeout", "nice", "bwrap", "rtk"}  # they start the command that is written after them, and nothing else
OTHERS = (("codex", "codex"), ("agy", "gemini"), ("antigravity", "gemini"), ("gemini", "gemini"), ("opencode", "opencode"), ("cursor", "cursor"), ("copilot", "copilot"))


def caller(process: int | None = None) -> str:
    """The AI tool that started this: claude only when nothing but shells stands between, so that a tool that Claude starts is not
    taken for Claude. The environment is no proof, because such a tool inherits it; it can only speak against Claude."""
    address = os.environ.get("ANTHROPIC_BASE_URL")
    if address and not re.search(r"(^|\.)anthropic\.com$", urlsplit(address).hostname or ""):
        return "unknown"  # Claude Code with the model of another company behind it
    process = process or os.getppid()
    for _ in range(40):
        try:
            program = os.readlink(f"/proc/{process}/exe").removesuffix(" (deleted)")  # replaced by an update while it runs
            words = [word.decode("utf-8", "replace") for word in Path(f"/proc/{process}/cmdline").read_bytes().split(b"\0")]
            above = int(re.search(r"^PPid:\s*(\d+)", Path(f"/proc/{process}/status").read_text(), re.M)[1])
        except (OSError, TypeError, ValueError):
            return "unknown"
        name = Path(program).name
        first = next((at for at, word in enumerate(words[1:], 1) if not word.startswith("-")), 0)
        typed = name in WRAPPERS or name in SHELLS and any(re.fullmatch(r"-[a-z]*c", word) for word in words[1:first])  # bash -c "..."
        script = "" if typed or not first else words[first]
        if CLAUDE.search(program) or name.startswith("node") and CLAUDE.search(script):
            return "claude"
        parts = {part.lower().split(".")[0] for word in (program, words[0], script if "/" in script else "") for part in Path(word).parts}
        if host := next((host for sign, host in OTHERS if sign in parts), None):
            return host
        if name not in SHELLS | WRAPPERS or script or above <= 1:
            return "unknown"
        process = above
    return "unknown"


def _allowed(place: Place, who: str) -> list[str]:
    """Whose records this tool may get."""
    if who == "claude":
        return ["all", "claude", *(f"in {name}" for name in place.projects)]
    return ["all", *(f"in {name}" for name, folder in place.projects.items() if place.standing and _top(folder) == place.standing)]


def _best(text: str, words: list[str]) -> str:
    """The part of a record where most of the words stand together."""
    low = text.lower()
    spots = sorted({found.start() for word in words for found in re.finditer(re.escape(word), low)})
    if len(text) <= SHOWN or not spots:
        return text[:SHOWN] + ("…" if len(text) > SHOWN else "")
    start = max(0, max(spots, key=lambda spot: sum(low.find(word, spot, spot + SHOWN) >= 0 for word in words)) - 40)
    return ("…" if start else "") + text[start:start + SHOWN] + ("…" if start + SHOWN < len(text) else "")


def recall(asked: list[str], root=".", limit: int = 8, who: str | None = None, here=None) -> dict:
    if limit < 1:
        raise AgfError("--limit must be at least 1.")
    place = Place(root, here)
    file, fresh = _index(place)
    who = who or caller()
    allowed = _allowed(place, who)
    marks = ",".join("?" * len(allowed))
    score: dict[int, float] = {}
    found: dict[int, tuple] = {}
    with _open(file) as base:
        for question in asked:
            words = list(dict.fromkeys(tokens(question)))[:60]
            if not words:
                continue
            rows = base.execute(f"select rowid, place, text from records where records match ? and owner in ({marks}) order by bm25(records, 3.0, 1.0) limit {max(30, limit)}",
                                (" OR ".join(f'"{word}"' + "*" * (len(word) == 1 and word >= "\u3400") for word in words), *allowed))  # one Chinese character: the pairs that begin with it
            for rank, (number, where, text) in enumerate(rows):
                score[number] = score.get(number, 0) + 1 / (60 + rank)  # several wordings: what several of them find comes first
                found.setdefault(number, (where, text, words))
        count, left_out = base.execute("select records, left_out from about").fetchone()
        hidden = base.execute(f"select count(*) from records where owner not in ({marks})", allowed).fetchone()[0]
    best = sorted(score, key=score.get, reverse=True)[:limit]
    notes = []
    if not fresh:
        notes.append("Files changed after this index was made, and it cannot be written from here: search the newest files directly.")
    if place.standing and all(_top(folder) != place.standing for folder in place.projects.values()):
        notes.append(f"The project you stand in ({place.standing.name}) is not in the settings of this search, so its own files were not searched.")
    if hidden:
        notes.append(f"{hidden} records were not searched: they are for Claude only, and this was started by {'a program that was not recognised' if who == 'unknown' else who}.")
    if left_out:
        notes.append(f"Left out of the index, because they look like a key or a password: {left_out}.")
    return {"status": "FOUND" if best else "NOTHING_FOUND", "summary": "" if best else "Nothing found. Try other words, or search the text files: this is no proof that it does not exist.",
            "results": [{"where": found[number][0], "text": _best(found[number][1], found[number][2])} for number in best],
            "records": count, **({"notes": notes} if notes else {}),
            "meaning": "Excerpts of what was written then. Open the file before relying on one; when two disagree, the later one counts."}


def _code(place: Place, name: str, folder: Path) -> tuple[Path, bool]:
    """codegraph's index of a copy of the code, and whether it is up to date. It writes into the folder it reads, and that must not be the project."""
    files = [file for file in place.tracked(name) if file.endswith(CODE)]
    seen = hashlib.sha256(outside.version("codegraph").encode())
    for file in files:
        info = (folder / file).stat()
        seen.update(f"{file} {info.st_mtime_ns} {info.st_size}\n".encode())
    mine = f"code-{hashlib.sha256(str(folder).encode()).hexdigest()[:8]}"
    ready = place.store / f"{mine}-{seen.hexdigest()[:16]}.sqlite"
    if ready.is_file():
        return ready, True
    try:
        place.store.mkdir(parents=True, exist_ok=True, mode=0o700)
        with FileLock(place.store / ".lock"):
            if not ready.is_file():
                _clear(place.store)
                _make_code(place, name, folder, files, mine, ready)
        return ready, True
    except OSError as error:
        if last := next(iter(sorted(place.store.glob(f"{mine}-*.sqlite"), key=lambda file: file.stat().st_mtime, reverse=True)), None):
            return last, False
        raise AgfError(f"The calls of {name} were not read yet, and nothing can be written here ({error}). Run this once outside the sandbox.") from error


def _make_code(place: Place, name: str, folder: Path, files: list[str], mine: str, ready: Path) -> None:
    program = outside.program("codegraph")
    with tempfile.TemporaryDirectory(prefix=".code-", dir=place.store) as work:
        source, home = Path(work) / "source", Path(work) / "home"
        source.mkdir()
        home.mkdir()
        for file in files:
            raw = (folder / file).read_bytes()
            if not looks_secret(raw.decode("utf-8", "replace")):
                (source / file).parent.mkdir(parents=True, exist_ok=True)
                (source / file).write_bytes(raw)
        try:
            run = subprocess.run([program, "init", str(source)], cwd=work, capture_output=True, stdin=subprocess.DEVNULL, timeout=600,
                                 env=outside.environment(HOME=str(home), USERPROFILE=str(home), CODEGRAPH_DIR="", CODEGRAPH_TELEMETRY="0", DO_NOT_TRACK="1", CODEGRAPH_NO_UPDATE_CHECK="1", CODEGRAPH_NO_DAEMON="1", CODEGRAPH_NO_WATCH="1"))
        except subprocess.TimeoutExpired as error:
            raise AgfError(f"codegraph did not finish reading {name} within ten minutes.") from error
        made = source / ".codegraph/codegraph.db"
        if run.returncode or not made.is_file():
            raise AgfError(f"codegraph could not read {name}: {(run.stderr or run.stdout).decode('utf-8', 'replace').strip()[-300:]}")
        with closing(sqlite3.connect(made)) as old, closing(sqlite3.connect(Path(work) / "small.sqlite")) as small:
            small.execute("create table calls(caller, caller_at, callee, callee_at, line)")
            small.executemany("insert into calls values(?,?,?,?,?)", old.execute(
                "select a.name, a.file_path||':'||a.start_line, b.name, b.file_path||':'||b.start_line, e.line from edges e join nodes a on a.id=e.source join nodes b on b.id=e.target where e.kind='calls'"))
            small.commit()
        (Path(work) / "small.sqlite").chmod(0o600)
        os.replace(Path(work) / "small.sqlite", ready)
        for stale in place.store.glob(f"{mine}-*.sqlite"):
            if stale != ready:
                stale.unlink()


def callers(names: list[str], root=".", who: str | None = None, here=None) -> dict:
    place = Place(root, here)
    allowed = _allowed(place, who or caller())
    shown = {name: folder for name, folder in place.projects.items() if f"in {name}" in allowed}
    if (asked := _top(Path(root).resolve())) in {_top(folder) for folder in place.projects.values()}:
        shown = {name: folder for name, folder in shown.items() if _top(folder) == asked}
    if not shown:
        raise AgfError("No project to look in from here: go into its folder. Only Claude Code may ask about another one with --root.")
    try:
        indexes = {name: _code(place, name, folder) for name, folder in shown.items()}
    except outside.Unavailable as error:
        return outside.unavailable(error)
    except sqlite3.Error as error:
        raise AgfError(f"What codegraph wrote cannot be read: {error}") from error
    result = {}
    for wanted in names:
        called, calls = [], []
        for name, (file, _) in indexes.items():
            with _open(file) as base:
                called += [f"{who_calls} ({name}/{at}), line {line}" for who_calls, at, line in base.execute("select distinct caller, caller_at, line from calls where callee=? order by caller_at, line", (wanted,))]
                calls += [f"{callee} ({name}/{at})" for callee, at in base.execute("select distinct callee, callee_at from calls where caller=? order by callee", (wanted,))]
        result[wanted] = {"called_by": called[:60], "calls": calls[:60], **({"more": len(called) + len(calls)} if max(len(called), len(calls)) > 60 else {})}
    nothing = [name for name, found in result.items() if not found["called_by"]]
    return {"status": "DONE", "functions": result, "summary": f"No caller found for {', '.join(nothing)}. That does not mean that nobody calls it." if nothing else "",
            **({"notes": ["The code changed after this was read, and nothing can be written from here: check the newest files directly."]} if not all(fresh for _, fresh in indexes.values()) else {}),
            "made_by": f"codegraph {outside.version('codegraph')}",
            "meaning": "Read from the text of the code. Calls through a function pointer, from assembly or made by a macro are missing, and code that #ifdef leaves out is included: "
                       "never delete a function because nothing is listed here."}


def register(subparsers) -> None:
    group = subparsers.add_parser("memory", help="What was done before")
    actions = group.add_subparsers(dest="memory_action", required=True)
    item = actions.add_parser("recall")
    item.add_argument("question", nargs="+")
    item.add_argument("--root", default=".")
    item.add_argument("--limit", type=int, default=8)
    item.set_defaults(func=lambda a: recall(a.question, a.root, a.limit))
    item = actions.add_parser("callers")
    item.add_argument("function", nargs="+")
    item.add_argument("--root", default=".")
    item.set_defaults(func=lambda a: callers(a.function, a.root))
