"""agf install guard: put the guard into the settings of the AI tools on this computer, prove that it refuses, or take it out again.

Until 2026-12-26 a person did this by hand for each tool, and the installer only mentioned it. Two things went wrong that way: the step
was forgotten, and on a computer without Python the plugin's `python3` did not exist, so the guard never ran while its owner thought it did
(a hook that cannot start refuses nothing in Claude Code). So this names a Python that is really there, and tries the guard after writing.

These settings belong to the person and count for every project, so: nothing is written without --apply, a file is backed up before it is
changed, only the guard's own entry is added or removed, and the installer asks. An AI may not take the guard out; the guard itself refuses that.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time

from . import backup, grants, integrations, manage, profiles
from .commands import say
from .common import AgfError, json_text, write_text

# host: the template with its settings
TEMPLATES = {"claude": "claude-guard-settings", "codex": "codex-guard-hooks", "gemini": "antigravity-guard-hooks", "opencode": "opencode-guard-plugin"}
PROGRAM = "claude-guard-hook"
GROUP = "agf-guard"  # the name of the guard's group in Antigravity's hooks.json
WHAT = ("守衛會在 AI 執行命令以前先看一次，擋下 git push、sudo、改你的設定檔這類操作。它防的是手滑，不防被惡意內容操控的 AI。", "The guard looks at each command before an AI runs it, and stops things like git push, sudo and changes to your settings files. It is there for slips; it does not hold against an AI that hostile content has taken over.")
# Before a tool runs, and before a question goes to the model: a strict project (agf/standards.py) is kept from an AI that may not see it.
EVENTS = {"claude": ("PreToolUse", "UserPromptSubmit"), "codex": ("PreToolUse", "UserPromptSubmit"), "gemini": ("PreToolUse", "PreInvocation")}
TRY = "git push --dry-run"  # a rehearsal: it would send nothing even if it ran, and here it is only shown to the guard


def place(host: str) -> Path:
    path = Path(integrations.GUARDS[TEMPLATES[host]][0]).expanduser()
    other = path.parent.with_name("plugins") / path.name  # OpenCode reads plugin/ and plugins/
    return other if host == "opencode" and other.exists() else path


def hosts() -> list[str]:
    """The AI tools that run here. A Windows program seen from WSL reads the settings on the Windows side, not these."""
    return [host for host in manage.HOSTS if any(item["found_by"] != "windows_from_wsl" for item in manage._installs(host, manage.executable(host)))]


def _read(path: Path) -> dict:
    """The settings as an object; {} when there is no file."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError) as error:
        raise AgfError(say(f"讀不了 {path}（{type(error).__name__}）", f"cannot read {path} ({type(error).__name__})")) from error
    try:
        value = json.loads(text) if text.strip() else {}
    except ValueError as error:
        raise AgfError(say(f"{path} 不是正確的 JSON（{error}）", f"{path} is not valid JSON ({error})")) from error
    if not isinstance(value, dict):
        raise AgfError(say(f"{path} 不是一個 JSON 物件", f"{path} is not a JSON object"))
    return value


def _entries(host: str, data: dict, event: str = "PreToolUse") -> list:
    """The list of hooks that run before a tool call, inside `data` itself; an empty list of its own when there is none."""
    group = data.get(GROUP if host == "gemini" else "hooks")
    listed = group.get(event) if isinstance(group, dict) else None
    return listed if isinstance(listed, list) else []


def _settings(host: str) -> dict:
    """The settings of this tool, when the place where the guard goes has the shape the tool reads; anything else is left to the person."""
    data, outer = _read(place(host)), GROUP if host == "gemini" else "hooks"
    group = data.get(outer)
    if group is not None and not isinstance(group, dict) or isinstance(group, dict) and not all(isinstance(group.get(event, []), list) for event in EVENTS[host]):
        raise AgfError(say(f"{place(host)} 的 {outer} 不是看得懂的樣子，沒有動它", f"{outer} in {place(host)} does not have the expected shape; it was left alone"))
    return data


def _words(command: str) -> list[str]:
    return [os.path.expanduser(os.path.expandvars(word)) for word in shlex.split(command, posix=os.name != "nt" or '"' in command)]


