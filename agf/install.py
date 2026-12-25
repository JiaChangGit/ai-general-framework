"""agf install: one command that puts the framework into a project, and later tells what a newer framework would change there.

agf project is the engine and stays exact: every choice is an option, and nothing is guessed. This is the front door for a
person. It looks at the files to see what kind of product this is, finds the AI tools on this computer, shows the choice in a few
lines, and writes after a yes. Rules the user gave on 2026-12-25: guess first and let the person nod; add a pack in the middle of
the work without asking, and say so in one line; when in doubt install one pack more; never update by itself, but remind, compare
what the new version changes for this product, and give advice.
"""

from __future__ import annotations

import argparse
import difflib
from fnmatch import fnmatchcase
import os
from pathlib import Path, PurePosixPath
import re
import sys

from . import manage, modules as catalog
from .common import AgfError
from .gittools import git

LIMIT = 20000  # file names looked at; a sign of the kind of product shows long before that
# Other people's code and build results say nothing about what this project is.
SKIP = {".git", ".svn", ".hg", "node_modules", "vendor", "third_party", "third-party", "build", "dist", "out", "target", ".venv", "venv", "__pycache__",
        ".agf", ".ai", ".claude", ".agents", ".codex", ".gemini", ".opencode"}
SAFETY = re.compile(r"授權|推送|刪除|覆蓋|金鑰|秘密|私人|sudo|push|guard|備份|不可復原", re.I)
CORE = "核心"


def _files(root: Path) -> list[str]:
    """Names only: what Git knows or would add; without Git, a walk that skips the same folders."""
    names = []
    try:
        if (root / ".git").exists():
            listed = git(root, "ls-files", "-co", "--exclude-standard", "-z", accepted=(0, 128), max_chars=4_000_000)
            names = [name for name in listed["stdout"].split("\0") if name] if listed["exit_code"] == 0 else []
    except (AgfError, OSError):
        names = []
    if not names:
        for folder, inside, files in os.walk(root):
            inside[:] = sorted(name for name in inside if name not in SKIP)
            names += [(Path(folder) / name).relative_to(root).as_posix() for name in sorted(files)]
            if len(names) >= LIMIT:
                break
    return [name for name in names[:LIMIT] if not SKIP & set(PurePosixPath(name).parts[:-1]) and not manage._managed_name(name)]


def _shows(name: str, sign: str) -> bool:
    """A sign with a slash at the end is the name of a folder anywhere above the file; without one, the name of the file."""
    *folders, last = name.lower().split("/")
    if sign.endswith("/"):
        return any(fnmatchcase(folder, sign.lower()[:-1]) for folder in folders)
    return fnmatchcase(last, sign.lower())


def detect(root: Path, registry: dict) -> dict[str, list[str]]:
    """Each pack that this project shows a sign of, with one or two files that show it. One sign is enough: a pack too many
    costs a line in the rules, a pack too few costs quality."""
    files = sorted(_files(root), key=lambda name: (name.count("/"), name))
    found = {}
    for name, module in catalog.packs(registry).items():
        seen: dict[str, str] = {}
        for file in files:
            sign = next((sign for sign in module["pack"]["signs"] if sign not in seen and _shows(file, sign)), None)
            if sign:
                seen[sign] = file
            if len(seen) == 2:
                break
        if seen:
            found[name] = sorted(set(seen.values()))
    return found


def _hosts() -> list[str]:
    return [host for host in manage.HOSTS if manage._installs(host, manage.executable(host))]


def _title(registry: dict, name: str) -> str:
    return registry[name]["pack"]["title"]


def _titles(registry: dict, names) -> str:
    return "、".join(f"「{_title(registry, name)}」" for name in sorted(names)) or "（沒有）"


def _pack_names(registry: dict, given) -> set[str]:
    known = catalog.packs(registry)
    by_title = {module["pack"]["title"]: name for name, module in known.items()}
    found = set()
    for item in given or []:
        for part in filter(None, re.split(r"[,，、\s]+", item)):
            name = part if part in known else by_title.get(part)
            if name is None:
                listed = "、".join(f"{name}（{module['pack']['title']}）" for name, module in sorted(known.items()))
                raise AgfError(f"沒有叫「{part}」的包。可以選的：{listed}")
            found.add(name)
    return found


