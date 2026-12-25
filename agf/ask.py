"""agf ask: send mechanical work to a measured model, never private data (Phase 5).

The order of models per task is in adapters/models.json. Each project has a data
mode in its manifest (`data_mode`): personal (the default) lets public and
project data go to any listed model; commercial lets only public data leave,
except to Anthropic, which already sees the project through the host. Private
data never leaves as far as rules can tell: key and environment files, the
user's own settings and transcripts, and any text that looks like a secret, an
e-mail address, a phone, card or Taiwan identity number. Names, street addresses
and customer lists have no such shape and are not recognised.

Backends: the local LiteLLM gateway (OpenRouter only with :free models), Claude
Haiku through the Claude Code CLI as the last resort under a daily cap, and the
Codex CLI in its read-only sandbox. The project's event log records each call
without its content.

Size and time (2026-12-06, from a Raft review that waited 45 minutes): a model
whose token limit in models.json is below the estimated input is skipped with
the reason; --timeout bounds each model's whole answer, not one socket read;
--split sends a review in pieces that fit, each with an index of the whole
change, and asks for findings only about the code the piece shows. It first
offers the whole change to the order as usual and splits only when no model
answers it whole (2026-12-12, Z9: pieces led models to report other pieces'
code as missing).
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

from . import alerts, grants, profiles
from .common import AgfError, json_text

SOURCE = Path(__file__).resolve().parents[1]
MODELS = SOURCE / "adapters" / "models.json"
LEVELS = ("public", "project", "private")
SAME_HOST = {"anthropic"}  # already sees the project through Claude Code
PER_CALL_USD = 0.25  # the most one fallback call may spend; reserved against the daily cap
PRIVATE_NAME = re.compile(r"(^|/)(\.env(\..*)?|[^/]*\.env|\.envrc|\.netrc|\.npmrc|\.pypirc|\.pgpass|\.git-credentials|id_(rsa|dsa|ecdsa|ed25519)[^/]*|"
                          r"[^/]*\.(pem|key|p12|pfx|kdbx|keystore|asc|gpg)|[^/]*(credential|secret|password)[^/]*)$", re.I)
SYSTEM = ("/proc", "/sys", "/dev", "/etc", "/root", "/var")  # never project files
SECRET_LINE = re.compile(r"(?im)^\s*(?:export\s+)?[A-Za-z0-9_.-]*(?:key|token|secret|passw(?:or)?d|pwd|credential)[A-Za-z0-9_.-]*\s*[:=]\s*"
                         r"['\"]?[^\s'\"#$(){}\[\]]{4,}['\"]?\s*$")
SECRETS = [re.compile(pattern) for pattern in (
    r"AKIA[0-9A-Z]{16}", r"gh[pousr]_[A-Za-z0-9]{30,}", r"github_pat_[A-Za-z0-9_]{30,}", r"sk-ant-[A-Za-z0-9_-]{20,}",
    r"sk-(?:proj-)?[A-Za-z0-9]{20,}", r"AIza[0-9A-Za-z_-]{30,}", r"xox[abpr]-[A-Za-z0-9-]{10,}", r"gsk_[A-Za-z0-9]{20,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----", # the quote before the colon is JSON's: {"password": "..."} (2026-12-13)
    r"(?i)(api[_-]?key|access[_-]?key|secret([_-]?key)?|token|passw(or)?d)['\"]?\s*[:=]\s*['\"][^'\"\s]{12,}['\"]",
    # A passphrase with spaces (Codex review, 2026-12-13); a text about passwords, such as a form label, is not one.
    r"(?i)(secret|passw(or)?d|passphrase)['\"]?\s*[:=]\s*(?P<q>['\"])(?=[^'\"\n]*\s)(?![^'\"\n]*(passw|passphrase|secret|token|\bkey\b|密碼))[^'\"\n]{12,}(?P=q)",
    # Logins without a key name next to them (outside review, 2026-12-15): a JSON Web Token, a bearer token with a digit in it,
    # a password inside an address (not the usual placeholders), and chat webhooks, whose address is the login.
    r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}",
    r"(?i)\bBearer\s+(?=[A-Za-z0-9._~+/-]*\d)[A-Za-z0-9._~+/-]{20,}",
    r"(?i)\b[a-z][a-z0-9+.-]*://[^\s/:@'\"<>{}$]*:(?!(?:password|passwd|pass|pwd|secret|token|x+|\*+)@)[^\s/@'\"<>{}$]{3,}@[A-Za-z0-9\[]",
    r"hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]{10,}", r"discord(?:app)?\.com/api/webhooks/\d{10,}/[A-Za-z0-9_-]{20,}",
    # The same after other words on a line ("use this: api_key = ..."): only a variable-like name and a long value, so prose passes.
    r"(?i)(?<![A-Za-z0-9_.-])(?=[A-Za-z0-9_.-]*[_.-])[A-Za-z0-9_.-]*(?:key|token|secret|passw(?:or)?d|pwd|credential)[A-Za-z0-9_.-]*\s*[:=]\s*['\"]?"
    r"[A-Za-z0-9+/=_~-]{16,}")]
# SECRET_LINE also catches a number of model tokens, such as CLOUDFLARE_MAX_TOKENS = 4096, which kept agf/ask.py itself
# from review. The user's rule (2026-12-06): pass a line only when all three hold - the name says a number of tokens,
# it names nothing credential-like, and the value is 1 to 7 digits. Every other line it matches stays private.
ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?(?P<name>[A-Za-z0-9_.-]+)\s*[:=]\s*['\"]?(?P<value>[^'\"]*?)['\"]?\s*$")
NO_KEY = re.compile(r"(?i)(?:true|false|null)[;,]?")  # a switch or nothing at all (`vf_token = true;`), the user's rule of 2026-12-23
COUNT_BEFORE = {"max", "min", "num", "total", "input", "output", "prompt", "completion", "context", "reasoning"}
COUNT_AFTER = {"limit", "count", "budget", "per", "max", "min", "total"}
CREDENTIAL_WORDS = ("key", "secret", "passw", "pwd", "credential", "auth", "api", "bearer", "session", "access", "refresh",
                    "private", "cookie")
PHONE = re.compile(r"(?<![\w.+-])(?:(?:\+?886[ -]?|0)9\d{2}[ -]?\d{3}[ -]?\d{3}|\+[1-9]\d{9,14})(?![\w-])")
TAIWAN_ID = re.compile(r"(?<![A-Za-z0-9])([A-Z])([1289]\d{8})(?![A-Za-z0-9])")
LETTER_CODES = dict(zip("ABCDEFGHJKLMNPQRSTUVXYWZIO", range(10, 36)))
CARD = re.compile(r"(?<![\w.-])(?:\d{13,19}|\d{4}([ -])\d{4}\1\d{4}\1\d{4}|3\d{3}([ -])\d{6}\2\d{5})(?![\w-])")
CARD_PREFIX = re.compile(r"4(?:\d{12}|\d{15})$|(?:5[1-5]|2[2-7]|35|65)\d{14}$|6011\d{12}$|62\d{14,17}$|3[47]\d{13}$|3[68]\d{12}$")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Nobody's address: names reserved for examples (RFC 2606) and the user of Git's SSH addresses.
NOBODY = re.compile(r"(?i)git@[a-z0-9.-]+|.*@(?:[a-z0-9-]+\.)*(?:example\.(?:com|net|org)|example|invalid|test)")
RETRYABLE = ("rate", "limit", "quota", "overload", "unavailable", "timed out", "timeout", "429", "503", "502", "500", "529")


def load_models(path: str | Path | None = None) -> dict:
    path = Path(path) if path else MODELS
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AgfError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(value, dict) or value.get("schema") != 1 or not isinstance(value.get("models"), dict) or not isinstance(value.get("tasks"), dict):
        raise AgfError(f"{path}: expected schema 1 with models and tasks")
    for name, model in value["models"].items():
        if model.get("backend") not in {"gateway", "claude", "codex"}:
            raise AgfError(f"{path}: model {name} has an unknown backend")
        if name.startswith("openrouter/") and not name.endswith(":free"):
            raise AgfError(f"{path}: {name} is not a :free model; OpenRouter credit is never spent")
        limit = model.get("limit")
        if limit is not None and not (isinstance(limit, dict) and type(limit.get("tokens")) is int and limit["tokens"] > 0
                                      and limit.get("per") in {"request", "minute"}):
            raise AgfError(f"{path}: model {name} has a limit that is not {{\"tokens\": a positive integer, \"per\": \"request\" or \"minute\"}}")
    for task, entry in value["tasks"].items():
        unknown = [name for name in entry.get("order", []) if name not in value["models"]]
        if unknown:
            raise AgfError(f"{path}: task {task} names unknown models {unknown}")
    fallback = (value.get("fallback") or {}).get("model")
    if fallback and fallback not in value["models"]:
        raise AgfError(f"{path}: the fallback model {fallback} is not listed")
    return value


def project_root(start: str | Path) -> Path | None:
    """The nearest folder at or above `start` with an agf manifest."""
    current = Path(start).expanduser().resolve()
    current = current if current.is_dir() else current.parent
    for folder in (current, *current.parents):
        if (folder / ".agf/manifest.json").is_file():
            return folder
    return None


def mode_of(root: str | Path) -> str:
    """The data mode of the project holding `root`.

    No agf project at all: personal (the user's default). A manifest that does not
    say, cannot be read or holds anything else: off, as agf install status reports it."""
    found = project_root(root)
    if found is None:
        return "personal"
    try:
        mode = json.loads((found / ".agf/manifest.json").read_text(encoding="utf-8")).get("data_mode")
    except (OSError, ValueError, AttributeError):
        return "off"
    return mode if isinstance(mode, str) and mode in {"personal", "commercial", "off"} else "off"


STRICTNESS = {"personal": 0, "commercial": 1, "off": 2}


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=30)


def visibility(root: Path) -> str:
    """public, private or unknown, for the GitHub repository behind origin; cached for a week per user."""
    forced = os.environ.get("AGF_ASK_VISIBILITY")
    if forced:
        return forced
    remote = _git(root, "remote", "get-url", "origin").stdout.strip()
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", remote)
    if not match:
        return "unknown"
    repo = match.group(1)
    cache_path = profiles.user_path().parent / "visibility.json"
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    entry = cache.get(repo)
    if entry and time.time() - entry.get("time", 0) < 86400:
        return entry["visibility"]
    gh = shutil.which("gh")
    if not gh:
        return "unknown"
    try:
        found = subprocess.run([gh, "api", f"repos/{repo}", "--jq", ".visibility"], capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if found not in {"public", "private", "internal"}:
        return "unknown"
    cache[repo] = {"visibility": found, "time": time.time()}
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json_text(cache), encoding="utf-8")
    except OSError:
        pass
    return found


def _token_count(line: str) -> bool:
    """A line that sets a number of model tokens (MAX_TOKENS = 4096, tokens_per_minute: 8000), not a credential."""
    found = ASSIGNMENT.match(line)
    if not found or not re.fullmatch(r"\d{1,7}", found.group("value")):
        return False
    name = found.group("name")
    if any(word in name.lower() for word in CREDENTIAL_WORDS):
        return False
    words = [word.lower() for word in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)]
    for index, word in enumerate(words):
        if word not in ("token", "tokens"):
            continue
        before = words[index - 1] if index else ""
        after = words[index + 1] if index + 1 < len(words) else ""
        # max_tokens, max_output_tokens, tokens_per_minute, token_limit; not per_user_token, github_token or token
        if before in COUNT_BEFORE or after in COUNT_AFTER:
            return True
    return False


def _no_key(line: str) -> bool:
    """A line whose whole value is true, false or null: the name may say key or token, the value cannot be one."""
    found = ASSIGNMENT.match(line)
    return bool(found and NO_KEY.fullmatch(found.group("value")))


def _secrets(text: str):
    for pattern in SECRETS:
        yield from pattern.finditer(text)
    yield from (match for match in SECRET_LINE.finditer(text) if not (_token_count(match.group(0)) or _no_key(match.group(0))))


def looks_secret(text: str) -> bool:
    """A key, token or password anywhere in the text; lines with a token count, true, false or null alone do not count."""
    return next(_secrets(text), None) is not None


def secret_lines(text: str) -> list[int]:
    """The lines looks_secret() means, by number, also where the name stands on one line and the key on the next."""
    found: set[int] = set()
    for match in _secrets(text):
        start = match.end() - len(match.group(0).lstrip())
        first = text.count("\n", 0, start) + 1
        found.update(range(first, first + text.count("\n", start, match.start() + len(match.group(0).rstrip())) + 1))
    return sorted(found)


def _card(number: str) -> bool:
    digits = [int(item) for item in number if item.isdigit()]
    if not CARD_PREFIX.match("".join(map(str, digits))):
        return False
    return sum(item if index % 2 == 0 else sum(divmod(item * 2, 10)) for index, item in enumerate(reversed(digits))) % 10 == 0


def _taiwan_id(letter: str, digits: str) -> bool:
    code = LETTER_CODES[letter]
    return (code // 10 + code % 10 * 9 + sum(int(item) * weight for item, weight in zip(digits, (8, 7, 6, 5, 4, 3, 2, 1, 1)))) % 10 == 0


def personal(text: str) -> str | None:
    """Personal data with a shape a rule can check (check digits included), or None. Names, street addresses and customer
    lists have none, so None does not mean the text is free of personal data."""
    if any(not NOBODY.fullmatch(address) for address in EMAIL.findall(text)):
        return "it contains an e-mail address (personal data)"
    if PHONE.search(text):
        return "it contains a phone number (personal data)"
    if any(_taiwan_id(*item.groups()) for item in TAIWAN_ID.finditer(text)):
        return "it contains a Taiwan identity number (personal data)"
    if any(_card(item.group(0)) for item in CARD.finditer(text)):
        return "it contains a payment card number (personal data)"
    return None


def scan_text(text: str) -> str | None:
    """Why the text is private, or None."""
    if looks_secret(text):
        return "it contains something that looks like a key or password"
    return personal(text)


def _system_folders() -> list[Path]:
    """System paths, resolved the way the files are (on Windows /proc becomes C:\\proc), plus Windows' own."""
    folders = [Path(folder).resolve() for folder in SYSTEM]
    if os.name == "nt":
        folders += [Path(os.environ[name]).resolve() for name in ("SystemRoot", "ProgramData") if os.environ.get(name)]
    return folders


# macOS keeps each user's temporary folder at /var/folders/<2>/<random>/T, really under /private/var (2026-12-15).
MAC_TEMP = re.compile(r"/private/var/folders/[^/]+/[^/]+/T")
MACOS = sys.platform == "darwin"


def _own_temporary_folder() -> Path | None:
    """macOS's per-user temporary folder, when tempfile names it, the user owns it and nobody else can enter it.

    Linux's /tmp is not a system path; this keeps macOS the same. TMPDIR can be set by anyone who starts agf,
    so only that exact macOS location counts, never another folder under /var, /etc or /root (Codex review)."""
    if not MACOS:  # elsewhere nothing needs it (Codex review)
        return None
    try:
        folder = Path(tempfile.gettempdir()).resolve()
        info = folder.stat()
    except OSError:
        return None
    if not MAC_TEMP.fullmatch(str(folder)) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        return None
    return folder


def _gitleaks(texts: list[tuple[str, str]], scanner=None) -> tuple[list[dict], str]:
    """The pinned Gitleaks over everything about to be sent, besides the rules above (2026-12-15).

    On fake tokens of twelve services the rules above caught 8 and Gitleaks 11 (it found GitLab, npm, SendGrid and
    Stripe keys; the rules found OpenAI's newest format), so both must pass. The rules stay: the continuity hook needs
    them without Docker, and so do machines without it; then the rules alone decide and the report says so. The texts
    go to a private temporary folder that is removed afterwards; Gitleaks runs without network and takes no exceptions."""
    if not texts:
        return [], "nothing to scan"
    if scanner is None:
        from .gate import run_scanner as scanner
    with tempfile.TemporaryDirectory(prefix="agf-ask-") as folder:
        base = Path(folder)
        if os.name == "posix":
            os.chmod(base, 0o700)
        names = {}
        for number, (name, text) in enumerate(texts):
            target = base / f"{number:03d}.txt"
            target.write_text(text, encoding="utf-8", newline="")  # exactly what is sent; Windows would add \r
            names[target.name] = name
        try:
            result = scanner("gitleaks", base, strict=True)
        except (AgfError, OSError) as exc:
            result = {"status": "error", "reason": str(exc)}
    if result.get("status") != "ran":
        return [], f"Gitleaks did not run ({result.get('reason') or result.get('status')}); only the built-in rules checked"
    found = [{"file": names.get(Path(str(item.get("path") or "")).name, "<unknown>"),
              "reason": f"Gitleaks rule {item.get('rule')} matched on line {item.get('line')}"} for item in result.get("findings") or []]
    return found, "built-in rules and Gitleaks"


def gitleaks_check(texts: list[tuple[str, str]]) -> tuple[list[dict], str]:
    return _gitleaks(texts)


def read_text(path: Path) -> str | None:
    """The file as text, or None when it is binary or UTF-16 and cannot be checked."""
    data = path.read_bytes()
    if b"\x00" in data[:65536]:
        return None
    return data.decode("utf-8", errors="replace")


def classify(path: str | Path, root: str | Path, read: bool = True, text: str | None = None) -> tuple[str, str]:
    """(level, reason) for one file: private, public (pushed to a public origin unchanged) or project."""
    path, root = Path(path).expanduser(), Path(root)
    absolute = path if path.is_absolute() else (Path.cwd() / path)  # the same file run_ask reads
    try:
        absolute = absolute.resolve()
    except OSError:
        pass
    home = Path.home().resolve()
    if absolute.parent == home and absolute.name.startswith("."):
        return "private", "it is one of the user's own settings files"
    if home in absolute.parents:
        top = absolute.relative_to(home).parts[0]
        if top.startswith("."):
            return "private", f"it is in the user's own settings ({top})"
    own = _own_temporary_folder()
    mine = own is not None and (absolute == own or own in absolute.parents)
    if not mine and any(absolute == folder or folder in absolute.parents for folder in _system_folders()):
        return "private", "it is a system file"
    if PRIVATE_NAME.search(absolute.as_posix()):
        return "private", "its name marks it as a key, credential or environment file"
    if not read:
        return "project", "not read"
    if text is None:
        try:
            text = read_text(absolute)
        except OSError as exc:
            raise AgfError(f"Cannot read {path}: {exc}") from exc
    if text is None:
        return "private", "it is binary or not UTF-8, so it cannot be checked"
    if looks_secret(text):
        return "private", "it contains something that looks like a key or password"
    public = _published(absolute, project_root(absolute) or root)
    if not public and (why := personal(text)):
        return "private", why
    return ("public", "pushed unchanged to a public origin") if public else ("project", "not published as it is")


def _published(path: Path, root: Path) -> bool:
    """Tracked, unchanged, and the same blob as on origin's remote-tracking branch; origin is public."""
    if not (root / ".git").exists():
        return False
    try:
        relative = path.relative_to(root.resolve()).as_posix()
    except ValueError:
        return False
    upstream = _git(root, "rev-parse", "--symbolic-full-name", "@{u}").stdout.strip()
    if not upstream.startswith("refs/remotes/origin/"):
        return False  # a local branch or another remote (a private fork) is not the public origin
    head = _git(root, "rev-parse", f"HEAD:{relative}")
    pushed = _git(root, "rev-parse", f"{upstream}:{relative}")
    if head.returncode or pushed.returncode or head.stdout.strip() != pushed.stdout.strip():
        return False
    if _git(root, "diff", "--quiet", "HEAD", "--", relative).returncode:
        return False
    return visibility(root) == "public"


READS_ANYWHERE = {"openai"}  # the Codex CLI's read-only sandbox still reads the whole disk; an injected prompt could send it on


def allowed(level: str, mode: str, provider: str) -> bool:
    if level == "private" or mode == "off":
        return False
    if level == "public":
        return True
    if provider in READS_ANYWHERE:
        return False
    return mode == "personal" or provider in SAME_HOST


# Backends -------------------------------------------------------------------------------------------------------

def _key(path: Path) -> str:
    if os.name != "nt" and path.stat().st_mode & 0o077:
        raise AgfError(f"{path} is readable by others; run chmod 600 on it")
    return path.read_text(encoding="utf-8").strip()


# Workers AI ends a reply at 256 tokens unless max_tokens says otherwise; a reasoning model (gpt-oss) then
# used them all before answering and returned empty content (2026-12-04).
CLOUDFLARE_MAX_TOKENS = 4096


def estimate_tokens(text: str) -> int:
    """A deliberately high estimate: 3 ASCII characters or 2/3 of any other character per token.

    59 KB of Rust and diff was 16,381 tokens on Groq (3.6 bytes a token, 2026-12-05), so code comes out about 20 % high."""
    ascii_count = len(text.encode("ascii", "ignore"))
    return math.ceil(ascii_count / 3 + (len(text) - ascii_count) * 1.5)


def _read_all(request, deadline: float) -> bytes:
    """The whole response by the deadline. urllib's timeout covers one socket operation, so an answer that keeps
    arriving a few bytes at a time never reaches it (a free model streamed for over 20 minutes under --timeout 600)."""
    with urllib.request.urlopen(request, timeout=max(1.0, deadline - time.monotonic())) as response:
        chunks = []
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("the answer was still arriving at the deadline")
            chunk = response.read1(65536)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)