def _config(host: str) -> str | None:
    """The guard configuration that the settings name now. Connecting again without it would drop the folders it protects (review 2026-12-26)."""
    if host == "opencode":
        text = place(host).read_text(encoding="utf-8", errors="replace") if place(host).exists() else ""
        return next((line.split('"')[1] for line in text.splitlines() if line.startswith("const CONFIG = ") and line.count('"') == 2), "") or None
    for command in (command for entry in _entries(host, _settings(host)) for command in _commands(entry)):
        try:
            words = _words(command)
        except ValueError:
            continue
        after = words[next(index for index, word in enumerate(words) if PROGRAM in word) + 1:] if any(PROGRAM in word for word in words) else []
        if "--host" in after:
            del after[after.index("--host"):after.index("--host") + 2]
        if found := next((word for word in after if not word.startswith("-")), None):
            return found
    return None


def _commands(entry) -> list[str]:
    listed = (entry.get("hooks") or [entry]) if isinstance(entry, dict) else None  # Antigravity lists the handlers of PreInvocation themselves
    return [str(hook.get("command", "")) for hook in listed or [] if isinstance(hook, dict) and PROGRAM in str(hook.get("command", ""))]


def _sees(matcher, tool: str) -> bool:
    try:
        return matcher in (None, "", "*") or re.fullmatch(str(matcher), tool) is not None
    except re.error:
        return False


def _broken(command: str) -> str | None:
    """Why this command cannot start, or None. Only what is certain: a program or a file that is not there."""
    try:
        words = _words(command)
    except ValueError:
        return None
    script = next((word for word in words if PROGRAM in word), "")
    if script and "$" not in script and not Path(script).is_file():
        return say(f"找不到 {script}", f"{script} is not there")
    if words and "$" not in words[0] and "=" not in words[0] and not shutil.which(words[0]):
        return say(f"這台電腦沒有 {words[0]}", f"this computer has no {words[0]}")
    return None


def look(host: str, start=None) -> dict:
    """What this tool's own settings say about the guard: connected, broken (named, but it cannot run), missing, or unreadable.
    With `start`, a guard in the settings of that folder counts too: Claude Code reads them when a conversation starts there."""
    path = place(host)
    found = {"tool": manage.HOST_NAMES[host], "host": host, "file": str(path), "exists": path.exists(), "state": "missing", "why": ""}
    if host == "opencode":
        if path.exists():
            text = path.read_text(encoding="utf-8", errors="replace")
            if PROGRAM not in text:
                return {**found, "state": "unreadable", "why": say("同名的檔不是守衛", "a file of the same name that is not the guard")}
            script = next((line.split('"')[1] for line in text.splitlines() if line.startswith("const HOOK = ") and line.count('"') == 2), "")
            missing = script and not Path(script).is_file()
            found.update(state="broken" if missing else "connected", sees_all='"chat.params"' in text, why=say(f"找不到 {script}", f"{script} is not there") if missing else "")
        return found
    try:
        data = _settings(host)
    except AgfError as error:
        return {**found, "state": "unreadable", "why": str(error)}
    if host == "gemini" and isinstance(data.get(GROUP), dict) and data[GROUP].get("enabled", True) is False:
        return {**found, "state": "broken", "why": say("它在設定裡被關掉了", "it is switched off in the settings")}
    ours = [entry for entry in _entries(host, data) if _commands(entry)]
    commands = [command for entry in ours for command in _commands(entry)]
    if commands and host == "claude" and os.name == "nt" and not any(_sees(entry.get("matcher"), "PowerShell") for entry in ours):
        return {**found, "state": "broken", "why": say("它沒有檢查 PowerShell 工具，Windows 上的 Claude Code 主要用它執行命令", "it does not look at the PowerShell tool, which Claude Code on Windows runs most commands with")}
    if commands:
        why = [_broken(command) for command in commands]
        sees_all = any(_sees(entry.get("matcher"), "Read") for entry in ours) and any(_commands(entry) for event in EVENTS[host][1:] for entry in _entries(host, data, event))
        return {**found, "state": "connected", "sees_all": sees_all} if None in why else {**found, "state": "broken", "why": why[0]}
    plugins = data.get("enabledPlugins")
    if host == "claude" and isinstance(plugins, dict) and any(on is True and name.split("@")[0] == "agf-guard" for name, on in plugins.items()):
        return {**found, "state": "connected", "why": say("用外掛接的", "connected as a plugin"), "plugin": True, "sees_all": True}
    if host == "claude" and start is not None and grants.claude_has_guard(start):
        return {**found, "state": "connected", "why": say(f"接在 {start} 自己的設定，只有從那裡開的對話算數", f"in the settings of {start}; it counts only for conversations that start there"), "folder": True}
    return found