def _engine(root: Path, operation: str, apply: bool, sink: dict | None = None, **choices) -> dict:
    options = {"target": str(root), "operation": operation, "apply": apply, "source": None, "host": None, "skill": None, "tools": None, "module": None,
               "accept_warn": None, "data_mode": None, "ai_traces": None, "packs": None, "packs_only": False, "sink": sink, **choices}
    return manage.project(argparse.Namespace(**options))


def _command(root: Path, *words: str) -> str:
    return " ".join(["agf install", *map(manage._quote, (root, *words))])


# What may go to other vendors, said at every first install. Allowed by default (the user, 2026-12-25), so it has to be said plainly.
SENDS = {
    "personal": "注意：AI 可以用 agf ask 把瑣碎工作交給別家的模型，這個專案還沒公開的檔案也可以送；免費模型的公司可能拿去改進產品，也可能有人看。"
                "密碼、金鑰、.env、個人資料一律不送。不要的話加 --data-mode off；要拿去賣的產品加 --data-mode commercial。",
    "commercial": "商用產品：別家的模型只收已經公開的檔案，還沒公開的只給 Claude；agf ask review 不能用；加入任何第三方的東西都先問授權；"
                  "閘道的程式查不到資安消息或有重大漏洞時就不用它。",
    "off": "agf ask 和 agf ask review 關著：什麼都不送給別家的模型。"}


def _still_off(root: Path, registry: dict, packs, data_mode: str) -> list[str]:
    """The guide about other vendors may come in without a question; sending them anything may not."""
    routing = catalog.by_option(registry, "--data-mode")
    if routing not in packs or data_mode != "off":
        return []
    return [f"agf ask 和 agf ask review 還是關著，專案內容不會送給別家的模型。要不要打開由使用者決定：{_command(root, '--add', routing, '--data-mode', 'personal')}"
            "（商用產品把 personal 換成 commercial，只送已經公開的檔）"]


def _yes(question: str, args) -> bool | None:
    """None when nobody is at the terminal: the question then goes back to whoever ran the command."""
    if getattr(args, "as_json", False) or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    try:
        return input(f"\n{question} [Y/n] ").strip().lower() in ("", "y", "yes", "好", "對", "是")
    except EOFError:
        return None


def _blocked(report: dict, root: Path) -> dict | None:
    """The engine's own reasons not to write, in words for a person."""
    if report["ready"]:
        return None
    changed = [item["path"] for item in report["drift"]]
    taken = [item["path"] for item in report["conflicts"]]
    denied = [f"{item['module']}（{item['permission']}）" for item in report["policy"]["violations"]]
    why = []
    if changed:
        why.append(f"AGF 裝的檔被改過：{'、'.join(changed[:6])}。先決定要留你的修改還是丟掉，才不會被蓋掉")
    if taken:
        why.append(f"同名的檔已經存在，不是 AGF 裝的：{'、'.join(taken[:6])}")
    if denied:
        why.append(f"專案的 {manage.POLICY} 不准：{'、'.join(denied)}")
    why += [item["problem"] for item in report.get("gate", {}).get("blocked", [])]
    return {"status": "BLOCKED", "target": str(root), "summary": "沒有改任何檔案。" + "；".join(why) + "。", "changed_by_you": changed, "in_the_way": taken,
            "next_steps": [f"看細節：agf install status --target {manage._quote(root)}"], "_exit_code": 1}