def _by_deadline(function, seconds: float):
    """Run function in a worker thread and stop waiting after seconds; the status line and headers can also come slowly.
    A late worker ends at its next read, because _read_all checks the same deadline."""
    box = {}

    def work():
        try:
            box["value"] = function()
        except BaseException as exc:  # handed to the caller below
            box["error"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise TimeoutError(f"no complete answer within {seconds:g} s")
    if "error" in box:
        raise box["error"]
    return box["value"]


def call_gateway(model: str, prompt: str, config: dict, timeout: int) -> dict:
    if model.startswith("openrouter/") and not model.endswith(":free"):
        return {"ok": False, "error": f"{model} is not a :free model; OpenRouter credit is never spent"}
    try:
        key = _key(Path(config["key_file"]).expanduser())
    except (OSError, KeyError, AgfError) as exc:
        return {"ok": False, "error": f"gateway key: {exc}"}
    request_body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "disable_fallbacks": True}
    if model.startswith("cloudflare/"):
        request_body["max_tokens"] = CLOUDFLARE_MAX_TOKENS
    body = json.dumps(request_body).encode("utf-8")
    request = urllib.request.Request(config["url"], data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    deadline = time.monotonic() + timeout
    try:
        data = json.loads(_by_deadline(lambda: _read_all(request, deadline), timeout).decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        with exc:
            return {"ok": False, "error": f"http {exc.code}: {exc.read().decode('utf-8', 'replace')[:200]}"}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {"ok": False, "error": f"gateway: {str(exc)[:200]}"}
    choice = (data.get("choices") or [{}])[0]
    text = ((choice.get("message") or {}).get("content") or "").strip()
    # An answer that stopped at the limit looks complete to whoever reads it: the next model is asked instead (2026-12-25).
    problem = "empty answer" if not text else "the answer was cut off at the model's limit" if choice.get("finish_reason") == "length" else None
    return {"ok": problem is None, "text": text, "tokens": data.get("usage", {}), "error": problem}


def _claude_cli() -> str | None:
    found = shutil.which("claude")
    if found:
        return found
    versions = Path.home() / ".local/share/claude/versions"
    candidates = sorted(versions.iterdir(), key=lambda p: [int(x) for x in re.findall(r"\d+", p.name)]) if versions.is_dir() else []
    return str(candidates[-1]) if candidates else None


def call_claude(model: str, prompt: str, timeout: int) -> dict:
    """One headless Claude Code call with no tools, no MCP and no user settings."""
    cli = _claude_cli()
    if not cli:
        return {"ok": False, "error": "the claude CLI is not on PATH"}
    env = {name: os.environ[name] for name in ("HOME", "PATH", "LANG", "TERM", "USERPROFILE", "APPDATA", "SYSTEMROOT") if name in os.environ}
    argv = [cli, "-p", "--model", model, "--output-format", "json", "--no-session-persistence", "--tools", "",
            "--setting-sources", "project", "--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": {}}),
            "--max-budget-usd", str(PER_CALL_USD)]
    with tempfile.TemporaryDirectory(prefix="agf-ask-") as work:
        try:
            process = subprocess.run(argv, input=prompt.encode("utf-8"), cwd=work, env=env, capture_output=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"ok": False, "error": f"claude: {str(exc)[:200]}"}
    try:
        data = json.loads(process.stdout.decode("utf-8", "replace"))
    except ValueError:
        return {"ok": False, "error": "claude printed no JSON"}
    text = (data.get("result") or "").strip()
    if re.search(r"hit your .{0,20}limit|usage limit", text, re.I):
        return {"ok": False, "error": "claude usage limit"}
    return {"ok": process.returncode == 0 and not data.get("is_error") and bool(text), "text": text,
            "cost_usd": data.get("total_cost_usd") or 0, "tokens": data.get("usage", {}), "error": None if text else "empty answer"}