def _save(path: Path, text: str) -> str | None:
    """Back up what is there, then replace it in one step; a linked settings file stays a link. Returns where the copy is."""
    target = path.resolve()
    copy = str(backup.save_copy(target, "settings")) if target.exists() else None
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        if target.exists():
            shutil.copymode(target, name)
        os.replace(name, target)
    except OSError as error:
        Path(name).unlink(missing_ok=True)
        raise AgfError(say(f"寫不進 {target}：{error}", f"cannot write {target}: {error}")) from error
    return copy


def _without(host: str, data: dict) -> dict:
    """The settings without the guard's entry; what else the person has there stays as it is, and what only held the guard goes too."""
    outer = GROUP if host == "gemini" else "hooks"
    group = {key: value for key, value in (data.get(outer) or {}).items() if key not in EVENTS[host] and not (host == "gemini" and key == "enabled")}
    for event in EVENTS[host]:
        kept = []
        for entry in _entries(host, data, event):
            if _commands(entry):
                others = [hook for hook in entry.get("hooks") or [] if not (isinstance(hook, dict) and PROGRAM in str(hook.get("command", "")))]
                if not others:
                    continue
                entry = {**entry, "hooks": others}
            kept.append(entry)
        if kept:
            group[event] = kept
    return {key: group if key == outer else value for key, value in data.items() if key != outer or group}


def _with(host: str, data: dict, content: dict) -> dict:
    outer = GROUP if host == "gemini" else "hooks"
    data = _without(host, data)
    group = data.get(outer) or {}
    return {**data, outer: {**group, **{event: [*(group.get(event) or []), *content[outer][event]] for event in EVENTS[host]}}}


