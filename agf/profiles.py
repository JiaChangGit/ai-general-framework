"""Read explicit preferences without changing host settings or permissions."""

from __future__ import annotations

import copy
from datetime import date
import os
from pathlib import Path
import re

from .common import AgfError, json_text, read_json, user_folder, within, write_text


def user_path():
    base = user_folder("APPDATA", "AppData", "Roaming") if os.name == "nt" else user_folder("XDG_CONFIG_HOME", ".config")
    return base / "ai-general-framework" / "profile.json"


# The owner layer ships in the public framework repo, so it holds only the four
# categories the owner chose to publish, and nothing that identifies a person.
OWNER_KEYS = ("version", "language", "coding", "writing", "tools", "workflow")
PRIVATE = (
    ("an email address", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("a home directory path", re.compile(r"(?:/home/|/Users/|/root/|[A-Za-z]:[\\/]Users[\\/]|\\\\wsl(?:\$|\.localhost)\\)[^\s/\\]+", re.I)),
    ("something that looks like a token", re.compile(r"\b(?:ghp_|gho_|ghs_|github_pat_|glpat-|sk-|xox[abps]-|AKIA|AIza|npm_)[A-Za-z0-9_-]{8,}")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a bearer token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{12,}")),
)


def owner_path():
    return Path(__file__).resolve().parents[1] / "profiles" / "owner.json"


def _strings(value, where):
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield (f"{where} (a key name)" if where else "a key name"), key
            yield from _strings(item, f"{where}.{key}" if where else key)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item, where)


def load_owner(path):
    value = load(path)
    extra = sorted(set(value) - set(OWNER_KEYS))
    if extra:
        raise AgfError(f"Owner profile {path} may only hold {', '.join(OWNER_KEYS[1:])}; move {', '.join(extra)} to your private user profile.")
    for where, text in _strings(value, ""):
        for label, pattern in PRIVATE:
            if pattern.search(text):
                raise AgfError(f"Owner profile {path}: {where} contains {label}; the owner profile is public, keep that in your private user profile.")
    return value


def merge(base, override):
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load(path):
    if Path(path).stat().st_size > 200000:
        raise AgfError("Profile exceeds 200 KB; move task-specific knowledge into conditional references.")
    value = read_json(path)
    if not isinstance(value, dict) or value.get("version") != 1:
        raise AgfError(f"Profile requires a version: 1 object: {path}")
    return value


# ---- what the user asked for along the way, sorted into three layers -------------------------------------------------

# How a person writes a login in a note, which agf/ask.py does not know: in Chinese, after a bullet, in a table, with other words around it.
_PASSWORD = r"密碼|passwords?|passwd|passphrase|passcode|pwd"
_KEY = r"金鑰|密鑰|權杖|tokens?|secrets?|credentials?|[a-z]{0,20}[_-]?key"
_AFTER = r"(?![a-z])(?:[_.-][\w.-]{0,30})?[ \t*`'\"）)\]]{0,4}(?:[（(][^）)\n]{0,30}[）)])?(?:[ \t]*(?:for|of|to|on)[ \t][^:：=\n]{1,30})?[ \t*`]{0,4}(?:[:：=|]|是|為|改成|→|\bis\b)[ \t*`'\"|「]{0,5}"
_VALUE = r"(?P<value>[!-~]{6,})"
NOTE_SECRETS = [re.compile(f"(?i)(?P<name>{name}){after}{_VALUE}") for name, after in (
    (_PASSWORD, _AFTER), (_KEY, _AFTER), (_PASSWORD, r"[ \t]+"))]
_PLACE = re.compile(r"(?i)(?:~|\.{1,2})?/[\w.@-]+(?:/[\w.@-]+)*/?|https?://[^\s@]*|[$<{%].*|1password\b.*")  # where it is kept, which is what to write instead
_VERSION = re.compile(r"(?i)[a-z]+(?:[-_ ][a-z]+)*[-_ ]?\d+(?:[.-]\d+)+")  # "token: Opus-5.6" speaks of a model
# Names with key or token inside another word, and values that switch something on or off.
_ORDINARY = re.compile(r"(?i)monkey|donkey|turkey|hockey|jockey|whiskey|keyboard|keywords?|keynote|keystone|keymap|keybindings?|keystrokes?|hotkeys?|"
                       r"shortkeys?|tokeni[sz]\w*|secretary")
_SWITCH = re.compile(r"(?i)(?:en|dis)abled|on|off|yes|no|none|never|always|required|optional|hidden|masked")
_CREDENTIAL = re.compile(r"(?i)key|token|secret|passw|pwd|credential")

LAYERS = {"framework": "useful to everyone, so the framework itself should change",
          "personal": "this user's way of working, kept on their computer, by type of work when it is not general",
          "project": "only for the project at hand"}


def pending_path(user=None):
    return (Path(user) if user else user_path()).with_name("pending.json")


def _keep(path, text):
    """Write a file of the user's own: only they can read it."""
    write_text(path, text, overwrite=True)
    if os.name != "nt":
        path.chmod(0o600)


def _pending(path):
    value = read_json(path) if path.is_file() else {"version": 1, "items": []}
    if not isinstance(value, dict) or value.get("version") != 1 or not isinstance(value.get("items"), list):
        raise AgfError(f"Not a list of pending requests: {path}")
    return value


HIDDEN = "(looks like a password or a key: not shown; drop this one)"


def _login(line):
    """A login as a person writes it in a note: a name for it, then a value no word looks like."""
    for number, pattern in enumerate(NOTE_SECRETS):
        for match in pattern.finditer(line):
            value = match["value"].rstrip("`*'\"|,;.)")
            if _PLACE.fullmatch(value) or _ORDINARY.fullmatch(match["name"]):
                continue
            kinds = [bool(re.search(kind, value)) for kind in ("[0-9]", "[a-z]", "[A-Z]")]
            if number == 0 and re.fullmatch(r"[0-9]{6,}", value):
                return True
            if number < 2 and len(value) >= 8 and kinds[0] and (kinds[1] or kinds[2]) and not (number and _VERSION.fullmatch(value)):
                return True
            if number == 2 and len(value) >= 8 and all(kinds):  # only a space in between: "password Ab3..."
                return True
    return any(pattern.search(line) and (label == "a private key" or re.search("[0-9]", pattern.search(line)[0])) for label, pattern in PRIVATE[2:])


def secret_lines(text):
    """The lines that look like a password or a key. Habits are copied into every product, so none may be among them.

    A whole word used as a password cannot be told from other words. 2026-12-27: a review wrote logins in eight ordinary
    ways that passed, and five habits that were refused; both are in tests/test_profiles.py."""
    from . import ask  # ask imports this module
    lines, found = text.split("\n"), set()
    for number in ask.secret_lines(text):
        given = ask.ASSIGNMENT.match(lines[number - 1])
        ordinary = given and (not _CREDENTIAL.search(_ORDINARY.sub("", given["name"])) or _SWITCH.fullmatch(given["value"].strip())
                              or _PLACE.fullmatch(given["value"].strip()))
        if not ordinary or ask.looks_secret(given["value"]):
            found.add(number)
    return sorted(found | {number for number, line in enumerate(lines, 1) if _login(line)})


def note(text, layer, work=None, why=None, user=None):
    """Remember what the user asked for or corrected. It changes nothing until the user confirms it."""
    text = " ".join(text.split())
    if not 4 <= len(text) <= 300:
        raise AgfError("A request is one sentence of 4 to 300 characters that stands on its own")
    if work and (layer != "personal" or not re.fullmatch(r"[a-z][a-z0-9-]{1,40}", work)):
        raise AgfError("--work goes with --layer personal and is a short name such as spec-teaching")
    if any(secret_lines(item) for item in (text, why or "")):
        raise AgfError("This looks like a password or a key, so it was not kept: habits are copied into every product. Say where it is kept instead.")
    if layer == "framework":
        for label, pattern in PRIVATE:
            if pattern.search(text):
                raise AgfError(f"The framework is public and this contains {label}")
    path = pending_path(user)
    value = _pending(path)
    same = next((item for item in value["items"] if (item["text"], item["layer"], item.get("work")) == (text, layer, work)), None)
    if same:
        same["times"] = same.get("times", 1) + 1
    else:
        same = {"id": max((item["id"] for item in value["items"]), default=0) + 1, "text": text, "layer": layer, "times": 1, "recorded_on": date.today().isoformat()}
        same.update({key: item for key, item in (("work", work), ("why", why)) if item})
        value["items"].append(same)
    _keep(path, json_text(value))
    return {"status": "NOTED", "item": same, "pending": str(path), "meaning": "Not in force. Show the list to the user at the end of the stage; accept only what they confirm."}


def pending(user=None):
    path = pending_path(user)
    items = [{**item, **{key: HIDDEN for key in ("text", "why") if secret_lines(str(item.get(key, "")))}} for item in _pending(path)["items"]]
    return {"status": "PENDING" if items else "EMPTY", "pending": str(path), "layers": LAYERS,
            "items": {layer: [item for item in items if item["layer"] == layer] for layer in LAYERS if any(item["layer"] == layer for item in items)}}


def decide(numbers, accept, root=".", user=None, layer=None, work=None, apply=False):
    """Put confirmed requests where their layer keeps them, or drop them. Files that exist are copied to .bak first."""
    path = pending_path(user)
    value = _pending(path)
    chosen = [item for item in value["items"] if item["id"] in numbers]
    if missing := sorted(set(numbers) - {item["id"] for item in chosen}):
        raise AgfError(f"No pending request has the number {', '.join(map(str, missing))}")
    secret = {item["id"] for item in chosen if secret_lines(item["text"])}  # kept before note() looked, or written into the file by hand
    if accept and secret:
        raise AgfError(f"Request {', '.join(map(str, sorted(secret)))} looks like a password or a key; habits are copied into every product. Nothing was changed: drop it.")
    targets = {"personal": Path(user) if user else user_path(), "project": Path(root) / ".agf" / "profile.json"}
    profiles, plan = {}, []
    for item in chosen:
        goes = layer or item["layer"]
        kind = work or (item.get("work") if goes == "personal" else None)
        if not accept or goes == "framework":
            plan.append({"id": item["id"], "text": HIDDEN if item["id"] in secret else item["text"], "goes_to": "dropped" if not accept else "framework: change the rule or skill it belongs to, or record it with lessons add"})
            continue
        target = targets[goes]
        if goes == "project":  # a link in the project must not lead the write somewhere else
            for name in (target, target.with_name(target.name + ".bak")):
                within(root, name)
        profile = profiles.setdefault(target, load(target) if target.is_file() else {"version": 1})
        where = profile.setdefault("work", {}).setdefault(kind, []) if kind else profile.setdefault("project_rules" if goes == "project" else "rules", [])
        if item["text"] not in where:
            where.append(item["text"])
        plan.append({"id": item["id"], "text": item["text"], "goes_to": f"{target}" + (f" (work: {kind})" if kind else "")})
    if apply:
        for target, profile in profiles.items():
            if target.is_file():
                _keep(target.with_name(target.name + ".bak"), target.read_text(encoding="utf-8-sig"))
            _keep(target, json_text(profile))
        value["items"] = [item for item in value["items"] if item["id"] not in numbers]
        _keep(path, json_text(value))
    return {"status": "DONE" if apply else "PLAN", "applied": apply, "requests": plan}


def by_work(value, work):
    """Only the habits for the work at hand; the other kinds are named, not printed, so that they cost nothing."""
    kinds = value.pop("work", {})
    if not isinstance(kinds, dict):
        raise AgfError("work in a profile is an object: a name for a type of work, then its list of habits")
    if work and work not in kinds:
        raise AgfError(f"No habits are kept for {work!r}; there are some for: {', '.join(sorted(kinds)) or 'nothing yet'}")
    if work:
        value["work"] = {work: kinds[work]}
    if others := sorted(set(kinds) - {work}):
        value["other_work_types"] = others
    return value


def show(root=".", user=None, project=None, no_user=False, no_owner=False, work=None):
    defaults = Path(__file__).resolve().parents[1] / "templates" / "profile.example.json"
    value = load(defaults)
    value.pop("status", None)
    sources = [{"kind": "framework_defaults", "path": str(defaults)}]
    owner = owner_path()
    if not no_owner and owner.is_file():
        value = merge(value, load_owner(owner))
        sources.append({"kind": "owner", "path": str(owner)})
    candidates = []
    if not no_user:
        candidates.append(("user", Path(user) if user else user_path(), user is not None))
    candidates.append(("project", Path(project) if project else Path(root) / ".agf" / "profile.json", project is not None))
    for kind, path, required in candidates:
        if path.is_file():
            value = merge(value, load(path))
            sources.append({"kind": kind, "path": str(path.resolve())})
        elif required:
            raise AgfError(f"Explicit profile is missing: {path}")
    return {"status": "RESOLVED", "profile": by_work(value, work), "sources": sources,
            "meaning": "Preferences for the current task, not authorization. Host policy and explicit task instructions still apply."}


def initialize(output, from_file=None, apply=False):
    path = Path(output)
    if path.exists() or path.is_symlink():
        raise AgfError(f"Existing profile is preserved: {path}")
    defaults = Path(__file__).resolve().parents[1] / "templates" / "profile.example.json"
    value = load(from_file or defaults)
    value.pop("status", None)
    if apply:
        write_text(path, json_text(value))
    return {"status": "CREATED" if apply else "PLAN", "output": str(path.absolute()), "profile": value,
            "applied": apply, "meaning": "Only explicitly confirmed preferences should be kept; this does not grant tool permissions."}


def register(subparsers):
    group = subparsers.add_parser("profile", help="Resolve private user and project preferences without configuring hosts")
    children = group.add_subparsers(dest="profile_action", required=True)
    item = children.add_parser("show")
    item.add_argument("--root", default=".")
    item.add_argument("--user")
    item.add_argument("--project")
    item.add_argument("--no-user", action="store_true")
    item.add_argument("--no-owner", action="store_true", help="Skip the framework owner's published preferences")
    item.add_argument("--work", help="Add the habits kept for this type of work, such as spec-teaching")
    item.set_defaults(func=lambda a: show(a.root, a.user, a.project, a.no_user, a.no_owner, a.work))
    item = children.add_parser("note", help="Remember a request or correction from the user; it changes nothing until they confirm it")
    item.add_argument("text")
    item.add_argument("--layer", required=True, choices=list(LAYERS), help="; ".join(f"{name}: {meaning}" for name, meaning in LAYERS.items()))
    item.add_argument("--work", help="With --layer personal: the type of work it belongs to")
    item.add_argument("--why", help="What happened when the user said it")
    item.add_argument("--user")
    item.set_defaults(func=lambda a: note(a.text, a.layer, a.work, a.why, a.user))
    item = children.add_parser("pending", help="Requests that wait for the user's confirmation, by layer")
    item.add_argument("--user")
    item.set_defaults(func=lambda a: pending(a.user))
    for name, accept in (("accept", True), ("drop", False)):
        item = children.add_parser(name, help="Keep requests the user confirmed" if accept else "Forget requests the user did not confirm")
        item.add_argument("ids", nargs="+", type=int)
        item.add_argument("--user")
        item.add_argument("--root", default=".")
        if accept:
            item.add_argument("--layer", choices=["personal", "project"], help="The user chose another layer than the one noted")
            item.add_argument("--work", help="Keep it for this type of work")
        item.add_argument("--apply", action="store_true")
        item.set_defaults(func=lambda a, accept=accept: decide(a.ids, accept, a.root, a.user, getattr(a, "layer", None), getattr(a, "work", None), a.apply))
    item = children.add_parser("init")
    item.add_argument("--output", default=".agf/profile.json")
    item.add_argument("--from-file")
    item.add_argument("--apply", action="store_true")
    item.set_defaults(func=lambda a: initialize(a.output, a.from_file, a.apply))