def codex_cli() -> tuple[str | None, str | None]:
    """(the Codex CLI to run, or None and the reason)."""
    given = os.environ.get("AGF_CODEX")
    if given:
        chosen = Path(given)
        # Only an existing file named codex: the variable may not pick some other program to run.
        if not (chosen.is_absolute() and chosen.is_file() and chosen.name.lower() in {"codex", "codex.exe"}):
            return None, "AGF_CODEX must be the absolute path of an existing codex executable"
        return str(chosen), None
    found = shutil.which("codex")
    return found, None if found else "the codex CLI is not on PATH (set AGF_CODEX)"


def call_codex(prompt: str, timeout: int, model: str | None = None) -> dict:
    """codex exec in its read-only sandbox; the last message is read from --output-last-message. Without a model
    the CLI uses the account's default."""
    cli, problem = codex_cli()
    if not cli:
        return {"ok": False, "error": problem}
    with tempfile.TemporaryDirectory(prefix="agf-codex-") as work:
        out = Path(work) / "last.txt"
        argv = [cli, "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--color", "never",
                *(["-m", model] if model else []), "-o", str(out), "--", prompt]
        shown = argv[:-1] + ["<prompt>"]
        try:
            process = subprocess.run(argv, cwd=work, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"ok": False, "error": f"codex: {str(exc)[:200]}", "argv": shown}
        text = out.read_text(encoding="utf-8", errors="replace").strip() if out.is_file() else ""
    error = None if text else (process.stderr.decode("utf-8", "replace")[-200:] or "empty answer")
    return {"ok": process.returncode == 0 and bool(text), "text": text, "argv": shown, "error": error}


