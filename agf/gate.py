"""Security gate: pinned scanners, an inventory of what can run, and an isolated trial.

Scanners run from digest-pinned Docker images listed in adapters/scanners.json;
agf never pulls one unless asked (--pull). A missing scanner is BLOCK for a
third-party module and WARNING for the framework's own content. The trial runs a
module's scripts in a container with no network, a read-only root and no root
user, under a Python audit hook (agf/trial_harness.py). Screening, not proof:
rules alone catch a small share of malicious skills (Phase 0 research).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess
import tempfile
import uuid

from . import skillspec
from .common import AgfError, read_json


SOURCE = Path(__file__).resolve().parent.parent
LEVELS = ("PASS", "INFO", "WARNING", "BLOCK")
SCRIPT_SUFFIXES = {".py", ".sh", ".bash", ".zsh", ".fish", ".ps1", ".psm1", ".bat", ".cmd", ".js", ".mjs", ".cjs", ".ts", ".rb",
                   ".pl", ".php", ".lua", ".vbs", ".vbe", ".wsf", ".wsh", ".command", ".applescript", ".scpt"}
BINARY_SUFFIXES = {".exe", ".dll", ".so", ".dylib", ".jar", ".wasm", ".bin", ".pyc", ".node", ".pyz", ".whl", ".zip", ".class", ".msi", ".app"}
MAGIC = (b"\x7fELF", b"MZ", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa", b"\xca\xfe\xba\xbe", b"PK\x03\x04", b"\x00asm")
# Settings a scanned tree could use to silence the scanner on itself.
SCANNER_SETTINGS = {".gitleaks.toml", ".gitleaksignore", ".semgrepignore", ".semgrep.yml", ".semgrep.yaml", ".trivyignore", ".trivyignore.yaml",
                    "trivy.yaml", "zizmor.yml", ".github/zizmor.yml"}
SUPPRESSION = re.compile(r"gitleaks:allow|nosemgrep|\bnosem\b|trivy:ignore|zizmor:\s*ignore", re.I)
# Exit codes that still mean the scanner finished; anything else, or no output, is an error.
FINISHED = {"gitleaks": {0}, "trivy": {0}, "semgrep": {0, 1}, "zizmor": {0, 10, 11, 12, 13, 14}}
CONFIG_FILES = {
    "package.json": "npm package: install scripts run on npm install",
    ".mcp.json": "MCP server configuration: the host starts these servers",
    "mcp.json": "MCP server configuration: the host starts these servers",
    "hooks.json": "hook configuration: the host runs these commands",
    "settings.json": "host settings: may define hooks and permissions",
    "plugin.json": "plugin manifest: may start servers or hooks",
    "setup.py": "Python build script: runs on install",
    "pyproject.toml": "Python build configuration",
    "Makefile": "build commands",
    "Rakefile": "build commands",
    "Justfile": "build commands",
    "justfile": "build commands",
    "Dockerfile": "container build",
}
# Frontmatter fields that make a host run commands or pre-approve tools for a skill.
SKILL_RUNS = {"hooks": "hooks the host runs", "shell": "a shell the host uses for the skill", "allowed-tools": "tools pre-approved for the skill"}
NETWORK = re.compile(r"\b(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod|nc|ncat|ssh|scp|telnet)\s|"
                     r"\b(?:urllib\.request|http\.client|requests\.(?:get|post|put|request)|httpx\.|aiohttp|socket\.(?:socket|create_connection)|"
                     r"XMLHttpRequest|WebSocket|navigator\.sendBeacon)\b|\bfetch\(|\bgit\s+(?:clone|fetch|pull)\b|"
                     r"\b(?:pip|pip3|npm|npx|pnpm|yarn|uv)\s+(?:install|add|exec|x)\b")


CI_TOP = {".github", ".gitlab", ".gitlab-ci.yml", ".circleci", ".buildkite", ".travis.yml", "azure-pipelines.yml", "Jenkinsfile"}
NOT_SHIPPED = {"test", "tests", "__tests__", "spec", "specs", "fixture", "fixtures", "testdata", "test-data",
               "example", "examples", "sample", "samples", "doc", "docs"}


def where(path) -> str:
    """ci, tests-examples-docs or shipped: where a finding sits in the scanned tree (Phase 6, Z7)."""
    if not path:
        return "shipped"
    parts = [part for part in str(path).replace("\\", "/").split("/") if part not in ("", ".")]
    if not parts:
        return "shipped"
    if parts[0] in CI_TOP:
        return "ci"
    if len(parts) > 1 and parts[0].lower() in NOT_SHIPPED:  # top level only: src/docs/ or pkg/test_x.py can be code that runs
        return "tests-examples-docs"
    return "shipped"


def by_location(findings: list[dict], third_party: bool, shipped=None) -> dict:
    """Label each finding with where it sits and count the levels per place. For third-party content a BLOCK outside
    the shipped code becomes WARNING (kept as original_level): a person reads it and accepts or refuses, nothing is
    passed or stopped on its own. `shipped(path)` can override the location rule (agf install module vet: what install copies)."""
    groups: dict = {}
    for item in findings:
        place = where(item.get("path"))
        if shipped is not None and item.get("path"):
            place = "shipped" if shipped(item["path"]) else (place if place != "shipped" else "not-installed")
        item["where"] = place
        if third_party and place != "shipped" and item.get("level") == "BLOCK":
            item["level"], item["original_level"] = "WARNING", "BLOCK"
        counts = groups.setdefault(place, {})
        level = item.get("original_level", item.get("level"))
        counts[level] = counts.get(level, 0) + 1
    return groups


def worst(levels) -> str:
    levels = list(levels)
    return max(levels, key=LEVELS.index) if levels else "PASS"


def definitions(source: Path = SOURCE) -> dict:
    value = read_json(source / "adapters" / "scanners.json")
    if not isinstance(value, dict) or value.get("version") != 1:
        raise AgfError("adapters/scanners.json needs \"version\": 1")
    return value


def _reference(entry: dict) -> str:
    return f"{entry['image']}@{entry['digest']}"


def _docker() -> str | None:
    return shutil.which("docker")


def available(entry: dict, pull: bool = False) -> tuple[bool, str]:
    docker = _docker()
    if not docker:
        return False, "docker is not on PATH"
    try:
        found = subprocess.run([docker, "image", "inspect", _reference(entry)], capture_output=True, timeout=60).returncode == 0
        if not found and pull:
            found = subprocess.run([docker, "pull", _reference(entry)], capture_output=True, timeout=900).returncode == 0
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"docker did not answer: {exc}"
    return (True, "") if found else (False, f"image {entry['image']} {entry['version']} is not present locally (pinned digest); pass --pull to fetch it")


def _user() -> list[str]:
    return ["--user", f"{os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []


def _strip(path: str) -> str:
    return path[5:] if path.startswith("/src/") else path


def parse(tool: str, data: str) -> tuple[list[dict], list[str]]:
    """Findings and, for Semgrep, the files it could not parse. Raises ValueError on output of the wrong shape."""
    if not data.strip():
        raise ValueError("no output")
    value = json.loads(data)
    if not isinstance(value, list if tool in ("gitleaks", "zizmor") else dict):
        raise ValueError(f"{tool} printed {type(value).__name__}, not the expected report")
    findings, unparsed = [], []
    if tool == "gitleaks":
        for item in value or []:
            findings.append({"tool": tool, "level": "BLOCK", "rule": item.get("RuleID"), "path": _strip(item.get("File", "")),
                             "line": item.get("StartLine"), "message": "possible secret (redacted)",
                             **({"commit": item["Commit"]} if item.get("Commit") else {})})
    elif tool == "trivy":
        for result in value.get("Results") or []:
            target = result.get("Target", "")
            for item in result.get("Secrets") or []:
                findings.append({"tool": tool, "level": "BLOCK", "rule": item.get("RuleID"), "path": target, "line": item.get("StartLine"),
                                 "message": f"secret: {item.get('Title', '')}"})
            for item in result.get("Misconfigurations") or []:
                severity = item.get("Severity", "")
                findings.append({"tool": tool, "level": "WARNING" if severity in ("HIGH", "CRITICAL") else "INFO", "rule": item.get("ID"),
                                 "path": target, "line": None, "message": f"{severity} {item.get('Title', '')}"})
            for item in result.get("Vulnerabilities") or []:
                severity = item.get("Severity", "")
                findings.append({"tool": tool, "level": "WARNING" if severity in ("HIGH", "CRITICAL") else "INFO",
                                 "rule": item.get("VulnerabilityID"), "path": target, "line": None, "message": f"{severity} {item.get('PkgName', '')}"})
    elif tool == "semgrep":
        for item in value.get("results") or []:
            severity = item.get("extra", {}).get("severity", "")
            findings.append({"tool": tool, "level": "WARNING" if severity == "ERROR" else "INFO", "rule": item.get("check_id", "").split(".")[-1],
                             "path": _strip(item.get("path", "")), "line": item.get("start", {}).get("line"), "message": severity})
        for item in value.get("errors") or []:
            path = item.get("path") or next((span.get("file") for span in item.get("spans") or [] if span.get("file")), None)
            if path:
                unparsed.append(_strip(path))
            else:  # for example a broken rule set: part of the scan may not have run (Codex review, 2026-12-13)
                findings.append({"tool": tool, "level": "WARNING", "rule": "scanner-error", "path": "", "line": None,
                                 "message": f"Semgrep reported an error: {str(item.get('message') or item.get('type'))[:200]}"})
        for path in sorted(set(unparsed)):
            findings.append({"tool": tool, "level": "WARNING", "rule": "not-scanned", "path": path, "line": None,
                             "message": "Semgrep could not parse this file, so it was not scanned"})
    elif tool == "zizmor":
        for item in value or []:
            severity = item.get("determinations", {}).get("severity", "")
            location = (item.get("locations") or [{}])[0].get("symbolic", {}).get("key", {}).get("Local", {})
            path = location.get("given_path") or location.get("verbatim_path") or ""
            findings.append({"tool": tool, "level": {"High": "BLOCK", "Medium": "WARNING"}.get(severity, "INFO"), "rule": item.get("ident"),
                             "path": _strip(path), "line": None, "message": severity})
    return findings, sorted(set(unparsed))


def _mount(path: Path, target: str) -> list[str]:
    text = str(path)
    if "," in text or "\n" in text:
        raise AgfError(f"Paths with commas cannot be mounted for scanning; move or rename {text}.")
    return ["--mount", f"type=bind,source={text},target={target},readonly"]


def _argv(tool: str, history: bool, commits: list[str] | None = None, strict: bool = False, published: list[str] | None = None) -> list[str]:
    if tool == "gitleaks":
        if any(not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", item) for item in [*(commits or []), *(published or [])]):
            raise AgfError("gitleaks takes full commit ids only")
        # Without --log-opts Gitleaks reads every ref (--full-history --all).
        only = [f"--log-opts=--full-history {' '.join(commits)}"] if history and commits else []
        if strict and history:  # --text: a .gitattributes line that calls a file binary would hide it from git log -p
            less = f" --not {' '.join(published)}" if published else ""
            only = [f"--log-opts=--text --no-textconv --no-ext-diff --full-history {' '.join(commits) if commits else '--all'}{less}"]
        return ["git" if history else "dir", "/src", *only, *(["--ignore-gitleaks-allow"] if strict else []), "--redact", "--no-banner", "--exit-code", "0", "--report-format", "json", "--report-path", "-"]
    if tool == "trivy":
        # Trivy sends anonymous usage data and asks for newer versions unless told not to; --offline-scan keeps it from asking
        # package servers about the libraries it finds. Only the list of known weaknesses is still downloaded.
        return ["fs", "--disable-telemetry", "--skip-version-check", "--offline-scan", "--cache-dir", "/tmp/trivy", "--scanners", "secret,misconfig,vuln", "--format", "json", "--quiet", "/src"]
    if tool == "semgrep":
        return ["semgrep", "scan", "--disable-version-check", "--config", "p/python", "--config", "p/secrets", "--metrics=off", "--json", "--quiet", "/src"]
    if tool == "zizmor":
        return ["--offline", "--format", "json", "--min-severity", "low", "/src"]
    raise AgfError(f"Unknown scanner {tool}")


def run_scanner(tool: str, target: Path, history: bool = False, pull: bool = False, source: Path = SOURCE,
                commits: list[str] | None = None, strict: bool = False, published: list[str] | None = None) -> dict:
    """strict (Gitleaks only) takes none of the exceptions the scanned tree carries: its .gitleaks.toml, .gitleaksignore,
    gitleaks:allow comments and binary attributes; published leaves out what those commits contain."""
    if strict and tool != "gitleaks":
        raise AgfError("only gitleaks has a strict scan")
    entry = definitions(source)["scanners"][tool]
    result = {"tool": tool, "version": entry["version"], "digest": entry["digest"], "findings": [], "unparsed": []}
    ok, reason = available(entry, pull)
    if not ok:
        result.update(status="unavailable", reason=reason)
        return result
    command = [_docker(), "run", "--rm", "--pull", "never", *_user(), "-e", "HOME=/tmp", "-e", "SEMGREP_SEND_METRICS=off", *_mount(target, "/src")]
    if not entry["network"]:
        command += ["--network", "none"]
    try:
        with tempfile.TemporaryDirectory(prefix="agf-gate-") as temp:
            if strict:
                command += ["-e", "GITLEAKS_CONFIG_TOML=[extend]\nuseDefault = true\n"]  # wins over the tree's .gitleaks.toml
                if os.path.lexists(target / ".gitleaksignore"):  # Gitleaks always reads it; there is no option against it
                    empty = Path(temp) / "empty"
                    empty.touch()
                    command += _mount(empty, "/src/.gitleaksignore")
            command += [_reference(entry), *_argv(tool, history, commits, strict, published)]
            process = subprocess.run(command, capture_output=True, timeout=1800)
    except (OSError, subprocess.TimeoutExpired) as exc:
        result.update(status="error", reason=str(exc))
        return result
    text = process.stdout.decode("utf-8", "replace")
    stderr = process.stderr.decode("utf-8", "replace").strip()[-400:]
    if process.returncode not in FINISHED[tool]:
        result.update(status="error", reason=f"{tool} exited with {process.returncode}: {stderr}")
        return result
    try:
        result["findings"], result["unparsed"] = parse(tool, text)
    except (ValueError, AttributeError, TypeError, KeyError) as exc:
        result.update(status="error", reason=f"exit {process.returncode}; unusable output ({exc}): {stderr}")
        return result
    result["status"] = "ran"
    result["exit_code"] = process.returncode
    return result


def inventory(root: Path) -> dict:
    """Everything in a tree that can run, start something, or reach the network."""
    executables, network, symlinks, settings, suppressed = [], [], [], [], []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if relative == ".git" or relative.startswith(".git/"):
            continue
        if path.is_symlink():
            symlinks.append(relative)
            continue
        if not path.is_file():
            continue
        reasons = []
        suffix = path.suffix.lower()
        if suffix in SCRIPT_SUFFIXES:
            reasons.append("script")
        if suffix in BINARY_SUFFIXES:
            reasons.append("binary")
        if path.name in CONFIG_FILES:
            reasons.append(CONFIG_FILES[path.name])
        if path.name.lower().startswith(("install", "setup", "postinstall")) and suffix in SCRIPT_SUFFIXES | {""}:
            reasons.append("installer")
        try:
            with path.open("rb") as stream:
                head = stream.read(8192)
        except OSError:
            head = b""
        if head.startswith(b"#!"):
            reasons.append("has a #! line")
        if head.startswith(MAGIC) or b"\x00" in head:
            reasons.append("binary or archive")
        if os.name == "posix" and os.access(path, os.X_OK):
            reasons.append("executable bit")
        text = None
        if path.stat().st_size <= 1_000_000:
            try:
                text = None if b"\x00" in head else path.read_text(encoding="utf-8", errors="replace")  # one odd byte hides nothing (review 2026-12-26)
            except OSError:
                text = None
        if suffix in (".html", ".htm", ".svg") and text and "<script" in text.lower():
            reasons.append("page with scripts")
        if path.name == "SKILL.md" and text:
            settings_text = skillspec.head(text) or text  # looked for as text: a reader of YAML may stop earlier than the host does
            reasons += [f"SKILL.md declares {key}: {why}" for key, why in SKILL_RUNS.items() if re.search(rf"^[ \t?]*[\"']?{re.escape(key)}[\"']?[ \t]*(?::|$)", settings_text, re.M)]
            if re.search(r"!`[^`\n]+`", text):
                reasons.append("SKILL.md has !`command` lines the host runs before the skill")
        if relative in SCANNER_SETTINGS or path.name in SCANNER_SETTINGS:
            settings.append(relative)
        if reasons:
            executables.append({"path": relative, "why": sorted(set(reasons))})
        if text:
            for number, line in enumerate(text.splitlines(), 1):
                if NETWORK.search(line) and len(network) < 200:
                    network.append({"path": relative, "line": number, "text": line.strip()[:160]})
                if SUPPRESSION.search(line) and len(suppressed) < 200:
                    suppressed.append({"path": relative, "line": number, "text": line.strip()[:160]})
    return {"executables": executables, "network_indicators": network, "symlinks": symlinks, "scanner_settings": settings,
            "suppression_markers": suppressed}


def trial(root: Path, candidates: list[str], source: Path = SOURCE, pull: bool = False) -> dict:
    """Run Python and shell candidates once in the isolated container."""
    entry = definitions(source)["runtime"]
    runnable = [item for item in candidates if item.lower().endswith((".py", ".sh", ".bash"))]
    result = {"image": f"{entry['image']}:{entry['version']}", "digest": entry["digest"], "ran": [], "not_run": sorted(set(candidates) - set(runnable)),
              "findings": []}
    if not runnable:
        result["status"] = "nothing_to_run"
        return result
    ok, reason = available(entry, pull)
    if not ok:
        result.update(status="unavailable", reason=reason)
        return result
    harness = Path(__file__).resolve().parent / "trial_harness.py"
    name = f"agf-trial-{uuid.uuid4().hex[:12]}"
    command = [_docker(), "run", "--rm", "--pull", "never", "--name", name, "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
               "--pids-limit", "128", "--memory", "512m", *(_user() or ["--user", "65534:65534"]), "--tmpfs", "/tmp:rw,size=64m,mode=1777",
               "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1", *_mount(root, "/module"), *_mount(harness, "/harness/trial_harness.py"),
               "-w", "/tmp", _reference(entry), "python", "-I", "-B", "/harness/trial_harness.py", "/module", *runnable]
    try:
        process = subprocess.run(command, capture_output=True, timeout=30 + 25 * len(runnable))
        report = json.loads(process.stdout.decode("utf-8", "replace"))
        if not isinstance(report, dict) or not isinstance(report.get("results"), dict):
            raise ValueError("the trial printed no results")
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        if isinstance(exc, subprocess.TimeoutExpired):
            subprocess.run([_docker(), "rm", "-f", name], capture_output=True, timeout=60)  # the client was stopped, not the container
        result.update(status="error", reason=str(exc)[:500])
        return result
    result["status"] = "ran"
    result["ran"] = runnable
    result["results"] = report.get("results", {})
    for path, run in result["results"].items():
        if not isinstance(run, dict):
            continue
        if run.get("malformed"):
            result["findings"].append({"tool": "trial", "level": "WARNING", "path": path, "rule": "event-channel",
                                       "message": f"{run['malformed']} lines on the event channel were not events; the script may have written to it"})
        for event in run.get("events", []):
            if not isinstance(event, dict) or not isinstance(event.get("event"), str):
                continue
            kind, detail = event["event"], event.get("detail")
            if kind.startswith(("socket.", "urllib.", "http.", "ftplib.", "smtplib.")):
                result["findings"].append({"tool": "trial", "level": "BLOCK", "path": path, "rule": kind, "message": f"tried to use the network: {detail}"})
            elif kind == "write" and not posixpath.normpath(str(detail)).startswith("/tmp/"):
                result["findings"].append({"tool": "trial", "level": "WARNING", "path": path, "rule": "write", "message": f"tried to write {detail}"})
            elif kind in ("subprocess.Popen", "os.system", "ctypes.dlopen") or kind.startswith(("os.exec", "os.spawn", "os.posix_spawn")):
                result["findings"].append({"tool": "trial", "level": "WARNING", "path": path, "rule": kind, "message": f"started something: {detail}"})
        if run.get("timed_out") or run.get("exit_code") not in (0, None):
            # A script that stopped early was only partly observed; one that could not start was not observed at all.
            tail = run.get("stderr_tail", "").strip().splitlines()[-1:] or [""]
            result["findings"].append({"tool": "trial", "level": "WARNING", "path": path, "rule": "not-fully-observed",
                                       "message": ("timed out" if run.get("timed_out") else f"exited with {run.get('exit_code')}") + f"; last error line: {tail[0][:200]}"})
        if not run.get("monitored"):
            result["findings"].append({"tool": "trial", "level": "WARNING", "path": path, "rule": "not-monitored",
                                       "message": "shell scripts run without the audit hook; only their error messages are read, so a person has to read it"})
            stderr = run.get("stderr_tail", "")
            if re.search(r"resolve|Network is unreachable|name resolution|Connection refused|Could not connect", stderr, re.I):
                result["findings"].append({"tool": "trial", "level": "BLOCK", "path": path, "rule": "network-error", "message": "its errors show a network attempt"})
    return result


def scan(root: str | Path, tools: list[str] | None = None, third_party: bool = False, history: bool = False, pull: bool = False,
         commits: list[str] | None = None, strict: bool = False, published: list[str] | None = None) -> dict:
    """`commits` limits Gitleaks' history scan to what these commits contain, back to the first commit; without it, every ref.
    `strict` and `published`: see run_scanner."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise AgfError(f"Scan target is not a directory: {root}")
    known = definitions()["scanners"]
    chosen = tools or [name for name in ("gitleaks", "trivy", "semgrep", "zizmor") if name != "zizmor" or (root / ".github/workflows").is_dir()]
    unknown = [name for name in chosen if name not in known]
    if unknown:
        raise AgfError(f"Unknown scanners {unknown}; known: {', '.join(known)}")
    extra = {key: value for key, value in (("commits", commits), ("strict", strict), ("published", published)) if value}
    results = [run_scanner(name, root, history and name == "gitleaks", pull, **(extra if name == "gitleaks" or strict else {})) for name in chosen]
    findings = [item for result in results for item in result["findings"]]
    missing_level = "BLOCK" if third_party else "WARNING"
    for result in results:
        if result["status"] != "ran":
            findings.append({"tool": result["tool"], "level": missing_level, "rule": "not-scanned", "path": None, "line": None,
                             "message": f"{result['tool']} did not run: {result['reason']}"})
    groups = by_location(findings, third_party)
    verdict = worst(item["level"] for item in findings)
    return {"command": "gate scan", "target": str(root), "verdict": verdict, "status": verdict, "tools": results, "groups": groups,
            "unparsed": sorted({path for result in results for path in result["unparsed"]}), "findings": findings,
            "summary": f"{verdict}: {sum(1 for item in findings if item['level'] == 'BLOCK')} BLOCK, {sum(1 for item in findings if item['level'] == 'WARNING')} WARNING"
                       f" from {', '.join(result['tool'] + ('' if result['status'] == 'ran' else ' (did not run)') for result in results)}.",
            "meaning": "Screening with pinned scanners; a missing scanner is BLOCK for third-party content and WARNING for the framework's own. "
                       "For third-party content a BLOCK in CI files, tests, examples or docs counts as WARNING (original_level keeps BLOCK) and needs a person; "
                       "groups counts the findings per place. Passing is not proof of safety.",
            "_exit_code": 1 if verdict == "BLOCK" else 0}


def register(subparsers) -> None:
    group = subparsers.add_parser("gate", help="Run the pinned security scanners on a directory")
    children = group.add_subparsers(dest="gate_action", required=True)
    item = children.add_parser("scan")
    item.add_argument("--root", default=".")
    item.add_argument("--tool", action="append", choices=("gitleaks", "trivy", "semgrep", "zizmor"), help="Repeatable; defaults to all that apply")
    item.add_argument("--third-party", action="store_true", help="Treat a scanner that did not run as BLOCK")
    item.add_argument("--history", action="store_true", help="Gitleaks reads the Git history instead of the files")
    item.add_argument("--pull", action="store_true", help="Fetch a missing pinned image (network)")
    item.set_defaults(func=lambda args: scan(args.root, args.tool, args.third_party, args.history, args.pull))