def _first(root: Path, registry: dict, args) -> dict:
    found = detect(root, registry)
    asked = _pack_names(registry, args.product)
    guess = "你選的" if asked else "看檔案猜的" if found else "看不出來是哪一類，所以先都裝；用不到的不會被讀"
    packs = asked or set(found) or {name for name, module in catalog.packs(registry).items() if module["pack"]["signs"]}
    data_mode = args.data_mode or manage.first_mode(root)
    if data_mode == "commercial" and "adopt-open-source" in catalog.packs(registry):
        packs.add("adopt-open-source")  # every licence matters in a product that is sold
    hosts = sorted(set(args.host or [])) or _hosts()
    nobody = not hosts
    hosts = hosts or sorted(manage.HOSTS)
    choices = {"host": hosts, "skill": args.skill, "packs": sorted(packs), "data_mode": data_mode, "ai_traces": args.ai_traces, "source": args.source}
    sink: dict = {}
    plan = _engine(root, "plan", False, sink, **choices)
    if problem := _blocked(plan, root):
        return problem
    packs = set(plan["packs"])
    if (routing := catalog.by_option(registry, "--data-mode")) not in asked:
        packs.discard(routing)  # it comes with the data mode, which `sends` explains; it is no kind of product
    own = [name for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md") if (root / name).exists() and name not in sink]
    again = ["--yes"] + [part for name in sorted(asked) for part in ("--product", name)] + [part for host in args.host or [] for part in ("--host", host)]
    again += [part for name in args.skill or [] for part in ("--skill", name)] + (["--data-mode", args.data_mode] if args.data_mode else [])
    again += (["--keep-ai-traces"] if args.ai_traces == "keep" else []) + (["--source", args.source] if args.source else [])
    question = f"{root.name} 會裝核心，加上{_titles(registry, packs)}，對嗎？"
    result = {"status": "ASK", "target": str(root), "summary": f"還沒有改任何檔案。{question}", "question": question, "packs_from": guess,
              "packs": [{"name": name, "title": _title(registry, name), "because": found.get(name, [])} for name in sorted(packs)],
              "left_out": [{"name": name, "title": module["pack"]["title"]}
                           for name, module in sorted(catalog.packs(registry).items()) if name not in packs and name not in plan["packs"]],
              "ai_tools": [manage.HOST_NAMES[host] for host in hosts], "ai_tools_found": not nobody, "files": len(sink), "your_files_kept": own,
              "data_mode": data_mode, "sends": SENDS[data_mode],
              "outside_the_folder_of_agf": plan["outside_managed_files"],
              "next_steps": [f"對的話：{_command(root, *again)}", f"想換：{_command(root)} --product 名稱 --yes（可以重複）"]}
    if not args.yes:
        if getattr(args, "as_json", False) or not sys.stdin.isatty() or not sys.stdout.isatty():
            return result
        print("\n".join(_view(result)))
        if not _yes(question, args):
            return {**result, "status": "NOT_INSTALLED", "summary": "沒有改任何檔案。"}
        result["already_shown"] = True
    done = _engine(root, "install", True, **choices)
    place = _command(root).removeprefix("agf install ")
    return {**result, "status": "INSTALLED", "question": None, "summary": f"裝好了：核心，加上{_titles(registry, packs)}。你原本的檔案一個都沒改。",
            "transaction": done.get("transaction"), "notices": [text for text in (done.get("event_warning"), done.get("ai_traces_warning")) if text] + _not_connected(plan, root),
            "next_steps": [f"在 {place} 開一個新對話，照平常交代工作就好。",
                           f"不想要了：agf install uninstall --target {place}（先預覽，加 --apply 才移除）"]}


def _not_connected(plan: dict, root: Path) -> list[str]:
    """Settings files of the person that were left alone: without a word they would think that the hand-off runs there too."""
    return [f"{name} 是你原本的，沒有動，所以 {manage.HOST_NAMES[host]} 不會自動讀交接、也不會提醒記錄。要接上，把 agf install plan --target {_command(root).removeprefix('agf install ')} 列出的那一段加進去"
            for host, name in manage.STEP_HOOKS.items() if any(text.startswith(f"Preserved existing {name},") for text in plan.get("notices", []))]


def _headings(before: list[str], after: list[str]) -> tuple[list[str], list[str], int, int]:
    """Which sections of a guide changed, the new lines, and how many lines came and went."""
    def above(lines: list[str], index: int) -> str:
        return next((line.lstrip("# ").strip() for line in reversed(lines[:index + 1]) if line.startswith("#")), "開頭")
    sections, new, added, removed = [], [], 0, 0
    for kind, a, b, c, d in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if kind == "equal":
            continue
        added, removed = added + d - c, removed + b - a
        new += [line.strip() for line in after[c:d] if line.strip()]
        places = [above(after, index) for index in range(c, d)] or [above(before, a)]
        sections = list(dict.fromkeys(sections + places))
    return sections, new, added, removed


def compare(root: Path, old: dict, desired: dict, registry: dict) -> list[dict]:
    """What the framework of today would change in this project, by what it means for the work and not by file name."""
    owners = {f".agf/managed/guides/{PurePosixPath(guide).name}": [] for module in registry.values() for guide in module["guides"]}
    for name, module in registry.items():
        for guide in module["guides"]:
            owners[f".agf/managed/guides/{PurePosixPath(guide).name}"].append(module["pack"]["title"] if module["pack"] else CORE)
    found, tools = [], 0
    for name in sorted(set(old["files"]) | set(desired)):
        if name == manage.LOCK:
            continue
        path = root / name
        before = path.read_bytes() if name in old["files"] and path.is_file() else b""
        after = desired[name]["data"] if name in desired else b""
        if before == after:
            continue
        if name.startswith(".agf/managed/runtime/"):
            tools += 1
            continue
        sections, new, added, removed = _headings(before.decode("utf-8", "replace").splitlines(), after.decode("utf-8", "replace").splitlines())
        kind = "rules" if name == manage.RULES else "guide" if name.startswith(".agf/managed/guides/") else "skill" if "/skills/" in name else "entry"
        item = {"kind": kind, "path": name, "change": "新增" if not before else "拿掉" if not after else "更新", "lines_added": added, "lines_removed": removed}
        if kind == "rules":
            item.update(what="每次對話都會讀的規則", when="馬上，每次對話", new_lines=[line[:120] for line in new[:6]], safety=any(SAFETY.search(line) for line in new))
        elif kind == "guide":
            item.update(what=f"指引 {PurePosixPath(name).name}（{'、'.join(owners.get(name) or [CORE])}）", when="做到那類工作時才讀", sections=sections[:4])
        elif kind == "skill":
            item.update(what=f"skill {name.split('/')[2]}", when="碰到對應的工作時")
        else:
            item.update(what="AGF 工具的執行說明" if name == manage.CLI_NOTE else f"AI 工具的入口檔 {name}", when="執行 agf 之前" if name == manage.CLI_NOTE else "開新對話時")
        found.append(item)
    if tools:
        found.append({"kind": "tools", "what": f"專案裡的工具副本（{tools} 個檔）", "when": "執行 agf 時", "change": "更新", "path": ".agf/managed/runtime/"})
    order = {"rules": 0, "entry": 1, "tools": 2, "skill": 3, "guide": 4}
    return sorted(found, key=lambda item: (order[item["kind"]], item["path"]))


def advice(affects: list[dict], new_packs=(), new_hosts=()) -> tuple[str, str]:
    """(now | soon | later | none, one sentence)."""
    rules = next((item for item in affects if item["kind"] == "rules"), None)
    if rules and rules["safety"]:
        return "now", "建議現在更新：改到的規則和授權、推送、刪除或私人資料有關，舊的規則會讓 AI 照舊的做法走。"
    if rules or new_packs or new_hosts or any(item["kind"] in ("entry", "tools", "skill") for item in affects):
        reasons = ([f"每次對話都會讀的規則改了 {rules['lines_added'] + rules['lines_removed']} 行"] if rules else []) + (["專案多了新的一類工作"] if new_packs else []) \
            + (["電腦上多了 AI 工具"] if new_hosts else [])
        return "soon", f"建議更新：{'；'.join(reasons) or '入口或工具有改'}。沒有安全問題，可以等手上的工作告一段落。"
    if affects:
        return "later", "不急：只有指引改了，下次做到那類工作之前再更新就好。"
    return "none", "不用更新。"


def _refresh(root: Path, old: dict, registry: dict, args) -> dict:
    """An installed project: compare, advise, and update only after a yes."""
    here = set(old.get("modules") or []) & set(catalog.packs(registry))
    extra = (_pack_names(registry, args.product) or set(detect(root, registry))) - here
    hosts = sorted(set(old["hosts"]) | set(args.host or _hosts()))
    new_hosts = [host for host in hosts if host not in old["hosts"]]
    choices = {"host": hosts, "packs": sorted(here | extra), "data_mode": args.data_mode, "ai_traces": args.ai_traces, "source": args.source,
               "skill": sorted(set(old.get("skills") or []) | set(args.skill)) if args.skill else None}
    sink: dict = {}
    plan = _engine(root, "plan", False, sink, **choices)
    affects = compare(root, old, sink, registry)
    level, words = advice(affects, extra, new_hosts)
    since = (old.get("source_version") or {}).get("date")
    today = (manage._source_version(Path(plan["source"])) or {}).get("date")
    result = {"status": "CURRENT", "target": str(root), "summary": f"{root.name} 裝的已經是最新的，不用做什麼。", "installed_from": since, "newest": today,
              "packs": [{"name": name, "title": _title(registry, name), "because": []} for name in sorted(here)], "affects": affects, "next_steps": []}
    if problem := _blocked(plan, root):
        return {**result, **problem}
    if not affects:
        return result
    added = f"，並加裝{_titles(registry, extra)}" if extra else ""
    question = f"要把 {root.name} 更新到新的 AGF{added or ' '}嗎？"
    result.update(status="UPDATE_AVAILABLE", advice=level, advice_text=words, question=question, new_packs=sorted(extra), new_ai_tools=[manage.HOST_NAMES[host] for host in new_hosts],
                  summary=f"有新的 AGF（你裝的是 {since or '沒有記日期'}，新的是 {today or '沒有記日期'}）。{words}",
                  next_steps=[f"要更新：{_command(root, '--yes')}"])
    if not args.yes:
        if getattr(args, "as_json", False) or not sys.stdin.isatty() or not sys.stdout.isatty():
            return result
        print("\n".join([result["summary"], "", *_view(result)]))
        if not _yes(question, args):
            return {**result, "summary": "沒有改任何檔案。"}
    done = _engine(root, "update", True, **choices)
    place = _command(root).removeprefix("agf install ")
    return {**result, "status": "UPDATED", "question": None, "summary": f"更新好了，改了 {len(done['changes'])} 個檔{added}。", "transaction": done.get("transaction"),
            "next_steps": [f"想退回去：agf install rollback --target {place}（先預覽，加 --apply 才退）"]}


def _change(root: Path, old: dict | None, registry: dict, args) -> dict:
    """--add and --remove act at once and touch nothing but that pack: a newer framework never comes in by the side door."""
    if old is None:
        raise AgfError(f"{root} 還沒裝 AGF。先執行：{_command(root)}")
    here = set(old.get("modules") or []) & set(catalog.packs(registry))
    add, remove = _pack_names(registry, args.add), _pack_names(registry, args.remove)
    if both := add & remove:
        raise AgfError(f"同一包不能又加又拿掉：{_titles(registry, both)}")
    names = add or remove
    guides = [f".agf/managed/guides/{PurePosixPath(guide).name}" for name in sorted(add) for guide in registry[name]["guides"]]
    after = (here | add) - remove
    routing = catalog.by_option(registry, "--data-mode")
    mode = old.get("data_mode", "off")
    data_mode = "off" if routing in remove else args.data_mode or mode
    if after == here and data_mode == mode:
        return {"status": "UNCHANGED", "target": str(root), "summary": f"{_titles(registry, names)}{'已經裝好了' if add else '本來就沒裝'}。", "read_first": guides, "next_steps": _still_off(root, registry, add, data_mode)}
    choices = {"packs": sorted(after), "packs_only": True, "data_mode": data_mode, "source": args.source}
    plan = _engine(root, "plan", False, **choices)
    if problem := _blocked(plan, root):
        source = Path(plan["source"])
        return {**problem, "read_first": [str(source / guide) for name in sorted(add) for guide in registry[name]["guides"]],
                "meaning": "沒裝成也不影響開工：read_first 列的是同樣內容的原檔，先讀再做，並告訴使用者哪個檔擋住了安裝。" if add else ""}
    _engine(root, "update", True, **choices)
    if after == here:
        say = f"資料模式從 {mode} 改成 {data_mode}。"
    elif add:
        say = f"已加裝{_titles(registry, add - here)}這一包，先讀完它的指引再開工。"
    else:
        say = f"已拿掉{_titles(registry, remove & here)}這一包，其他的都沒動。"
    return {"status": "ADDED" if add else "REMOVED", "target": str(root), "summary": say, "read_first": guides,
            **({"data_mode": data_mode} if routing in add else {}),
            "next_steps": _still_off(root, registry, add, data_mode)}


def reminder(start) -> str | None:
    """One line when the project around this folder was installed from an older framework; it never updates anything."""
    try:
        root = Path(start).resolve()
        root = next((folder for folder in (root, *root.parents) if (folder / manage.MANIFEST).is_file()), None)
        old = manage._manifest(root) if root else None
        if old is None:
            return None
        sink: dict = {}
        plan = _engine(root, "plan", False, sink)
        level, words = advice(compare(root, old, sink, catalog.load(plan["source"])))
    except (AgfError, OSError, ValueError, KeyError):
        return None
    return None if level == "none" else f"這個專案裝的是舊的 AGF。{words}看會影響哪些部分：{_command(root)}"


def _view(value: dict) -> list[str]:
    if value.get("already_shown"):  # the person has just read it and said yes
        return []
    rows = []
    for item in value.get("packs", []):
        rows.append(f"  ✓ {item['title']}" + (f"（看到 {'、'.join(item['because'])}）" if item.get("because") else ""))
    if value["status"] in ("ASK", "NOT_INSTALLED", "INSTALLED"):
        rows.insert(0, f"會裝的（{value['packs_from']}）：" if value["status"] != "INSTALLED" else "裝了：")
        rows.insert(1, "  ✓ 核心（規則、做事流程、交接、授權）")
        if value.get("left_out"):
            rows.append(f"  － 先不裝，用到時 AI 會自己加：{'、'.join(item['title'] for item in value['left_out'])}")
        rows += ["", f"接上的 AI 工具：{'、'.join(value['ai_tools'])}" + ("" if value["ai_tools_found"] else "（這台電腦沒找到，先都接好）")]
        if value["your_files_kept"]:
            rows.append(f"你原本的 {'、'.join(value['your_files_kept'])} 不會改；規則用另外的檔接上")
        rows.append("AGF 的檔不會進 Git" if value["outside_the_folder_of_agf"] else "AGF 的檔照專案現有的 Git 設定處理")
        rows += ["", value["sends"]]
    elif value.get("affects"):
        rows.insert(0, "已經裝的：")
        rows += ["", "新的 AGF 會影響這個專案的："]
        for item in value["affects"]:
            count = f"，多 {item['lines_added']} 行、少 {item['lines_removed']} 行" if "lines_added" in item else ""
            rows.append(f"  {item['change']}  {item['what']}{count}；{item['when']}")
            rows += [f"        + {line}" for line in item.get("new_lines", [])]
            if item.get("sections") and item["change"] == "更新":
                rows.append(f"        改到的段落：{'、'.join(item['sections'])}")
        rows += [f"  加裝  {name}" for name in value.get("new_packs", [])] + [f"  接上  {name}" for name in value.get("new_ai_tools", [])]
    if value.get("read_first"):
        rows += ["開工前先讀：", *(f"  {name}" for name in value["read_first"])]
    if value.get("meaning"):
        rows.append(value["meaning"])
    return rows + list(value.get("notices", []))


def install(args) -> dict:
    root = Path(getattr(args, "root", None) or args.folder).expanduser().resolve()
    if not root.is_dir():
        raise AgfError(f"找不到資料夾：{root}")
    if manage._is_home(root):
        raise AgfError(f"{root} 是你的家目錄，裝在這裡會影響底下每一個專案。請指定專案的資料夾。")
    old = manage._manifest(root)
    source = Path(args.source or (old or {}).get("source") or manage.SOURCE)
    registry = catalog.load(source)
    if args.add or args.remove:
        return _change(root, old, registry, args)
    return _refresh(root, old, registry, args) if old else _first(root, registry, args)


def register(subparsers) -> None:
    parser = subparsers.add_parser("install", help="Put the framework into a project, add a pack, or see what a newer framework would change there")
    parser.add_argument("folder", nargs="?", default=".", help="The project folder (default: this folder)")
    parser.add_argument("--root", help=argparse.SUPPRESS)  # the folder again, said as every other command says it
    parser.add_argument("--yes", "--apply", action="store_true", help="Write it; without this, and with nobody at a terminal to ask, only the question comes back")
    parser.add_argument("--product", action="append", metavar="PACK", help="Choose the packs yourself instead of letting the files decide (repeatable)")
    parser.add_argument("--add", action="append", metavar="PACK", help="Add a pack to an installed project now, and change nothing else (repeatable)")
    parser.add_argument("--remove", action="append", metavar="PACK", help="Take a pack out again, and change nothing else (repeatable)")
    parser.add_argument("--host", type=manage.host_name, choices=manage.HOSTS, action="append", help="Connect only these AI tools (default: every one found on this computer)")
    parser.add_argument("--skill", action="append", help="Also install this skill (repeatable)")
    parser.add_argument("--data-mode", choices=("personal", "commercial", "off"), help="What agf ask may send; commercial also asks about the licence of everything added")
    parser.add_argument("--keep-ai-traces", dest="ai_traces", action="store_const", const="keep", help="Let the files of AI tools into Git")
    parser.add_argument("--source", help="Framework checkout; defaults to this one, or the one recorded in the project")
    parser.set_defaults(func=install, terminal_view=_view)