# Daily cap for the fallback ---------------------------------------------------------------------------------------

def _ledger() -> Path:
    return Path(os.environ.get("AGF_ASK_LEDGER") or profiles.user_path().parent / "ask-ledger.jsonl")


def spent_today() -> float:
    today = datetime.date.today().isoformat()
    try:
        lines = _ledger().read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0.0
    total = 0.0
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("date") == today:
            total += float(entry.get("usd") or 0)
    return total


def _record_spend(usd: float, model: str, note: str) -> None:
    path = _ledger()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"date": datetime.date.today().isoformat(), "usd": usd, "model": model, "note": note}) + "\n")


class _LedgerLock:
    """Serializes check-and-reserve across processes where the platform allows it (fcntl on POSIX, msvcrt on Windows)."""

    def __enter__(self):
        path = _ledger().with_suffix(".lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = path.open("a+b")
        try:
            import fcntl
            fcntl.flock(self.handle, fcntl.LOCK_EX)
        except ImportError:
            import msvcrt
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_LOCK, 1)
        return self

    def __exit__(self, *args):
        try:
            import fcntl
            fcntl.flock(self.handle, fcntl.LOCK_UN)
        except ImportError:
            import msvcrt
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
        self.handle.close()


def call_claude_capped(model: str, prompt: str, timeout: int, daily_usd: float) -> dict:
    """call_claude under the daily cap: 0.25 USD is reserved before the call and kept when the cost is unknown."""
    with _LedgerLock():
        if spent_today() + PER_CALL_USD > daily_usd + 1e-9:
            return {"ok": False, "error": f"the daily cap of {daily_usd} USD for {model} would be passed; stopping", "cost_usd": 0}
        _record_spend(PER_CALL_USD, model, "reserved")
    result = call_claude(model, prompt, timeout)
    cost = result.get("cost_usd")
    if isinstance(cost, (int, float)) and cost >= 0:
        _record_spend(min(float(cost), PER_CALL_USD) - PER_CALL_USD, model, "settled")  # the CLI stops a call at the 0.25 USD budget
    return result


