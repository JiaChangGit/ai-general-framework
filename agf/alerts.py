"""agf check alerts: security news about the third-party tools in use, and which version to move to.

Two sources, because neither has everything: OSV.dev (known weaknesses and poisoned releases of packages) and the notices that a
project publishes on its own GitHub page. On 2026-12-25 four critical notices about LiteLLM, a week old, were only in the second.
What is asked: names and versions of public tools, nothing about the user or the project. With --target also the packages of a
project, read by osv-scanner in a container; for a commercial project the lists are downloaded and compared here instead.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import datetime
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.error
import urllib.request

from . import gate, grants, standards
from .common import AgfError, user_folder

SOURCE = Path(__file__).resolve().parents[1]
OSV, GITHUB = "https://api.osv.dev/v1/query", "https://api.github.com"
MOST = 40_000_000
WAIT_DAYS = 7  # a poisoned release is usually found within days, so a newer one is not advised at once
FRESH_HOURS = 24
MONTH_DAYS = 30
REASONS = ("vulnerable_code_not_in_execute_path", "vulnerable_code_cannot_be_controlled_by_adversary", "inline_mitigations_already_exist")
LEVELS = {"LOW": 1, "MODERATE": 2, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4, "MALICIOUS": 5}
PRE = {"dev": -5, "nightly": -5, "canary": -5, "a": -4, "alpha": -4, "b": -3, "beta": -3, "pre": -2, "preview": -2, "c": -1, "rc": -1}
STATE = user_folder("XDG_STATE_HOME", ".local", "state") / "agf" / "alerts.json"


def _get(address: str, body: dict | None = None, seconds: float = 25):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"User-Agent": "agf-check/1.0", "Accept": "application/json"}
    # Computers of GitHub Actions share an address, and GitHub answers few questions without a name. Nowhere else is a token used.
    if os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_TOKEN") and address.startswith(f"{GITHUB}/"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(urllib.request.Request(address, data=data, headers=headers), timeout=seconds) as response:
                raw = response.read(MOST + 1)
            break
        except urllib.error.HTTPError as error:
            if attempt == 2 or error.code < 500:
                raise
        except (OSError, http.client.HTTPException) as error:  # an answer that breaks off is no OSError
            if attempt == 2:
                raise OSError(f"{type(error).__name__}: {error}") from error
    if len(raw) > MOST:
        raise ValueError("the answer is too large")
    return json.loads(raw)


# --- versions ----------------------------------------------------------------------------------------------------------------

def order(version: str) -> tuple | None:
    """A value to sort versions by, or None when this is not a version with numbers."""
    found = re.match(r"\s*[vV=]*\s*(\d+(?:\.\d+)*)(.*)", str(version), re.S)
    if not found:
        return None
    numbers = [int(part) for part in found[1].split(".")]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    early = re.match(r"[-._]?(dev|nightly|canary|alpha|beta|preview|pre|rc|a|b|c)(?![a-z])[-._]?(\d*)", found[2].lower())
    later = re.match(r"(?:[-._]?post|-(?:patch|hotfix|sp|p|rev|r))[-._]?(\d*)(?![a-z])", found[2].lower())
    # -next.1, -insiders, -M1: any other word after a hyphen is a trial version too, except the ones that say it is finished.
    trial = re.match(r"-(?!(?:stable|final|ga|release|lts|jre|android)\b)[a-z]+[-._]?(\d*)", found[2].lower())
    rank = (PRE[early[1]], int(early[2] or 0)) if early else (1, int(later[1] or 0)) if later else (-5, int(trial[1] or 0)) if trial else (0, 0)
    return tuple(numbers), *rank


def _limits(text: str) -> list[list[tuple]] | None:
    """A range as people write it on GitHub, as alternatives of (sign, version): ">= 1.109.0, < 1.111.1", also without the
    comma, "1.0 - 1.4", "all versions". A version without a sign, or with =, stands for itself: "1.82.7, 1.82.8" is either. None when it cannot be read: then nobody may say that a version is not affected."""
    if re.fullmatch(r"\s*(?:all(?:\s+versions)?|\*|any)\s*", str(text or ""), re.I):
        return [[(">=", order("0"))]]
    answer = []
    for choice in str(text or "").split("||"):
        choice = re.sub(r"^\s*([vV]?\d\S*)\s+(?:-|to|through)\s+([vV]?\d\S*)\s*$", r">= \1, <= \2", choice)
        parts = [part.strip() for part in re.split(r",|\band\b|(?<=[\w.])\s+(?=[<>=])", choice) if part.strip()]
        found = [re.fullmatch(r"(<=|>=|<|>|={0,2})\s*([vV]?\d\S*)", part) for part in parts]
        if not found or not all(match and order(match[2]) for match in found):
            return None
        limits = [(match[1], order(match[2])) for match in found]
        answer += [[limit] for limit in limits if limit[0].strip("=") == ""]
        if between := [limit for limit in limits if limit[0].strip("=")]:
            answer.append(between)
    return answer


def in_range(version: str, text: str) -> bool | None:
    """Whether a version is in a range as GitHub writes it. None: the range cannot be read."""
    here, choices = order(version), _limits(text)
    if here is None or choices is None:
        return None
    return any(all({"<": here < limit, "<=": here <= limit, ">": here > limit, ">=": here >= limit}.get(sign, here == limit) for sign, limit in parts) for parts in choices)


def _between(version: str, events: list) -> bool:
    """OSV: a list of introduced, fixed and last_affected, in order."""
    here, inside = order(version), False
    if here is None:
        return False
    for event in sorted(events, key=lambda item: order(next(iter(item.values()))) or ((), 0, 0)):
        kind, value = next(iter(event.items()))
        at = order(value) or ((), 0, 0)
        if kind == "introduced" and here >= at:
            inside = True
        elif kind == "fixed" and here >= at or kind == "last_affected" and here > at:
            inside = False
    return inside


def _notice(value: dict, name: str) -> dict:
    """One record of OSV in the form used here; `hits(version)` says whether a version is affected."""
    mine = [part for part in value.get("affected") or [] if part.get("package", {}).get("name", "").lower() == name.lower()]
    listed = {version for part in mine for version in part.get("versions") or []}
    ranges = [span.get("events") or [] for part in mine for span in part.get("ranges") or [] if span.get("type") in ("SEMVER", "ECOSYSTEM")]
    names = [value["id"], *(value.get("aliases") or [])]
    bad = any(item.startswith("MAL-") for item in names) or bool(re.search(r"\bmalware\b|\bmalicious (?:code|version|package|release)", value.get("summary") or "", re.I))
    return {"id": value["id"], "names": names, "level": "MALICIOUS" if bad else str((value.get("database_specific") or {}).get("severity") or "").upper(),
            "summary": (value.get("summary") or value.get("details") or "").strip().split("\n")[0][:200], "published": (value.get("published") or "")[:10],
            "url": f"https://osv.dev/vulnerability/{value['id']}", "unclear": not listed and not any(ranges),
            "fixed": [event["fixed"] for events in ranges for event in events if event.get("fixed")], "hits": lambda version: version in listed or any(_between(version, events) for events in ranges)}


def _still_open(version: str, part: dict) -> bool:
    """One range of a notice on GitHub. A range without an end, such as ">= 1.86.0", ends at the fixed version named beside it:
    a real notice about LiteLLM was written like that and would have counted against every later version (2026-12-25)."""
    text = part.get("vulnerable_version_range")
    if not in_range(version, text):
        return False
    fixed = [order(name) for name in _patched(part)]
    ends = all(any(sign not in (">", ">=") for sign, _ in parts) for parts in _limits(text))
    return ends or not fixed or order(version) < max(fixed)


def _patched(part: dict) -> list[str]:
    return [name for name in re.findall(r"\d+(?:\.\d+)+[^\s,;]*", part.get("patched_versions") or "") if order(name)]


def _own_notice(value: dict, name: str | None) -> dict | None:
    """One notice from the GitHub page of the project."""
    parts = [part for part in value.get("vulnerabilities") or []
             if not name or not (part.get("package") or {}).get("name") or part["package"]["name"].lower().split("/")[-1] == name.lower().split("/")[-1]]
    if value.get("vulnerabilities") and not parts:
        return None  # about another package of the same project
    return {"id": value["ghsa_id"], "names": [value["ghsa_id"], *([value["cve_id"]] if value.get("cve_id") else [])], "level": str(value.get("severity") or "").upper(),
            "summary": (value.get("summary") or "").strip()[:200], "published": (value.get("published_at") or "")[:10], "url": value.get("html_url"),
            "unclear": not parts or any(_limits(part.get("vulnerable_version_range")) is None for part in parts),
            "fixed": [name for part in parts for name in _patched(part)], "hits": lambda version: any(_still_open(version, part) for part in parts)}


def merge(notices: list[dict]) -> list[dict]:
    """The same weakness under several names becomes one, with the highest level."""
    groups: list[dict] = []
    for notice in notices:
        same = [group for group in groups if set(group["names"]) & set(notice["names"])]
        parts = [part for group in same for part in group["parts"]] + [notice]
        groups = [group for group in groups if group not in same]
        first = max(parts, key=lambda part: (LEVELS.get(part["level"], 0), part["id"].startswith("GHSA"), bool(part["summary"])))
        groups.append({**first, "names": sorted({item for part in parts for item in part["names"]}), "parts": parts,
                       "unclear": all(part.get("unclear") for part in parts), "fixed": [name for part in parts for name in part.get("fixed") or []],
                       "hits": lambda version, parts=tuple(parts): any(part["hits"](version) for part in parts)})
    return groups


# --- asking ------------------------------------------------------------------------------------------------------------------

def tools(source: Path = SOURCE) -> list[dict]:
    """The third-party tools of the framework that name where their news can be found (docs/third-party.json)."""
    items = json.loads((source / "docs/third-party.json").read_text(encoding="utf-8"))["items"]
    return [item for item in items if not str(item.get("status")).startswith("removed")]


def site_packages(source: Path = SOURCE) -> list[dict]:
    """What npm installs for agf make page: every package of the lock file, not only the two that AGF asks for."""
    lock = source / "templates/site/package-lock.json"
    packages = json.loads(lock.read_text(encoding="utf-8"))["packages"] if lock.is_file() else {}
    found = {(path.split("node_modules/")[-1], entry["version"]) for path, entry in packages.items() if path}
    return [{"name": name, "version": version, "watch": {"ecosystem": "npm", "name": name}} for name, version in sorted(found)]


def ask_about(item: dict, seconds: float = 25) -> dict:
    """Every notice about one tool, and what could not be asked."""
    watch = item.get("watch") or {}
    notices, failed = [], []
    if watch.get("name"):
        try:
            body = {"package": {"ecosystem": watch["ecosystem"], "name": watch["name"]}}
            for _ in range(10):
                value = _get(OSV, body, seconds)
                notices += [_notice(entry, watch["name"]) for entry in value.get("vulns") or [] if not entry.get("withdrawn")]
                if not value.get("next_page_token"):
                    break
                body["page_token"] = value["next_page_token"]
        except (OSError, ValueError, KeyError) as error:
            failed.append(f"OSV.dev did not answer about {item['name']}: {type(error).__name__}")
    if watch.get("github"):
        try:
            own = _get(f"{GITHUB}/repos/{watch['github']}/security-advisories?state=published&per_page=100", seconds=seconds)
            notices += [notice for notice in (_own_notice(entry, watch.get("name")) for entry in own if not entry.get("withdrawn_at")) if notice]
        except (OSError, ValueError, KeyError, TypeError) as error:
            failed.append(f"GitHub did not answer about {item['name']}: {type(error).__name__}{f' {error.code}' if isinstance(error, urllib.error.HTTPError) else ''}")
    found = merge(notices)
    return {"notices": found, "failed": failed, "unclear": [f"{item['name']}: a notice does not say in a readable way which versions it means; read it: {notice['url']}"
                                                          for notice in found if notice["unclear"]]}


def releases(watch: dict, seconds: float = 25) -> dict[str, str]:
    """version -> the day it came out; only versions that were not taken back."""
    if watch.get("ecosystem") == "PyPI":
        value = _get(f"https://pypi.org/pypi/{watch['name']}/json", seconds=seconds)
        return {version: files[0]["upload_time"][:10] for version, files in value["releases"].items() if files and not all(file.get("yanked") for file in files)}
    if watch.get("ecosystem") == "npm":
        value = _get(f"https://registry.npmjs.org/{watch['name'].replace('/', '%2F')}", seconds=seconds)
        return {version: value["time"][version][:10] for version, entry in value["versions"].items() if version in value["time"] and not entry.get("deprecated")}
    if watch.get("github"):
        own = re.compile(rf"{re.escape(watch['github'].rpartition('/')[2])}[-_/]", re.I)  # lychee-v0.24.2: until 2026-12-26 only its versions of 2024 were seen
        return {own.sub("", entry["tag_name"], count=1): entry["published_at"][:10] for entry in _get(f"{GITHUB}/repos/{watch['github']}/releases?per_page=100", seconds=seconds)
                if not entry["prerelease"] and not entry["draft"]}
    return {}


def _level(version: str, notices: list[dict]) -> int:
    return max((LEVELS.get(notice["level"], 1) for notice in notices if notice["hits"](version)), default=0)


def _left(version: str, notices: list[dict]) -> tuple[bool, str]:
    """What still speaks against a version: whether any of it is serious or was never rated, and one line that names it."""
    hits = [notice for notice in notices if notice["hits"](version)]
    unrated = [notice["id"] for notice in hits if notice["level"] not in LEVELS]
    rated = [notice for notice in hits if notice["level"] in LEVELS]
    worst = max((LEVELS[notice["level"]] for notice in rated), default=0)
    name = next((name.lower() for name, value in LEVELS.items() if value == worst), "")
    said = [f"a notice of level {name}: {', '.join(notice['id'] for notice in rated)}"] if rated else []
    said += [f"a notice that nobody rated: {', '.join(unrated)}"] if unrated else []
    return bool(unrated) or worst >= LEVELS["HIGH"], f"{version} still has {' and '.join(said)}"


def choose(version: str, notices: list[dict], known: dict[str, str], today: datetime.date | None = None, wait: bool = True) -> dict:
    """The nearest newer and older version that no notice names, or else the ones with the least left. With `wait` a newer one
    should have been out for a week. Nothing when no version is better than this one."""
    today, here, now = today or datetime.date.today(), order(version), _level(version, notices)
    rows = sorted((order(name), name, day, _level(name, notices)) for name, day in known.items() if order(name) and order(name)[1] >= 0)
    better = [row for row in rows if row[3] < now]
    old_enough = lambda row: not wait or (today - datetime.date.fromisoformat(row[2])).days >= WAIT_DAYS
    newer, older = [row for row in better if row[0] > here], [row for row in better if row[0] < here]
    settled = [row for row in newer if old_enough(row)]
    answer = {}
    if newer:
        pick = min(settled, key=lambda row: (row[3], row[0])) if settled else min(newer, key=lambda row: (row[3], [-part for part in row[0][0]]))
        answer["update_to"], answer["update_released"] = pick[1], pick[2]
        if not settled:
            answer["note"] = f"every better version is younger than {WAIT_DAYS} days; read what others report about it first"
        if pick[3]:
            answer["still_serious"], answer["still_open"] = _left(pick[1], notices)
    if older:
        least = min(row[3] for row in older)
        pick = max(row for row in older if row[3] == least)
        answer["go_back_to"], answer["go_back_released"] = pick[1], pick[2]
        if least:
            answer["go_back_still_serious"], answer["go_back_still_open"] = _left(pick[1], notices)
    return answer


def _pinned(version: str, source: Path) -> list[str]:
    """Files of the framework that write this version down, so that a change reaches all of them."""
    number = re.match(r"[vV]?(\d+(?:\.\d+)+)", version)
    places = ["install.sh", "install.ps1", "adapters/scanners.json", "adapters/models.json", "adapters/tools.json", "templates/site/package-lock.json", "docs/third-party.json", *(f".github/workflows/{name}" for name in ("ci.yml", "alerts.yml"))]
    found = []
    for name in places if number else []:
        if (source / name).is_file():
            for line, text in enumerate((source / name).read_text(encoding="utf-8").splitlines(), 1):
                if re.search(rf"(?<![\d.]){re.escape(number[1])}(?![\d.]*\d)", text):
                    found.append(f"{name}:{line}")
    return found


def judge(item: dict, version: str, notices: list[dict], failed: list[str], find_releases=releases) -> dict | None:
    """What is wrong with this version, worst first, and what to do about it. None when nothing is known against it."""
    hits = sorted((notice for notice in notices if notice["hits"](version)), key=lambda notice: (-LEVELS.get(notice["level"], 0), notice["id"]))
    if not hits:
        return None
    worst, known = hits[0]["level"] or "UNKNOWN", {}
    try:
        known = find_releases(item.get("watch") or {})
        advice = choose(version, notices, known, wait=worst == "MALICIOUS")  # a repair is taken at once (user, 2026-12-26), as Dependabot does
    except (OSError, ValueError, KeyError, TypeError) as error:
        advice = {}
        failed.append(f"the versions of {item['name']} could not be listed: {type(error).__name__}")
    if worst == "MALICIOUS":
        do = "Stop using it now. Take every key it could read as stolen and replace it"
        settled = advice.get("update_to") if "note" not in advice else None  # a week old, and with fewer notices than the older ones
        do += f"; then install {settled or advice.get('go_back_to') or advice.get('update_to')}." if advice else "."
    elif advice.get("update_to"):
        do = f"Update to {advice['update_to']}" + (f", or go back to {advice['go_back_to']}" if advice.get("go_back_to") else "") + "."
    elif not known:  # nobody listed the versions: a commercial project does not ask, and some sources have no list
        needed = [min((name for name in hit.get("fixed") or [] if order(name) and order(name) > order(version)), key=order, default=None) for hit in hits]
        if all(needed):
            advice = {"update_to": max(needed, key=order)}
            advice["note"] = "nobody looked up when that version came out"
            do = f"Update to {advice['update_to']} or later: the notices name it as fixed."
        else:
            do = "The notices name no fixed version, and the list of versions was not looked up. Look for one; until then keep it off or away from the network."
    else:
        do = f"No fixed version yet; {'go back to ' + advice['go_back_to'] if advice.get('go_back_to') else 'keep it off or away from the network until there is one'}."
    return {"kind": "malicious" if worst == "MALICIOUS" else "weakness", "tool": item["name"], "version": version, "level": worst, "message": f"{worst}: {hits[0]['summary']}",
            "do": do, **advice, "notices": [{key: hit[key] for key in ("id", "level", "summary", "published", "url")} for hit in hits]}


def framework(source: Path = SOURCE) -> dict:
    """Every tool in docs/third-party.json against both sources."""
    asked, skipped = [], []
    from . import outside, repair
    here = repair.own() if source == SOURCE else {}  # AGF's own downloads may be in another version on this computer
    for item in tools(source):
        number = re.search(r"\d+(?:\.\d+)+(?:-(?:alpha|beta|rc)[.\d]*)?", item.get("version") or "")
        if item.get("watch") and number:
            try:
                current = re.match(r"\d+(?:\.\d+)+", outside.version(here[item["name"]])) if item["name"] in here else None
            except outside.Unavailable:  # AGF has no such program for this computer; the version in the list is still looked up
                current = None
            asked.append((item, current[0] if current else number[0]))
        else:
            skipped.append(f"{item['name']}: " + ("no fixed version, it is whatever the computer has" if item.get("watch") else item.get("no_watch") or "no public source of notices"))
    named = {item["watch"].get("name") for item, _ in asked}
    packages = [item for item in site_packages(source) if item["name"] not in named]
    listed = [f"{item['name']} {version}" for item, version in asked] + ([f"{len(packages)} packages in templates/site/package-lock.json"] if packages else [])
    asked += [(item, item["version"]) for item in packages]
    with ThreadPoolExecutor(16) as pool:
        answers = list(pool.map(lambda pair: ask_about(pair[0]), asked))
    findings, failed = [], [problem for answer in answers for problem in answer["failed"]]
    for (item, version), answer in zip(asked, answers):
        if found := judge(item, version, answer["notices"], failed):
            findings.append({**found, "pinned_in": _pinned(version, source), **({"unanswered": answer["failed"]} if answer["failed"] else {})})
    return {"findings": findings, "asked": listed, "not_checked": skipped, "failed": failed,
            "unclear": [problem for answer in answers for problem in answer["unclear"]]}


def project(root: Path, commercial: bool, pull: bool = False, source: Path = SOURCE) -> dict:
    """The packages that a project's own lists name, read by osv-scanner in a container."""
    entry = json.loads((source / "adapters/scanners.json").read_text(encoding="utf-8"))["packages"]
    ok, reason = gate.available(entry, pull)
    if not ok:
        return {"findings": [], "failed": [f"packages of {root.name} were not checked: {reason}"]}
    news = "https://osv-vulnerabilities.storage.googleapis.com"  # the whole list is fetched and searched here, so no name of a package leaves
    if not standards.allows(standards.of(root), news):
        return {"findings": [], "failed": [f"packages of {root.name} were not checked: this strict project does not allow {news.removeprefix('https://')}. The user can add it with --site, or look elsewhere"]}
    offline = ["--offline-vulnerabilities", "--download-offline-databases"] if commercial else []
    command = ["docker", "run", "--rm", "--init", "--pull", "never", "--memory", "2g", "--cpus", "2", *gate._user(), "-e", "HOME=/tmp", *gate._mount(root, "/src"),
               gate._reference(entry), "scan", "source", "--format", "json", "--no-resolve", "--recursive", *offline, "/src"]
    try:
        done = subprocess.run(command, capture_output=True, timeout=600)
        if done.returncode == 128:  # it found no list of packages
            return {"findings": [], "failed": [], "packages": "no list of packages found"}
        value = json.loads(done.stdout) if done.returncode in (0, 1) else None
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return {"findings": [], "failed": [f"packages of {root.name} were not checked: {type(error).__name__}"]}
    if value is None:
        return {"findings": [], "failed": [f"packages of {root.name} were not checked: osv-scanner ended with {done.returncode}: {done.stderr.decode('utf-8', 'replace').strip()[-300:]}"]}
    findings, failed = [], []
    for part in value.get("results") or []:
        for package in part.get("packages") or []:
            about = package["package"]
            item = {"name": about["name"], "watch": {"ecosystem": about["ecosystem"], "name": about["name"]}}
            notices = merge([_notice(entry, about["name"]) for entry in package.get("vulnerabilities") or []])
            for notice in notices:  # osv-scanner has already said that this version is affected
                notice["hits"] = lambda version, here=about["version"], ask=notice["hits"]: version == here or ask(version)
            if found := judge(item, about["version"], notices, failed, (lambda watch: {}) if commercial else releases):
                findings.append({**found, "pinned_in": [part["source"]["path"].removeprefix("/src/")], "project": str(root)})
    return {"findings": findings, "failed": failed}