def _refuses(host: str) -> tuple[bool, str]:
    """Start the guard the way the tool will, with the command in its settings, and show it a rehearsed push."""
    if host == "opencode":  # it is a plugin inside OpenCode; what it starts is tried, not the plugin itself
        text = place(host).read_text(encoding="utf-8")
        words = {name: next((line.split('"')[-2] for line in text.splitlines() if line.startswith(f"const {name} = ")), "") for name in ("HOOK", "PYTHON")}
        command = f'"{words["PYTHON"]}" "{words["HOOK"]}" --host opencode'
        event = {"tool": "bash", "args": {"command": TRY}, "cwd": str(Path.home()), "session_id": "agf-install"}
    else:
        command = next(command for entry in _entries(host, _read(place(host))) for command in _commands(entry))
        event = {"toolCall": {"name": "run_command", "args": {"CommandLine": TRY}}} if host == "gemini" else \
            {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": TRY}, "session_id": "agf-install"}
        event["cwd"] = str(Path.home())
    try:
        done = subprocess.run(command, shell=True, input=json.dumps(event), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"{type(error).__name__}"
    said = "agf guard refused this call" in done.stderr
    return said and (done.returncode == 2 or host == "gemini" and '"deny"' in done.stdout), (done.stderr or done.stdout).strip()[-300:]


def connect(host: str, config: str | None = None) -> dict:
    """Write the guard into one tool's settings and try it. When it does not refuse, the settings go back to what they were."""
    path, config = place(host), config or _config(host)
    before = path.resolve().read_bytes() if path.exists() else None
    template = integrations.SOURCE / "templates" / integrations.TEMPLATES[TEMPLATES[host]]
    content, _ = integrations._guard(TEMPLATES[host], template.read_text(encoding="utf-8"), config)
    text = content if host == "opencode" else json_text(_with(host, _settings(host), json.loads(content)))
    copy = _save(path, text)
    works, said = _refuses(host)
    if not works:
        if before is None:
            path.unlink()
        else:
            path.resolve().write_bytes(before)
        return {**look(host), "state": "failed", "why": say(f"接上以後試了一次，它沒有擋下來，所以設定改回原樣。它說：{said or '（沒有回應）'}", f"tried after connecting, it did not refuse, so the settings are back as they were. It said: {said or '(nothing)'}")}
    return {**look(host), "backup": copy, "tried": True, "then": say(*THEN[host]) if host in THEN else ""}


def disconnect(host: str) -> dict:
    path = place(host)
    now = look(host)
    if now.get("plugin"):
        return {**now, "then": say("它是用外掛接的，在 Claude Code 裡輸入：/plugin uninstall agf-guard", "It is connected as a plugin. In Claude Code type: /plugin uninstall agf-guard")}
    if host == "opencode":
        copy = str(backup.save_copy(path.resolve(), "settings"))
        path.unlink()
        return {**look(host), "backup": copy}
    left = _without(host, _settings(host))
    copy = _save(path, json_text(left))
    if not left and host != "claude":  # the file held nothing but the guard
        path.unlink()
    return {**look(host), "backup": copy}


def each(action, hosts_: list[str], *rest) -> list[dict]:
    """One tool after the other; what goes wrong with one is said in its row and does not stop the others."""
    done = []
    for host in hosts_:
        try:
            done.append(action(host, *rest))
        except (AgfError, OSError) as error:
            done.append({**look(host), "state": "failed", "why": str(error)})
    return done


def answer_file() -> Path:
    return profiles.user_path().parent / "guard.json"


def said_no() -> bool:
    """The person was asked on this computer and did not want it; then the installer does not ask in every project."""
    try:
        return json.loads(answer_file().read_text(encoding="utf-8")).get("answer") == "no"
    except (OSError, ValueError, AttributeError):
        return False


def remember_no() -> None:
    write_text(answer_file(), json_text({"answer": "no", "asked": time.strftime("%Y-%m-%d"), "about": "agf install guard"}), overwrite=True)


def command(*words: str) -> str:
    return " ".join([integrations.launcher(), "install", "guard", *words])


# What a person still has to do in the tool itself before the guard runs there.
THEN = {"codex": ("下次開 codex，它會說有 hook 要你看過；看完按 t 信任。在那之前守衛在 Codex 裡不會執行",
                  "the next time codex starts, it says that hooks need a review; read them and press t to trust them. Until then the guard does not run in Codex")}
SAYS = {"connected": ("已經接上", "connected"), "missing": ("還沒接上", "not connected"), "broken": ("設定裡有，但是跑不起來", "in the settings, but it cannot run"),
        "unreadable": ("看不懂設定檔，不動它", "the settings file cannot be read; left alone"), "failed": ("沒有接成", "could not be connected")}


def row(item: dict, verb: str = "") -> str:
    """One tool in one line: its name, the file, and what is or would be the case."""
    change = {"add": say("換成新的那一段，其他不動", "the newer part takes its place, the rest stays") if item["state"] == "connected" else say("會加一段，其他不動", "one part will be added, the rest stays") if item["exists"] else say("會新增這個檔", "this file will be created"), "remove": say("會拿掉守衛那一段，其他不動", "the part of the guard will be taken out, the rest stays")}.get(verb) or say(*SAYS[item["state"]])
    return f"  {item['tool']:<12} {item['file']}{say('：', ': ')}{change}" + (say(f"（{item['why']}）", f" ({item['why']})") if item["why"] else "")


def _changes(item: dict, args) -> bool:
    if item["state"] == "connected":  # to take it out, or to give it the folders to protect
        return not item.get("folder") and (args.remove or (bool(args.guard_config) or not item.get("sees_all")) and not item.get("plugin"))
    return item["state"] == "broken" or item["state"] == "missing" and not args.remove


def offer(root: Path) -> tuple[list[dict], list[str]]:
    """For the installer: the tools without a working guard, and what to tell a person before asking."""
    tools = [item for item in (look(host, root) for host in hosts()) if item["state"] in ("missing", "broken")]
    return tools, ["", say(*WHAT), say("現在還沒接上。會改這幾個檔（先備份；影響這台電腦的所有專案，之後一行就能拿掉）：", "It is not connected yet. These files would change (backed up first; it counts for every project on this computer; one line takes it out again):"), *(row(item, "add") for item in tools)] if tools else []


def guarded() -> list[str]:
    """Where the guard is in the settings, also of a tool that is not found here: an editor's extension and a desktop app are no
    commands, and a guard that stays behind when AGF is gone makes them refuse every command (a walk on Windows, 2026-12-27)."""
    return [host for host in manage.HOSTS if look(host)["state"] in ("connected", "broken")]


def still_there() -> str | None:
    """For whoever removes the framework from a project: the guard stays, because it belongs to every project."""
    try:
        tools = [item["tool"] for item in map(look, manage.HOSTS) if item["state"] in ("connected", "broken") and not item.get("plugin")]
    except OSError:
        return None
    return say(f"守衛還接在 {'、'.join(tools)}，因為它是所有專案共用的。也不想要的話：{command('--remove', '--apply')}", f"The guard is still connected in {', '.join(tools)}, because all projects share it. If you do not want it either: {command('--remove', '--apply')}") if tools else None


def guard(args) -> dict:
    """The command. Without --apply it only shows; the guard refuses an AI that takes it out."""
    wanted = args.host or args.remove and guarded() or hosts()
    tools = [look(host, Path.cwd()) for host in wanted]
    if not tools:
        return {"command": "install guard", "status": "NO_TOOL", "summary": say("這台電腦沒有找到 AI 工具，所以沒有地方可以接守衛。先裝一個，再執行一次。", "No AI tool was found on this computer, so there is nothing to connect the guard to. Install one, then run this again."), "tools": [], "next_steps": []}
    again = [part for host in args.host or [] for part in ("--host", host)] + (["--guard-config", args.guard_config] if args.guard_config else [])
    todo = [item for item in tools if _changes(item, args)]
    result = {"command": "install guard", "status": "CONNECTED" if not args.remove else "NOT_CONNECTED", "summary": "", "tools": tools, "next_steps": []}
    blocked = [item for item in tools if item["state"] == "unreadable"]
    if not args.apply or not todo:
        verb = "remove" if args.remove else "add"
        result["rows"] = [row(item, verb if item in todo else "") for item in tools]
        if todo:
            result.update(status="PLAN", summary=(say("會拿掉守衛。", "This takes the guard out. ") if args.remove else say(*WHAT)) + say("", " ") + say("這會影響這台電腦的所有專案。還沒有改任何檔案。", "It counts for every project on this computer. No file was changed yet."),
                          next_steps=[say(f"要{'拿掉' if args.remove else '接上'}：{command(*again, *(['--remove'] if args.remove else []), '--apply')}", f"To {'take it out' if args.remove else 'connect it'}: {command(*again, *(['--remove'] if args.remove else []), '--apply')}")])
        elif blocked:
            result.update(status="BLOCKED", summary=say("沒有改任何檔案：設定檔看不懂，先把它修好。", "No file was changed: a settings file cannot be read. Repair it first."), _exit_code=1)
        else:
            result["summary"] = say("本來就沒有接守衛。", "The guard was not connected.") if args.remove else say("守衛都接上了，不用做什麼。", "The guard is connected everywhere. Nothing to do.")
        return result
    todo = [item["host"] for item in todo]
    done = each(disconnect, todo) if args.remove else each(connect, todo, args.guard_config)
    return {**result, **report(done, args.remove), "tools": [next((new for new in done if new["host"] == item["host"]), item) for item in tools]}


def report(done: list[dict], removed: bool = False) -> dict:
    """What happened, for a person: which tools, whether it was tried, where the copies are, and how to undo it."""
    failed = [item for item in done if item["state"] == "failed"]
    good = [item for item in done if item not in failed]
    names = say("、", ", ").join(item["tool"] for item in good)
    if removed:
        left = [item for item in good if item.get("plugin")]
        gone = say("、", ", ").join(item["tool"] for item in good if item not in left)
        told = say(f"守衛拿掉了：{gone}。開新的對話才算數。", f"The guard was taken out of {gone}. It counts from the next conversation.") if gone else say("沒有改任何檔案。", "No file was changed.")
    else:
        told = say(f"守衛接上了：{names}。每一個都當場試過，擋下了一次演練的 {TRY.rsplit(' ', 1)[0]}。開新的對話才算數。", f"The guard is connected in {names}. Each was tried on the spot and refused a rehearsed {TRY.rsplit(' ', 1)[0]}. It counts from the next conversation.") if good else say("守衛沒有接成。", "The guard could not be connected. ")
    copies = [item["backup"] for item in good if item.get("backup")]
    steps = [f"{item['tool']}{say('：', ': ')}{item['then']}" for item in good if item.get("then")] + ([] if removed or not good else [
        say(f"不想要守衛了：{command('--remove', '--apply')}（不要直接刪掉 {integrations.SOURCE}：守衛的程式不見了，AI 工具會連普通的命令都擋下）", f"To take the guard out again: {command('--remove', '--apply')} (do not just delete {integrations.SOURCE}: without its program the AI tools refuse even ordinary commands)")])
    return {"status": "FAILED" if failed else "REMOVED" if removed else "CONNECTED", "summary": told + ("" if not failed else "".join(f"{item['tool']}{say('：', ': ')}{item['why']}" for item in failed)),
            "rows": [row(item) for item in done] + ([say(f"原本的設定備份在：{'、'.join(copies)}", f"Copies of the settings as they were: {', '.join(copies)}")] if copies else []), "next_steps": steps,
            **({"_exit_code": 1} if failed else {})}


def view(value: dict) -> list[str]:
    return list(value.get("rows", []))