# The call -----------------------------------------------------------------------------------------------------

def _event(root: Path, record: dict) -> None:
    folder = root / ".agf/history"
    if not folder.is_dir():
        return
    try:
        with (folder / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"time": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "kind": "ask", **record},
                                    ensure_ascii=False) + "\n")
    except OSError:
        pass


# Splitting a review (2026-12-06) ----------------------------------------------------------------------------------

SPLIT_NOTE = ("This is piece {number} of {total} of one change, cut to fit the model's input limit. The index below lists every "
              "function in the whole change. Report findings only about code shown in this piece. Code that the index lists but "
              "this piece does not show exists and is reviewed in another piece: do not report it as missing and do not guess "
              "what it does.")
SPLIT_MARGIN = 100  # tokens kept free in every piece for the joins
MIN_ROOM = 1000  # below this, the prompt and index leave too little room for code
DIFF_FILE = re.compile(r"(?m)^(?=diff --git )")
PLAIN_DIFF_FILE = re.compile(r"(?m)^(?=--- \S.*\n\+\+\+ )")
HUNK = re.compile(r"(?m)^(?=@@ )")
DEFINITION = re.compile(r"^\s*(?:(?:pub(?:\([^)]*\))?|export|default|static|async|unsafe|extern|const)\s+)*"
                        r"(?:def|class|fn|func|function\*?|struct|enum|trait|impl|interface)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)")