# --- what was found last time ------------------------------------------------------------------------------------------------

def _keep(value: dict, repaired=()) -> None:
    findings = list(value["findings"])
    if value["failed"]:  # nobody answered for some of them: what was known before still counts
        named = {item["tool"] for item in findings} | set(repaired)
        findings += [item for item in (last() or {}).get("findings", []) if item["tool"] not in named]
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps({"checked": datetime.datetime.now().isoformat(timespec="seconds"), "findings": findings, "complete": not value["failed"]},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def last() -> dict | None:
    """The last look at the framework's tools: {checked, findings, complete, hours}."""
    try:
        value = json.loads(STATE.read_text(encoding="utf-8"))
        value["findings"] = [item for item in value["findings"] if {"kind", "tool", "version", "level", "message", "do", "notices"} <= item.keys()]  # not of an older AGF
        return {**value, "hours": (datetime.datetime.now() - datetime.datetime.fromisoformat(value["checked"])).total_seconds() / 3600}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def reminder(only_found: bool = False) -> str | None:
    """One line for `agf start` and `agf check traces`: what the last look found, or that nobody looked for a week. Reads one file."""
    value = last()
    if only_found and not (value or {}).get("findings"):
        return None
    if value is None:
        return "Nobody has looked for security news about the tools in use yet: agf check alerts"
    if value["findings"]:
        return "Security news: " + "; ".join(f"{item['tool']} {item['version']} ({item['level'].lower()}): {item['do']}" for item in value["findings"][:3])
    if not value.get("complete", True):
        return "The last look for security news got no answer from some sources: agf check alerts"
    return f"Security news about the tools in use is {value['hours'] / 24:.0f} days old: agf check alerts" if value["hours"] > 24 * 7 else None


def monthly() -> str | None:
    """One line for the start of a conversation, once a month or while something serious is open. Reads one file."""
    value = last()
    from . import repair
    if open_ones := [item for item in (value or {}).get("findings", []) if repair.serious(item) and not repair.judged(item)]:
        return f"用到的工具有嚴重的資安消息（{'、'.join(item['tool'] for item in open_ones[:3])}）：可以動手以後，先跑 `agf check alerts`，照它說的處理。"
    if value is None or value["hours"] > 24 * MONTH_DAYS:
        return "用到的工具超過一個月沒查資安消息：可以動手以後，先跑一次 `agf check alerts`（只送出公開工具的名稱和版本）。"
    return None


def before_use(name: str, version: str | None, commercial: bool, source: Path = SOURCE) -> dict:
    """For a tool that is about to receive content: {"refuse": why} or {"warn": what} or {}. Asks again when the last answer is a day old."""
    item = next((entry for entry in tools(source) if entry["name"] == name), None)
    if item is None:
        return {}
    number = re.search(r"\d+(?:\.\d+)+", version or item.get("version") or "")
    if not number:
        return {}
    file = STATE.with_name(f"alerts-{re.sub(r'[^a-z0-9]+', '-', name.lower())}.json")
    found, age = None, None
    try:
        kept = json.loads(file.read_text(encoding="utf-8"))
        age = (datetime.datetime.now() - datetime.datetime.fromisoformat(kept["checked"])).total_seconds() / 3600
        found = kept if kept["version"] == number[0] else None
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if found is None or not 0 <= age < FRESH_HOURS:
        answer = ask_about(item, 8)
        if not answer["failed"]:
            found = {"checked": datetime.datetime.now().isoformat(timespec="seconds"), "version": number[0], "finding": judge(item, number[0], answer["notices"], []),
                     "unclear": answer["unclear"]}
            try:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError:
                pass
        elif any(notice["level"] == "MALICIOUS" and notice["hits"](number[0]) for notice in answer["notices"]):
            return {"refuse": f"{name} {number[0]} is a poisoned release; stop it and run agf check alerts"}
        elif found is None or commercial:  # an older answer still counts for a personal project
            say = f"nobody could look up security news about {name} {number[0]} ({'; '.join(answer['failed'])})"
            return {"refuse": say} if commercial else {"warn": say}
    finding = found["finding"]
    if not finding:
        return {"warn": found["unclear"][0]} if found.get("unclear") else {}
    say = f"{name} {number[0]} has known problems ({finding['level'].lower()}): {finding['message']} {finding['do']} Details: agf check alerts"
    return {"refuse" if finding["kind"] == "malicious" or commercial and LEVELS.get(finding["level"], 0) >= LEVELS["HIGH"] else "warn": say}


# --- the command -------------------------------------------------------------------------------------------------------------

def next_step(findings: list[dict], source: Path = SOURCE) -> list[str]:
    """What a model may do by itself about the serious ones: change a tool of docs/third-party.json at once and tell the user afterwards (user,
    2026-12-26; the steps are in docs/details/delivery.md). The packages of a project still need an install grant for its folder. Never to a
    version that nobody named, and after a poisoned release not to one that is a few days old (review 2026-12-25)."""
    from . import repair
    now, ask = [], []
    for item in findings:
        if not repair.serious(item) or repair.judged({"notices": [], "version": "", **item}):
            continue
        young = "note" in item
        named = item.get("go_back_to") if young and item["kind"] == "malicious" else not young and (item.get("update_to") or item.get("go_back_to"))
        (now if named and (not item.get("project") or grants.active(Path(item["project"]), "install")) else ask).append(item["tool"])
    steps = []
    if now:
        steps.append(f"{', '.join(dict.fromkeys(now))}: change it now, without asking, when it lies in the home folder and needs no administrator (docs/details/delivery.md has the steps). Read the notice, take the version "
                     "named above, check its signature or checksum, scan it, keep the old version and settings beside the new ones, start it once, correct the places under \"Written in\". "
                     "Then tell the user at once what changed, why and how to go back, and record it with agf start step.")
    if ask:
        steps.append(f"{', '.join(dict.fromkeys(ask))}: no version without the hole is known, or it belongs to a project without an install grant. Stop using it, "
                     "prepare the change (version, signature or checksum, a copy of the old settings), then ask the user.")
    return steps


def _view(value: dict) -> list[str]:
    rows = []
    for item in value["findings"]:
        rows += [f"{item['tool']} {item['version']}  {item['message']}", f"    {item['do']}"]
        rows += [f"    {item[key]}" for key in ("note", "still_open", "go_back_still_open") if item.get(key)]
        if item.get("pinned_in"):
            rows.append(f"    Written in: {', '.join(item['pinned_in'][:6])}")
        rows += [f"    {notice['published']}  {notice['level'].lower() or 'no level'}  {notice['summary'][:90]}  {notice['url']}" for notice in item["notices"][:4]]
        if len(item["notices"]) > 4:
            rows.append(f"    and {len(item['notices']) - 4} more (--json)")
    for row in value.get("by_itself", []):
        rows.append(f"AGF by itself: {row['tool']} {row['did']}" + (f", {row['from']} -> {row['to']}. {row['undo']}" if "to" in row else f". {row['because']}") + (f" {row['still_open']}." if row.get("still_open") else "") + "".join(f"\n    not taken: {text}" for text in row.get("not_taken", [])))
    return rows + value["next_steps"] + [f"Not answered: {problem}" for problem in value["failed"]] + value["unclear"]


def alerts(target: str | None = None, only_target: bool = False, pull: bool = False, source: Path = SOURCE, cannot_reach: str | None = None,
           reason: str = "", why: str = "", by_itself: str | None = None) -> dict:
    from . import repair
    value, did = {"findings": [], "asked": [], "not_checked": [], "failed": [], "unclear": []}, []
    if by_itself:
        repair.switch(by_itself)
    if not only_target:
        value = framework(source)
        if cannot_reach:
            repair.judge(cannot_reach, reason, why, value["findings"])
        if source == SOURCE and repair.by_itself():
            _keep(value)  # before anything is changed: a repair that is broken off must not hide what was found
            did = repair.repair(value["findings"])
            changed = {row["tool"] for row in did if row["did"] == "changed"}
            value["findings"] = [item for item in value["findings"] if item["tool"] not in changed]
        _keep(value, [row["tool"] for row in did if row["did"] == "changed"])
    if target:
        root = Path(target).resolve()
        if not root.is_dir():
            raise AgfError(f"No such folder: {root}")
        from . import ask
        own = project(root, ask.mode_of(root) != "personal", pull, source)  # with "off" the names of its packages stay here as well
        value["findings"] = own["findings"] + value["findings"]
        value["failed"] += own["failed"]
        value["packages"] = own.get("packages", f"{len(own['findings'])} packages with notices")
    value["findings"].sort(key=lambda item: -LEVELS.get(item["level"], 0))
    bad = sum(item["kind"] == "malicious" for item in value["findings"])
    count = len(value["findings"])
    summary = (f"{bad} POISONED, " if bad else "") + (f"{count} with known problems" if count else "Nothing known against the versions in use")
    if value["failed"]:
        summary += f"; {len(value['failed'])} question(s) had no answer, so this is not complete"
    if value["unclear"]:
        summary += f"; {len(value['unclear'])} notice(s) to read yourself"
    incomplete = value["failed"] or value["unclear"]
    if did:
        summary += "; by itself: " + ", ".join(f"{row['tool']} {row['did']}" + (f" to {row['to']}" if "to" in row else "") for row in did)
    return {**value, "status": "FAIL" if count else "INCOMPLETE" if incomplete else "PASS", "summary": summary + ".", "next_steps": next_step([item for item in value["findings"] if item["tool"] not in {row["tool"] for row in did}], source),
            **({"by_itself": did} if did else {}),
            "meaning": "Known notices only: a problem that nobody has published is not seen.",
            "_exit_code": 1 if count else 3 if incomplete else 0}


def register(subparsers) -> None:
    parser = subparsers.add_parser("alerts", help="Security news about the tools in use, with advice to update or go back")
    parser.add_argument("--target", help="Also check the packages of this project, in a container")
    parser.add_argument("--only-target", action="store_true", help="With --target: leave the framework's own tools out")
    parser.add_argument("--pull", action="store_true", help="Fetch the pinned image that reads the lists of packages, when it is missing (network)")
    parser.add_argument("--cannot-reach", metavar="TOOL", help="Write down that the way this tool is used cannot reach its hole; with --reason and --why")
    parser.add_argument("--reason", default="", choices=["", *REASONS], help="Which kind of reason, in the words of OpenVEX")
    parser.add_argument("--why", default="", help="Which part has the hole, and how the tool is used")
    parser.add_argument("--by-itself", choices=["on", "off"], help="Whether AGF may change or stop the programs that it downloaded itself (on)")
    parser.set_defaults(func=lambda args: alerts(args.target, args.only_target, args.pull, cannot_reach=args.cannot_reach, reason=args.reason, why=args.why,
                                                 by_itself=args.by_itself), terminal_view=_view)
