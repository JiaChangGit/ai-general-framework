"""Reviewable integration templates and explicit hook installation."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

from .common import AgfError, digest, json_text, read_json, write_text
from .execution import validate_checks
from .manage import HOSTS, SOURCE, _manifest, _path, host_name
from .show import launcher


TEMPLATES = {
    "github-actions": "github-actions.yml",
    "gitlab-ci": "gitlab-ci.yml",
    "profile": "profile.example.json",
    "quality": "quality.example.json",
    "quality-framework": "quality.framework.json",
    "permissions": "permissions.example.json",
    "claude-permissions": "claude-permissions.example.json",
    "dockerfile": "Dockerfile",
    "dockerfile-ignore": "Dockerfile.dockerignore",
    "docker-compose": "docker-compose.yml",
    "dockerignore": "dockerignore",
    "k8s-job": "k8s-job.yml",
    "gdb": "gdb.commands",
    "qemu-gdb": "qemu-gdb.md",
    "bug-record": "bug-record.md",
    "project-rules": "project-rules.md",
    "spec": "spec.md",
    "spec-architecture": "spec-architecture.md",
    "spec-change": "spec-change.md",
    "opencode-plugin": "opencode-plugin.js",
    "git-hook-runner": "git-hook.py",
    "claude-guard-hook": "claude-guard-hook.py",
    "claude-guard-settings": "claude-guard-settings.example.json",
    "claude-sandbox-settings": "claude-sandbox-settings.example.json",
    "srt-settings": "srt-settings.example.json",
    "cc-safety-net-policy": "cc-safety-net-policy.json",
    "codex-guard-hooks": "codex-guard-hooks.example.json",
    "antigravity-guard-hooks": "antigravity-guard-hooks.example.json",
    "opencode-guard-plugin": "opencode-guard-plugin.js",
    "agf-grant": "agf-grant",
    "pre-commit": "pre-commit-config.yaml",
    "vale-config": "vale/.vale.ini",
    "claude-continuity-hook": "claude-continuity-hook.py",
    "claude-continuity-settings": "claude-continuity-settings.example.json",
}

# Where each tool reads its guard, and what the user has to do there before it runs.
GUARDS = {"claude-guard-settings": ("~/.claude/settings.json", ""),
          "codex-guard-hooks": ("~/.codex/hooks.json", "Start codex: it says that a hook needs review. Look at it and press t to trust it; until then Codex skips it."),
          "antigravity-guard-hooks": ("~/.gemini/config/hooks.json", ""),
          "opencode-guard-plugin": ("~/.config/opencode/plugin/agf-guard.js", "")}


def _adapters() -> list[dict]:
    return [read_json(SOURCE / "adapters" / f"{host}.json") for host in HOSTS]


def list_integrations(args: argparse.Namespace) -> dict:
    return {"command": "integration list", "templates": TEMPLATES,
            "adapters": _adapters(),
            "scope": "Template availability is not native host execution or authentication evidence."}


def interpreter() -> str:
    """The Python that a hook starts with. The plain name when it runs here and is new enough, because it outlives an upgrade; else the
    one agf runs on now: a computer that got its Python from install.sh has no `python3`, and on a new Windows `python` is only a
    shortcut to the Microsoft Store. A guard that names one of those never runs, and nobody notices (found 2026-12-26)."""
    name = "python" if os.name == "nt" else "python3"
    if found := shutil.which(name):
        try:
            if subprocess.run([found, "-c", "import sys; sys.exit(sys.version_info < (3, 11))"], capture_output=True, timeout=20, check=False).returncode == 0:
                return name
        except (OSError, subprocess.SubprocessError):
            pass
    return Path(sys.executable).as_posix()


def _guard(name: str, content: str, config: str | None) -> tuple[str, list[str]]:
    """The settings of a guard, ready to use, and how they get into place. A new user pasted them with a word left in
    that they should have replaced, and the guard then refused every command (tried in a new container, 2026-12-23)."""
    program = (SOURCE / "templates/claude-guard-hook.py").as_posix()
    paths, python = [program], interpreter()
    if config:
        path = Path(config).expanduser().absolute()
        if not isinstance(read_json(path), dict):
            raise AgfError(f"A guard configuration is one JSON object, such as {{\"protected_paths\": [\"/path/to/a/folder\"]}}: {path}")
        paths.append(path.as_posix())
    if any(re.search(r"[\"'$`\\\n]", path) for path in [*paths, python]):
        raise AgfError(f"A path with a quote, $, ` or \\ in it does not fit into the settings: {', '.join(paths)}")
    if name.endswith("plugin"):
        content = content.replace("FRAMEWORK/templates/claude-guard-hook.py", program)
        content = content.replace('(process.platform === "win32" ? "python" : "python3")', f'"{python}"')
        content = content.replace('const CONFIG = "";', f'const CONFIG = "{paths[1]}";') if config else content
    else:
        data = json.loads(content)
        for entry in (data.get("hooks") or data["agf-guard"])["PreToolUse"]:
            for hook in entry["hooks"]:
                words = [program if word.endswith("/claude-guard-hook.py") else word for word in [python, *hook["command"].split()[1:]]] + paths[1:]
                hook["command"] = " ".join(f'"{word}"' if re.search(r"[^\w@%+=:,./-]", word) else word for word in words)  # a folder can be called R&D
        content = json_text(data)
    place, then = GUARDS[name]
    command = f"{launcher()} install template {name}"
    return content, [f"If {place} does not exist yet, this puts it there: {command}" + (f" --guard-config {shlex.quote(paths[1])}" if config else "") + f" --output {place} --apply",
                     f"If {place} exists, it is not overwritten: add the block above to what is there.",
                     *([then] if then else []),
                     "Try it in a new conversation: ask for `git push --dry-run`. Only the message `agf guard refused this call` counts.",
                     *([] if config else ['To protect folders too, write a JSON file such as {"protected_paths": ["/path/to/a/folder"]} and add --guard-config FILE.'])]


def template(args: argparse.Namespace) -> dict:
    file = SOURCE / "templates" / TEMPLATES[args.name]
    content = file.read_text(encoding="utf-8")
    steps = []
    config = getattr(args, "guard_config", None)
    if args.name in GUARDS:
        content, steps = _guard(args.name, content, config)
    elif args.name == "claude-guard-hook" and not config:
        steps = [f"This is the guard program itself. Settings can name it where it is ({file.as_posix()}); print those with one of: {', '.join(GUARDS)}"]
    elif config:
        raise AgfError(f"--guard-config belongs to a guard: {', '.join(GUARDS)}")
    result = {"command": "integration template", "name": args.name, "source": str(file),
              "content": content, "applied": False, "validation": "source template; destination-specific execution required",
              "next_steps": steps}
    if args.output:
        output = Path(args.output).expanduser().absolute()
        if output.exists() or output.is_symlink():
            raise AgfError(f"Output already exists; it will not be overwritten: {output}")
        result["output"] = str(output)
        if args.apply:
            write_text(output, content)
            result["applied"] = True
            result["next_steps"] = [step for step in steps if not step.startswith("If ")]
    elif args.apply:
        raise AgfError("--apply requires --output; inspect the returned template before writing it.")
    return result


def _argv(root: Path, config: Path, profile: str = "quick") -> list[str]:
    relative = ".agf/managed/runtime/scripts/agf.py"
    manifest = _manifest(root)
    entry = (manifest or {}).get("files", {}).get(relative)
    if manifest and manifest.get("tools_mode", "copy") == "copy":
        runtime = _path(root, relative)
        if not entry or not runtime.is_file() or digest(runtime) != entry["sha256"]:
            raise AgfError("Copy-mode tools snapshot is missing or locally changed; reconcile agf install status or update --tools copy before generating a hook.")
        script = runtime
    else:
        source = Path(manifest["source"]) if manifest else SOURCE
        script = source / "scripts" / "agf.py"
        if not source.is_absolute() or not script.is_file():
            raise AgfError(f"Shared tools source is unavailable in this environment: {source}. Restore it or run agf install update --source with an accessible checkout; no other environment was tried.")
    return [sys.executable, str(script), "check", "--root", str(root), "--config", str(config), "--profile", profile]


def hook(args: argparse.Namespace) -> dict:
    root = Path(args.target).resolve()
    if not root.is_dir():
        raise AgfError(f"Target must be an existing directory: {root}")
    config = Path(args.config).resolve() if args.config else root / ".agf" / "quality.json"
    argv = _argv(root, config)
    if args.kind == "ai":
        if args.host == "opencode" and config != root / ".agf/quality.json":
            raise AgfError("The OpenCode plugin uses the target project's .agf/quality.json; review that file instead of supplying a different --config.")
        adapter = read_json(SOURCE / "adapters" / f"{args.host}.json")
        if args.apply:
            raise AgfError("AI-host hooks are review-only plans. Native configuration and version-specific execution have not been validated; no settings were changed.")
        result = {"command": "integration hook", "kind": "ai", "host": args.host,
                "applied": False, "checker_argv": argv,
                "adapter": adapter["hooks"], "configuration_exists": config.is_file(),
                "validation": "plan_only; native schema and execution not tested against the installed host",
                "notice": "Review the host version, event semantics and existing hooks. This does not overwrite native settings or treat hook execution as an authorization boundary."}
        if args.host == "opencode":
            result["plugin_plan"] = {
                "template": "opencode-plugin",
                "source": str(SOURCE / "templates" / "opencode-plugin.js"),
                "suggested_destination": str(root / ".opencode" / "plugins" / "agf-quick-check.js"),
                "content": (SOURCE / "templates" / "opencode-plugin.js").read_text(encoding="utf-8"),
                "tools_manifest": str(root / ".agf/manifest.json"),
                "required_configuration": str(root / ".agf/quality.json"),
                "python_executable_suggestion": sys.executable,
                "native_host_status": "NOT_TESTED",
                "contract": "V2 id/async setup with ctx.tool.hook; V1 async server object form requires 1.18.29+",
                "coverage": "Only successful edit/write tools; shell, patch, other tools and external edits require separate checks.",
                "notice": "Review the local plugin before copying it; .opencode/plugins is automatically discovered by the host. No host settings or plugin directories were changed.",
            }
        else:
            result["notice"] += " No untested native configuration is generated; use the host's own documented configuration after review."
        return result

    executable = shutil.which("git")
    if not executable:
        raise AgfError("Git is not available on PATH; no hook location was assumed or installed.")
    try:
        process = subprocess.run([executable, "-C", str(root), "rev-parse", "--git-path", "hooks"],
                                 capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AgfError(f"Cannot discover Git hooks directory: {exc}") from exc
    if process.returncode:
        detail = process.stderr.decode("utf-8", errors="replace").strip()[:1500]
        raise AgfError(f"Target is not an accessible Git repository; no hooks were changed. Git reported: {detail}")
    location = Path(os.fsdecode(process.stdout).strip())
    if not location.is_absolute():
        location = root / location
    location = location.resolve()
    destination = location / "pre-commit"
    supported = destination.is_relative_to(root)
    if supported:
        _path(root, destination.relative_to(root).as_posix())
    # Git's launcher is deliberately tiny; the checks themselves use the same
    # Python CLI as CI and manual execution. Git for Windows supplies its shell.
    runner = (SOURCE / "templates/git-hook.py").read_text(encoding="utf-8")
    shell_argv = [sys.executable, "-X", "utf8", "-c", runner, str(root), str(config)]
    if os.name == "nt":
        shell_argv = [value.replace("\\", "/") if index in (0, 5, 6) else value for index, value in enumerate(shell_argv)]
    content = "#!/bin/sh\n# AGF: select tools from the project manifest on each invocation.\nexec " + shlex.join(shell_argv) + "\n"
    existing = destination.exists() or destination.is_symlink()
    result = {"command": "integration hook", "kind": "git", "path": str(destination),
              "content": content, "checker_argv": argv, "applied": False,
              "existing_hook": existing, "configuration_exists": config.is_file(),
              "apply_supported": supported, "validation": "launcher generated; actual Git invocation not yet verified",
              "checker_location": "target_managed_runtime" if Path(argv[1]) == root / ".agf/managed/runtime/scripts/agf.py" else "framework_source_checkout",
              "notice": "Existing hooks are not replaced. Shared or external hook directories require manual integration. No global Git configuration is changed."}
    if result["checker_location"] == "framework_source_checkout":
        result["source_dependency"] = "This launcher uses the shared source recorded in .agf/manifest.json; that checkout must remain available. Choose --tools copy explicitly for offline delivery."
    if args.apply:
        if _manifest(root) is None:
            raise AgfError("Install project rules and record its shared/copy tools mode before installing this manifest-based Git hook.")
        if existing:
            raise AgfError(f"Existing Git hook preserved: {destination}")
        if not supported:
            raise AgfError("Hook directory is outside the target project. Review the generated launcher and integrate it manually.")
        if not config.is_file():
            raise AgfError(f"Quality configuration is missing: {config}. Review agf install template quality and configure real checks before installing the hook.")
        validate_checks(root, config, "quick")
        record = _path(root, ".agf/git-hook.json")
        if record.exists():
            raise AgfError("A Git hook record already exists; inspect it before installing another hook.")
        write_text(destination, content)
        try:
            destination.chmod(destination.stat().st_mode | 0o111)
            write_text(record, json_text({"version": 1, "path": str(destination), "sha256": digest(destination),
                                          "checker_argv": argv, "native_execution": "not_tested"}))
        except (OSError, AgfError):
            destination.unlink()
            raise
        result["applied"] = True
    return result


def _connect(args: argparse.Namespace) -> dict:
    from . import connect  # it uses this module
    return connect.guard(args)


def _connect_view(value: dict) -> list[str]:
    from . import connect
    return connect.view(value)


def register(subparsers) -> None:
    command = subparsers.add_parser("integration", help="Review templates and hook plans")
    actions = command.add_subparsers(dest="integration_action", required=True)
    inventory = actions.add_parser("list")
    inventory.set_defaults(func=list_integrations)
    copy = actions.add_parser("template")
    copy.add_argument("name", choices=tuple(TEMPLATES))
    copy.add_argument("--output")
    copy.add_argument("--guard-config", metavar="FILE", help="For a guard: the JSON file with the folders to protect")
    copy.add_argument("--apply", action="store_true")
    copy.set_defaults(func=template, terminal_view=("content", "output"))
    guard = actions.add_parser("guard")
    guard.add_argument("--host", type=host_name, choices=HOSTS, action="append", help="Only this AI tool (repeatable; default: every one found on this computer)")
    guard.add_argument("--guard-config", metavar="FILE", help="For a guard: the JSON file with the folders to protect")
    guard.add_argument("--remove", action="store_true", help="Take the guard out again")
    guard.add_argument("--apply", action="store_true")
    guard.set_defaults(func=_connect, terminal_view=_connect_view)
    hooks = actions.add_parser("hook")
    hooks.add_argument("--target", default=".")
    hooks.add_argument("--kind", choices=("git", "ai"), default="git")
    hooks.add_argument("--host", type=host_name, choices=HOSTS, default="opencode")
    hooks.add_argument("--config")
    hooks.add_argument("--apply", action="store_true")
    hooks.set_defaults(func=hook)