C_DEFINITION = re.compile(r"^(?!(?:if|for|while|switch|return|else|do|case|goto|sizeof)\b)[A-Za-z_][\w*&:<>, ]*?[\s*&]([A-Za-z_]\w*)\s*\([^;]*$")
C_SUFFIXES = (".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".hxx")


def _diff_sections(content: str) -> list[str] | None:
    pattern = DIFF_FILE if DIFF_FILE.search(content) else PLAIN_DIFF_FILE if PLAIN_DIFF_FILE.search(content) else None
    return [part for part in pattern.split(content) if part] if pattern else None


def _diff_path(section: str) -> str | None:
    found = re.search(r"(?m)^\+\+\+ (?:b/)?(\S+)", section)
    if found and found.group(1) != "/dev/null":
        return found.group(1)
    found = re.search(r"(?m)^--- (?:a/)?(\S+)", section) or re.search(r"(?m)^diff --git a/\S+ b/(\S+)", section)
    return found.group(1) if found else None


def _definitions(lines, path: str) -> list[str]:
    c_family = path.lower().endswith(C_SUFFIXES)
    names = []
    for line in lines:  # in C, "static struct ring *ring_alloc(" is a function, not a struct
        found = (c_family and C_DEFINITION.match(line)) or DEFINITION.match(line)
        if found:
            names.append(found.group(1))
    return names


def build_index(sources: list) -> str:
    """File and function names of the whole change: from hunk headers and changed lines of a diff, from definitions otherwise.
    One row per file: a change cut into many sections of the same file listed it once per section (2026-12-07, the S17
    index measurement), which tripled the index and pushed pieces past Groq's limit."""
    names: dict[str, list[str]] = {}
    for name, content in sources:
        sections = _diff_sections(content)
        for section in sections if sections is not None else [None]:
            if section is None:
                path, lines = name, content.splitlines()
            else:
                path = _diff_path(section)
                if not path:
                    continue
                lines = []  # hunk headers name the enclosing function; changed lines may define new ones
                for line in section.splitlines():
                    header = re.match(r"@@[^@]*@@ ?(.*)$", line)
                    if header:
                        lines.append(header.group(1))
                    elif line[:1] in ("+", "-") and not line.startswith(("+++", "---")):
                        lines.append(line[1:])
            names.setdefault(path, []).extend(_definitions(lines, path))
    rows = [f"- {path}: {', '.join(dict.fromkeys(found)) if found else '(no function names found)'}" for path, found in names.items()]
    return "Index of the whole change (generated: file and function names only):\n" + "\n".join(rows)


def _blocks(text: str) -> list[str]:
    """Top-level blocks: a new one starts at an unindented line after a blank line."""
    blocks, current, blank = [], [], False
    for line in text.splitlines(keepends=True):
        if current and blank and line[:1] not in ("", " ", "\t", "\r", "\n"):
            blocks.append("".join(current))
            current = []
        current.append(line)
        blank = not line.strip()
    if current:
        blocks.append("".join(current))
    return blocks


def _pack(items: list, room: int) -> list[str]:
    """Join items in order into pieces of at most room tokens; an item that alone is too large is cut at lines, then characters."""
    parts = []
    step = max(1, int(room / 1.5))
    for item in items:
        if estimate_tokens(item) <= room:
            parts.append(item)
            continue
        for line in item.splitlines(keepends=True):
            parts += [line] if estimate_tokens(line) <= room else [line[start:start + step] for start in range(0, len(line), step)]
    pieces, current, size = [], [], 0
    for part in parts:
        cost = estimate_tokens(part)
        if current and size + cost > room:
            pieces.append("".join(current))
            current, size = [], 0
        current.append(part)
        size += cost
    if current:
        pieces.append("".join(current))
    return pieces


def _units(name: str, content: str, room: int) -> list[str]:
    """A file whole when it fits; otherwise a diff by file sections, then hunks under a repeated file header; other text by blocks."""
    head = f"=== {name} ===\n"
    if estimate_tokens(head + content) <= room:
        return [head + content]
    sections = _diff_sections(content)
    if sections is None:
        return [head + chunk for chunk in _pack(_blocks(content), max(200, room - estimate_tokens(head)))]
    units = []
    for section in sections:
        if estimate_tokens(head + section) <= room:
            units.append(head + section)
            continue
        first, *hunks = HUNK.split(section)
        if not hunks:
            first, hunks = "", [first]
        lead = head + first
        if estimate_tokens(lead) > room // 2:  # a long preamble such as a commit message is cut like any text
            lead, hunks = head, [first] + hunks
        units += [lead + chunk for chunk in _pack(hunks, max(200, room - estimate_tokens(lead)))]
    return units


def split_pieces(sources: list, room: int) -> list[str]:
    """Pieces of at most room tokens. Whole files are kept together; the caller's grouping (one --file per feature) is the
    preferred boundary, and only a file that alone does not fit is cut."""
    units = [unit if unit.endswith("\n") else unit + "\n" for name, content in sources for unit in _units(name, content, room - 2)]
    return [piece.rstrip("\n") for piece in _pack([unit + "\n" for unit in units], room)]


def _covers(piece: str) -> list[str]:
    names = list(dict.fromkeys(re.findall(r"(?m)^=== (.+) ===$", piece) + re.findall(r"(?m)^\+\+\+ (?:b/)?(\S+)", piece)))
    names = [name for name in names if name != "/dev/null"]
    return names[:8] + ([f"and {len(names) - 8} more"] if len(names) > 8 else [])


def _may_take(name: str, entry: dict, level: str, mode: str) -> str | None:
    """Why this model may not take data of this level, or None."""
    if not allowed(level, mode, entry.get("provider", "")):
        return f"{level} data may not go to {entry.get('provider')} in {mode} mode"
    if entry.get("public_only") and level != "public":
        return f"{name} takes public data only ({entry['public_only']})"
    return None


LATE = "not tried: the total deadline of {seconds:g} s was reached"


def _try_models(text: str, order: list, models: dict, level: str, mode: str, scope: Path, timeout: int, dry_run: bool,
                report: dict, paced: dict, deadline: tuple[float, float] | None = None) -> tuple[list, dict | None, str | None]:
    """The first model in order that takes and answers text: (attempts, result, model).
    deadline is (monotonic end, seconds) for the whole call; each model waits at most until then (2026-12-06)."""
    tokens = estimate_tokens(text)
    cap = models.get("fallback") or {}
    attempts = []
    for name in order:
        entry = models["models"][name]
        attempt = {"model": name}
        attempts.append(attempt)
        refusal = _may_take(name, entry, level, mode)
        if refusal:
            attempt["error"] = refusal
            continue
        limit = entry.get("limit")
        if limit and tokens > limit["tokens"]:
            attempt["error"] = f"about {tokens} tokens, above its limit of {limit['tokens']} per {limit['per']} (models.json); skipped"
            continue
        if dry_run:
            attempt["error"] = "dry run"
            continue
        left = deadline[0] - time.monotonic() if deadline else math.inf
        if left <= 0:
            attempt["error"] = LATE.format(seconds=deadline[1])
            continue
        if limit and limit["per"] == "minute":  # pieces to a per-minute limit go one a minute
            wait = paced.get(name, -math.inf) + 60 - time.monotonic()
            if wait >= left:
                attempt["error"] = LATE.format(seconds=deadline[1]) + " before its per-minute limit allowed the next piece"
                continue
            if wait > 0:
                time.sleep(wait)
                left -= wait
            paced[name] = time.monotonic()
        allowed_s = timeout if left == math.inf else min(timeout, left)  # the exact time left, not rounded up (review)
        if entry["backend"] == "claude":
            daily = float(cap.get("daily_usd", 1.0))
            granted = grants.spend_cap(scope)  # the user's spend grant raises the daily cap to its amount (2026-12-06)
            result = call_claude_capped(name, text, allowed_s, max(daily, granted) if granted else daily)
            if isinstance(result.get("cost_usd"), (int, float)):
                report["spent_usd"] += float(result["cost_usd"])
        elif entry["backend"] == "codex":
            result = call_codex(text, allowed_s)
        else:
            if "gateway_news" not in report:
                report["gateway_news"] = _news(models["gateway"], mode)
            if report["gateway_news"].get("refuse"):
                attempt["error"] = report["gateway_news"]["refuse"]
                continue
            result = call_gateway(name, text, models["gateway"], allowed_s)
        attempt.update({key: result[key] for key in ("error", "argv") if result.get(key)})
        if result.get("ok"):
            return attempts, result, name
    return attempts, None, None


def _warnings(report: dict, models: dict, chosen: bool) -> list[str]:
    """What the caller must know about who answered (2026-12-12: the gateway had stopped, the fallback reviewed the change
    and it was first taken for a review by another family)."""
    found = []
    if report["task"] == "review" and not chosen:
        answers = [item["model"] for item in report.get("pieces") or [{"model": report["model"]}]]
        by_claude = [name for name in answers if name and models["models"][name]["backend"] == "claude"]
        if by_claude:
            what = f"{len(by_claude)} of {len(answers)} pieces were" if "pieces" in report else "The review was"
            found.append(f"{what} answered by {by_claude[0]}, because no earlier model in the order did (see attempts). If a Claude model "
                         "wrote the change, this is not a review by another family: say so in the review, or ask again later.")
    sent = [attempt for attempt in report["attempts"] if models["models"][attempt["model"]]["backend"] == "gateway"
            and (not attempt.get("error") or attempt["error"].startswith(("gateway: ", "http ")))]
    if sent and all((attempt.get("error") or "").startswith("gateway: ") for attempt in sent) and not _gateway_up(models["gateway"]["url"]):
        found.append(f"The gateway at {models['gateway']['url']} did not answer, so none of its models was reached; start it and ask again.")
    if (keyless := [attempt for attempt in report["attempts"] if (attempt.get("error") or "").startswith("gateway key: ")]) and not _has_key(models):
        found.append(f"{len(keyless)} models were skipped: {NO_GATEWAY}")
    return found


def run_ask(task: str, files: list, prompt: str, root: str | Path, models_path: str | Path | None = None, model: str | None = None,
            fallback: bool = True, dry_run: bool = False, timeout: int = 300, split: bool = False, index: str | None = None,
            piece_tokens: int | None = None, deadline: float | None = None) -> dict:
    started = time.monotonic()
    root = Path(root).resolve()
    models = load_models(models_path)
    home = project_root(root)
    if deadline is not None and deadline <= 0:
        raise AgfError("--deadline must be a positive number of seconds")
    clock = (started + deadline, deadline) if deadline else None
    if split and task != "review":
        raise AgfError("--split is for --task review")
    if (index or piece_tokens is not None) and not split:
        raise AgfError("--index and --piece-tokens go with --split")
    if piece_tokens is not None and piece_tokens <= 0:
        raise AgfError("--piece-tokens must be a positive number")
    # Each file is judged by the project that holds it; the strictest mode wins (Phase 5 review, H1).
    named = list(files) + ([index] if index else [])
    modes = [mode_of(root)] + [mode_of(Path(item).expanduser().resolve()) for item in named if project_root(Path(item).expanduser().resolve())]
    mode = max(modes, key=lambda value: STRICTNESS[value])
    if mode == "off":
        raise AgfError(f"{home or root} has data_mode off (or no usable mode); agf ask sends nothing from it "
                       "(the user turns it on: agf install --add other-models --data-mode personal, or commercial to send published files only)")
    if model:
        if model not in models["models"]:
            raise AgfError(f"{model} is not in models.json; measure it and add it first")
        if model.startswith("openrouter/") and not model.endswith(":free"):
            raise AgfError(f"{model} is not a :free model; OpenRouter credit is never spent")
        order = [model]
    else:
        if task not in models["tasks"]:
            raise AgfError(f"Unknown task {task}; known: {', '.join(sorted(models['tasks']))}")
        order = list(models["tasks"][task]["order"])
    cap = models.get("fallback") or {}
    if fallback and not model and cap.get("model") and cap["model"] not in order:
        order.append(cap["model"])
    # What is being sent, and its level; each file is read once.
    scope = home or root  # the agf project, or --root when there is none
    sources, index_text, levels, blocked = [], None, [], []
    for number, item in enumerate(named):
        path = Path(item).expanduser().resolve()
        try:
            content = read_text(path)
        except OSError as exc:
            raise AgfError(f"Cannot read {item}: {exc}") from exc
        level, reason = classify(path, root, text=content)
        named_secret = scan_text(path.name)  # names go out too: headers and the split index (Codex review 2026-12-15)
        if named_secret and level != "private":
            level, reason = "private", f"its name: {named_secret}"
        inside = path == scope or scope in path.parents
        other_project = project_root(path) not in (None, scope)
        if level == "project" and (not inside or other_project):
            level, reason = "private", "it is outside the project this call runs for, and not published"
        levels.append(level)
        if level == "private":
            blocked.append({"file": str(item), "reason": reason})
        elif number == len(files):  # the --index file
            index_text = content.strip()
        else:
            sources.append((path.name, content))
    why = scan_text(prompt or "")
    if why:
        blocked.append({"file": "<prompt>", "reason": why})
    secret_scan = "not needed: something is already private"
    if not blocked:
        texts = [(str(item), f"{name}\n{text}") for item, (name, text) in zip(files, sources)] + ([(str(index), index_text)] if index_text else [])
        found, secret_scan = gitleaks_check(texts + ([("<prompt>", prompt)] if prompt else []))
        blocked += found
    levels.append("project" if prompt else "public")
    level = "private" if blocked else ("project" if "project" in levels else "public")
    report = {"command": "ask", "task": task, "root": str(home or root), "data_mode": mode, "data_mode_from": "manifest" if home else "default",
              "level": level, "files": len(files), "secret_scan": secret_scan,
              "attempts": [], "model": None, "text": None, "ok": False, "spent_usd": 0.0}
    events = home or root
    if blocked:
        report.update(blocked=blocked, summary="Private data is never sent; nothing was sent.", _exit_code=5)
        _event(events, {"task": task, "ok": False, "blocked": len(blocked), "level": level})
        return report
    paced = {}
    # --split works out its pieces first, so a mistake in it stops the call before anything is sent.
    plan = _plan_pieces(sources, index_text, prompt, order, models, level, mode, piece_tokens) if split else None
    # The whole change goes to the order first, also with --split: a model that sees all of it does not report code
    # from another piece as missing (Z9, 2026-12-12).
    text = "\n\n".join(([prompt] if prompt else []) + [f"=== {name} ===\n{content}" for name, content in sources])
    report["estimated_tokens"] = estimate_tokens(text)
    report["attempts"], result, name = _try_models(text, order, models, level, mode, scope, timeout, dry_run, report, paced, clock)
    if result:
        report.update(model=name, text=result["text"], ok=True, tokens=result.get("tokens", {}))
    whole_would_go = next((attempt["model"] for attempt in report["attempts"] if attempt.get("error") == "dry run"), None)
    if split and not result and not whole_would_go:
        report["attempts"] = [{"piece": "whole", **attempt} for attempt in report["attempts"]]
        _ask_in_pieces(report, plan, prompt, order, models, level, mode, scope, timeout, dry_run, paced, clock)
        report["summary"] = (f"No model {'can take' if dry_run else 'answered'} the whole change (about {report['estimated_tokens']} "
                             "tokens), so it is split. " + report["summary"])
    elif split:
        report["split"] = {"pieces": 0, "sent_whole": True}
        report["summary"] = (f"Answered by {report['model']} after {len(report['attempts'])} attempt(s); the whole change was sent, not split."
                             if result else f"Dry run: nothing was sent; the whole change (about {report['estimated_tokens']} tokens) "
                             f"would go first to {whole_would_go}, and into {len(plan['pieces'])} piece(s) only if no model answers it.")
    else:
        too_large = any("above its limit" in (attempt.get("error") or "") for attempt in report["attempts"])
        report["summary"] = (f"Answered by {report['model']} after {len(report['attempts'])} attempt(s)." if report["ok"]
                             else "Dry run: nothing was sent." if dry_run else "No model answered; see attempts."
                             + (f" The input is about {report['estimated_tokens']} tokens; --split sends it in pieces that fit."
                                if too_large and task == "review" else ""))
    if clock and any((attempt.get("error") or "").startswith("not tried: the total deadline") for attempt in report["attempts"]):
        report["deadline_reached"] = True
        report["summary"] += f" The total deadline of {deadline:g} s was reached; the models or pieces after it were not tried."
    warnings = _warnings(report, models, bool(model))
    if report.get("gateway_news", {}).get("warn"):
        warnings.append(report["gateway_news"]["warn"])
    if not home and level == "project":
        warnings.append("Nobody chose a data mode for this folder, so the default (personal) applied: unpublished files may go to the listed "
                        "models. For a commercial product, install AGF with --data-mode commercial.")
    if warnings:
        report["warnings"] = warnings
        report["summary"] = " ".join([report["summary"], *warnings])
    report["_exit_code"] = 0 if report["ok"] or dry_run else 1
    _event(events, {"task": task, "model": report["model"], "ok": report["ok"], "attempts": len(report["attempts"]), "level": level,
                    "files": len(files), "tokens": report.get("tokens", {}), "spent_usd": round(report["spent_usd"], 4),
                    **({"pieces": len(report.get("pieces", []))} if split else {})})
    return report


def _plan_pieces(sources: list, index_text: str | None, prompt: str, order: list, models: dict, level: str, mode: str,
                 piece_tokens: int | None) -> dict:
    """--split: the piece size, the index and the pieces, worked out before anything is sent."""
    limits = [models["models"][name]["limit"]["tokens"] for name in order
              if models["models"][name].get("limit") and not _may_take(name, models["models"][name], level, mode)]
    budget = piece_tokens or (min(limits) if limits else None)
    if not budget:
        raise AgfError("--split needs --piece-tokens: no model this call may use records a token limit in models.json")
    given = index_text is not None
    index_text = index_text or build_index(sources)
    fixed = estimate_tokens("\n\n".join([prompt or "", SPLIT_NOTE.format(number=999, total=999), index_text]))
    room = budget - fixed - SPLIT_MARGIN
    if room < MIN_ROOM:
        raise AgfError(f"the prompt, the note and the index take about {fixed} of the {budget} tokens a piece may have; "
                       "shorten them (a shorter --index) or give a larger --piece-tokens")
    return {"budget": budget, "index": index_text, "given": given, "pieces": split_pieces(sources, room) or [""]}


def _ask_in_pieces(report: dict, plan: dict, prompt: str, order: list, models: dict, level: str, mode: str, scope: Path, timeout: int,
                   dry_run: bool, paced: dict, deadline: tuple[float, float] | None = None) -> None:
    """--split: every piece carries the prompt, a note, and the index of the whole change; the answers are joined in order."""
    pieces, budget, index_text = plan["pieces"], plan["budget"], plan["index"]
    report.update(split={"pieces": len(pieces), "piece_tokens": budget, "index": "given" if plan["given"] else "generated (names only)"},
                  pieces=[])
    answers, used = [], []
    for number, piece in enumerate(pieces, 1):
        text = "\n\n".join(([prompt] if prompt else []) + [SPLIT_NOTE.format(number=number, total=len(pieces)), index_text, piece])
        attempts, result, name = _try_models(text, order, models, level, mode, scope, timeout, dry_run, report, paced, deadline)
        report["attempts"] += [{"piece": number, **attempt} for attempt in attempts]
        item = {"piece": number, "covers": _covers(piece), "estimated_tokens": estimate_tokens(text), "model": name, "ok": bool(result)}
        if result:
            item["tokens"] = result.get("tokens", {})
            used.append(name)
        report["pieces"].append(item)
        title = f"=== piece {number} of {len(pieces)} ({', '.join(item['covers']) or 'no files'})"
        answers.append(f"{title}, answered by {name} ===\n{result['text']}" if result else f"{title}: no model answered ===")
    answered = sum(1 for item in report["pieces"] if item["ok"])
    report.update(ok=answered == len(pieces), model=", ".join(dict.fromkeys(used)) or None, text="\n\n".join(answers) if answered else None)
    report["summary"] = (f"Dry run: nothing was sent; the input would go in {len(pieces)} piece(s) of at most {budget} tokens." if dry_run else
                         f"Split into {len(pieces)} piece(s) of at most {budget} tokens; {answered} of {len(pieces)} answered. Each piece "
                         "saw only its own code and the index of the whole change: check findings about code outside a piece against the "
                         "whole change, and say in the review that the first pass was split.")


NO_GATEWAY = ("this machine has no gateway for free models. That is fine: agf ask is optional, and the work can be done in the conversation "
              "itself. To set one up, see docs/setup.md in the framework folder.")


def _has_key(models: dict) -> bool:
    return Path(models["gateway"].get("key_file", "")).expanduser().is_file()


def _news(gateway: dict, mode: str) -> dict:
    """Security news about the program that is the gateway, before it gets any text (2026-12-25; LiteLLM has had two poisoned releases)."""
    if not gateway.get("tool"):
        return {}
    version = None
    try:  # LiteLLM 1.111.0 tells its version nowhere else without a login
        with urllib.request.urlopen(gateway["url"].split("/v1/", 1)[0] + "/openapi.json", timeout=5) as response:
            version = json.loads(response.read(20_000_000))["info"]["version"]
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        pass  # then the version in docs/third-party.json counts
    return alerts.before_use(gateway["tool"], version, mode == "commercial")


def _gateway_up(url: str) -> bool:
    base = url.split("/v1/", 1)[0]
    try:
        with urllib.request.urlopen(base + "/health/liveliness", timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _view(value: dict) -> list[str] | None:
    """For a person, --list: whether it can be used here, and which models come first for each kind of work."""
    if "tasks" not in value:
        return None
    rows = [f"Gateway: {'answers' if value['gateway_reachable'] else 'does not answer'}; its key is {'here' if value['gateway_key'] else 'not on this machine'}.",
            f"Spent today on the fallback: {value['spent_today_usd']} US dollars."]
    if value["gateway_key"]:
        for name, task in value["tasks"].items():
            rows += [f"{name}: {task['purpose']}", f"    asks in this order: {', '.join(task['order'])}"]
    return rows


def _list(models_path: str | None) -> dict:
    models = load_models(models_path)
    key = _has_key(models)
    return {"command": "ask", "gateway_reachable": _gateway_up(models["gateway"]["url"]), "gateway_key": key,
            **({} if key else {"summary": NO_GATEWAY[0].upper() + NO_GATEWAY[1:]}), "tasks": {name: entry for name, entry in models["tasks"].items()},
            "models": {name: {key: entry.get(key) for key in ("backend", "provider", "measured", "terms", "limit")} for name, entry in models["models"].items()},
            "fallback": models.get("fallback"), "spent_today_usd": round(spent_today(), 4), "_exit_code": 0}


def register(subparsers) -> None:
    parser = subparsers.add_parser("ask", help="Send mechanical work to a measured model (free first), never private data")
    parser.add_argument("--task", default="check", help="review, summary, quick-check or check (see --list)")
    parser.add_argument("--file", action="append", default=[], help="A file to send (repeatable); private files stop the call")
    parser.add_argument("--prompt", help="The instruction; or --prompt-file")
    parser.add_argument("--prompt-file")
    parser.add_argument("--root", default=".", help="The project whose data mode applies (default: current directory)")
    parser.add_argument("--model", help="One model from models.json instead of the task's order")
    parser.add_argument("--no-fallback", action="store_true", help="Do not fall back to Claude Haiku")
    parser.add_argument("--dry-run", action="store_true", help="Check the data and show the order without sending")
    parser.add_argument("--timeout", type=int, default=300, help="Seconds each model has for its whole answer (default 300)")
    parser.add_argument("--deadline", type=float, help="Seconds for the whole call, all models and pieces together; models and pieces "
                                                       "left when it is reached are not tried (default: no total limit)")
    parser.add_argument("--split", action="store_true",
                        help="--task review: offer the whole change to the order first; only when no model answers it, send it in pieces that "
                             "fit the models' token limits, each with an index of the whole change; give one --file per feature, since "
                             "only a file that alone does not fit is cut")
    parser.add_argument("--index", help="With --split: a short index of every function in the whole change (name, file, one-line "
                                        "purpose); generated from the files, names only, when missing")
    parser.add_argument("--piece-tokens", type=int, help="With --split: the most tokens a piece may have (default: the smallest limit in "
                                                         "models.json among the models this call may use)")
    parser.add_argument("--models", help="Another models.json (tests)")
    parser.add_argument("--list", action="store_true", help="Show tasks, models and today's fallback spend")

    def run(args):
        if args.list:
            return _list(args.models)
        prompt = args.prompt or ""
        if args.prompt_file:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8")
            level, reason = classify(args.prompt_file, args.root)
            if level == "private":
                raise AgfError(f"{args.prompt_file}: {reason}; nothing was sent")
        return run_ask(args.task, args.file, prompt, args.root, models_path=args.models, model=args.model,
                       fallback=not args.no_fallback, dry_run=args.dry_run, timeout=args.timeout, split=args.split,
                       index=args.index, piece_tokens=args.piece_tokens, deadline=args.deadline)

    parser.set_defaults(func=run, terminal_view=_view)
