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

from . import commands, connect, manage, modules as catalog, standards
from .commands import say
from .common import AgfError
from .gittools import git

LIMIT = 20000  # file names looked at; a sign of the kind of product shows long before that
# Other people's code and build results say nothing about what this project is.
SKIP = {".git", ".svn", ".hg", "node_modules", "vendor", "third_party", "third-party", "build", "dist", "out", "target", ".venv", "venv", "__pycache__",
        ".agf", ".ai", ".claude", ".agents", ".codex", ".gemini", ".opencode"}
SAFETY = re.compile(r"授權|推送|刪除|覆蓋|金鑰|秘密|私人|sudo|push|guard|備份|不可復原", re.I)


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


def _core() -> str:
    return say("核心", "core")


def _list(items) -> str:
    return say("、", ", ").join(items)


def _hosts() -> list[str]:
    return [host for host in manage.HOSTS if manage._installs(host, manage.executable(host))]


def _title(registry: dict, name: str) -> str:
    return catalog.title(registry[name])


def _titles(registry: dict, names) -> str:
    return say("、", ", ").join(say(f"「{_title(registry, name)}」", f'"{_title(registry, name)}"') for name in sorted(names)) or say("（沒有）", "(none)")


def _pack_names(registry: dict, given) -> set[str]:
    known = catalog.packs(registry)
    by_title = {title: name for name, module in known.items() for title in (module["pack"]["title"], module["pack"]["title_en"])}
    found = set()
    for item in given or []:
        for part in filter(None, re.split(r"[,，、\s]+", item)):
            name = part if part in known else by_title.get(part)
            if name is None:
                listed = _list(say(f"{name}（{catalog.title(module)}）", f"{name} ({catalog.title(module)})") for name, module in sorted(known.items()))
                raise AgfError(say(f"沒有叫「{part}」的包。可以選的：{listed}", f"There is no pack called {part!r}. To choose from: {listed}"))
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
    "personal": ("注意：AI 可以用 agf ask 把瑣碎工作交給別家的模型，這個專案還沒公開的檔案也可以送；免費模型的公司可能拿去改進產品，也可能有人看。"
                "密碼、金鑰、.env、個人資料一律不送。不要的話加 --data-mode off；要拿去賣的產品加 --data-mode commercial。",
                 "Note: an AI may hand small work to other vendors' models with agf ask, files of this project that are not public included; the companies behind free models may use them "
                 "to improve their products, and people may read them. Passwords, keys, .env files and personal data are never sent. --data-mode off turns this off; for a product that is sold, "
                 "add --data-mode commercial."),
    "commercial": ("商用產品：別家的模型只收已經公開的檔案，還沒公開的只給 Claude；agf ask review 不能用；加入任何第三方的東西都先問授權；"
                  "閘道的程式查不到資安消息或有重大漏洞時就不用它。",
                   "A product that is sold: other vendors' models get only files that are already public, what is not public goes to Claude alone; agf ask review is off; every third-party "
                   "addition is asked about with its licence; the gateway is not used when its program has a serious hole or nobody could look up its security news."),
    "off": ("agf ask 和 agf ask review 關著：什麼都不送給別家的模型。", "agf ask and agf ask review are off: nothing goes to other vendors' models.")}


# For a computer without an AI tool: what each vendor's own page says, read on 2026-12-26. AGF does not install other people's software.
GET = (("Claude Code", ("要付費的 Claude 帳號（Pro、Max 這類），免費帳號不能用", "needs a paid Claude account (Pro, Max or similar); a free one does not work"), "curl -fsSL https://claude.ai/install.sh | bash", "irm https://claude.ai/install.ps1 | iex", "https://code.claude.com/docs/en/setup"),
       ("Codex", ("用 ChatGPT 帳號登入，官方建議付費方案", "signs in with a ChatGPT account; OpenAI recommends a paid plan"), "curl -fsSL https://chatgpt.com/codex/install.sh | sh", 'powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"', "https://github.com/openai/codex"),
       ("Antigravity", ("用 Google 帳號登入，付費方案能用的模型比較多", "signs in with a Google account; paid plans have more models"), "curl -fsSL https://antigravity.google/cli/install.sh | bash", "irm https://antigravity.google/cli/install.ps1 | iex", "https://antigravity.google/docs/cli-getting-started"),
       ("OpenCode", ("程式免費，模型自己接，費用看你接哪一家", "the program is free; you connect a model, and its vendor sets the price"), "curl -fsSL https://opencode.ai/v2/install | bash", "npm install -g @opencode/cli  # Node.js", "https://opencode.ai/docs"))


def _get_a_tool() -> list[str]:
    """Without an AI tool the framework does nothing at all, so say which there are, what they cost and the official command."""
    rows = [say("這台電腦還沒有 AI 工具，要有一個，AGF 才有作用。選一個就好，命令是各家官方的：", "There is no AI tool on this computer yet, and AGF does nothing without one. One is enough; these are the official commands:")]
    for name, cost, posix, windows, page in GET:
        rows += [f"  {name}{say('：', ': ')}{say(*cost)}", f"      {windows if os.name == 'nt' else posix}", say(f"      說明：{page}", f"      More: {page}")]
    return rows


# What works in every project: the first is what a person notices first, and it needs nothing but a second conversation.
TRY = ((("先做一件小事，做完說「記下來，明天接著做」；再開一個新對話，隨便說一句話", "新對話會先用三行說出：停在哪、接著做什麼、有沒有事在等你"),
        ("Do something small and say \"write this down, I will go on tomorrow\"; then start a new conversation and say anything", "it first tells you in three lines where the work stands, what comes next and what waits for you")),
       (("審查我最後一個 commit", "它會真的執行測試，並分開說：哪些確認過、哪些沒有驗證"),
        ("Review my last commit", "it really runs the tests, and says separately what it confirmed and what nobody checked")))


def _try(registry: dict, packs) -> list[dict]:
    """Two or three things to ask an AI now, and what one will see. After his own trial on 2026-12-26 the user did not know what the framework was good for."""
    own = [registry[name]["pack"]["try"] for name in sorted(packs) if registry[name]["pack"]["try"]]
    pairs = [say(*TRY[0]), *(say(trial["zh"], trial["en"]) for trial in own[:1]), *([] if own else [say(*TRY[1])]), ]
    return [{"ask": ask, "you_see": see} for ask, see in pairs]


def _tongue(args) -> None:
    """Ask once which language, when nobody ever said and the computer's own setting is not Chinese: many who read Chinese run an English system."""
    if getattr(args, "as_json", False) or args.yes or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return
    if os.environ.get("AGF_LANG"):  # said on the line itself: the later commands follow it
        return commands.remember_language(commands.language())
    if commands.chosen_language() or commands.language() == "zh":
        return
    try:
        answer = input("English: press Enter.  中文：按 1 再按 Enter。 ").strip().lower()
    except EOFError:
        return
    commands.remember_language("zh" if answer in ("1", "zh", "中", "中文") else "en")


def _still_off(root: Path, registry: dict, packs, data_mode: str) -> list[str]:
    """The guide about other vendors may come in without a question; sending them anything may not."""
    routing = catalog.by_option(registry, "--data-mode")
    if routing not in packs or data_mode != "off":
        return []
    return [say(f"agf ask 和 agf ask review 還是關著，專案內容不會送給別家的模型。要不要打開由使用者決定：{_command(root, '--add', routing, '--data-mode', 'personal')}"
            "（商用產品把 personal 換成 commercial，只送已經公開的檔）", f"agf ask and agf ask review are still off, so nothing goes to other vendors' models. The user decides whether to turn them on: {_command(root, '--add', routing, '--data-mode', 'personal')}"
            " (for a product that is sold, commercial instead of personal: only files that are already public are sent)")]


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
    denied = [f"{item['module']} ({item['permission']})" for item in report["policy"]["violations"]]
    why = []
    if changed:
        why.append(say(f"AGF 裝的檔被改過：{'、'.join(changed[:6])}。先決定要留你的修改還是丟掉，才不會被蓋掉", f"files that AGF installed were changed: {', '.join(changed[:6])}. Decide first whether to keep your changes or drop them, so that they are not overwritten"))
    if taken:
        why.append(say(f"同名的檔已經存在，不是 AGF 裝的：{'、'.join(taken[:6])}", f"files of the same name are already there and not from AGF: {', '.join(taken[:6])}"))
    if denied:
        why.append(say(f"專案的 {manage.POLICY} 不准：{'、'.join(denied)}", f"{manage.POLICY} of this project does not allow {', '.join(denied)}"))
    why += [item["problem"] for item in report.get("gate", {}).get("blocked", [])]
    return {"status": "BLOCKED", "target": str(root), "summary": say("沒有改任何檔案。", "No file was changed. ") + say("；", "; ").join(why) + say("。", "."), "changed_by_you": changed, "in_the_way": taken,
            "next_steps": [say(f"看細節：agf install status --target {manage._quote(root)}", f"Details: agf install status --target {manage._quote(root)}")], "_exit_code": 1}


def _standard(root: Path, args, old: dict | None = None) -> dict | None:
    """The standard that was said on the command line, or that a person at the terminal chooses. None: nobody said anything."""
    said = standards.make(args.standard, args.readers, args.web, args.site, args.model_host, (old or {}).get("standard"))
    if said or old or args.data_mode or args.yes or getattr(args, "as_json", False) or not (sys.stdin.isatty() and sys.stdout.isatty()) or standards.strict(standards.of(root)):
        return said
    try:
        return standards.ask(input)
    except EOFError:
        return None


def _held(standard: dict | None) -> tuple[list[str], list[str]]:
    """What a strict project still needs so that something holds it: a guard that sees reading, searching and questions. (notices, steps)"""
    if not standards.strict(standard):
        return [], []
    open_ = [item["tool"] for item in map(connect.look, connect.hosts()) if item["state"] != "connected" or not item.get("sees_all")]
    if not open_:
        return [], []
    return ([say(f"還沒有人擋：{'、'.join(open_)} 的守衛沒接上，或是舊的，看不到讀檔、上網和提問。現在「嚴」在那裡只是寫給 AI 看的規則。",
                 f"Nothing holds it yet in {', '.join(open_)}: the guard there is missing or an old one that does not see reading, the web and questions. For now strict is only words for the AI there.")],
            [say(f"接上守衛（會改 AI 工具的個人設定，由使用者決定）：{connect.command('--apply')}", f"Connect the guard (it changes the personal settings of the AI tools, so the user decides): {connect.command('--apply')}")])


def _switch(root: Path, old: dict, registry: dict, args) -> dict:
    """Loose or strict for a project that has AGF already. Only what the standard says changes; the guard lets an AI go one way only."""
    was, new = old.get("standard") or dict(standards.LOOSE), _standard(root, args, old)
    here = set(old.get("modules") or []) & set(catalog.packs(registry))
    mode, data_mode = old.get("data_mode", "off"), args.data_mode or standards.data_mode(new)
    if new == was and data_mode == mode:
        notices, steps = _held(new)
        return {"status": "UNCHANGED", "target": str(root), "standard": new, "summary": say(f"{root.name} 本來就是「{standards.title(new)}」，沒有改。", f"{root.name} is {standards.title(new)} already; nothing changed."),
                "means": standards.table(new), "notices": notices, "next_steps": steps}
    packs = here | ({"adopt-open-source"} & set(catalog.packs(registry)) if standards.strict(new) else set())
    choices = {"packs": sorted(packs), "packs_only": True, "data_mode": data_mode, "standard": new, "source": args.source}
    plan = _engine(root, "plan", False, **choices)
    if problem := _blocked(plan, root):
        return problem
    done = _engine(root, "update", True, **choices)
    told = (say(f"{root.name} 從「{standards.title(was)}」改成「{standards.title(new)}」了。", f"{root.name} went from {standards.title(was)} to {standards.title(new)}.") if standards.strict(was) != standards.strict(new)
            else say(f"{root.name} 還是「{standards.title(new)}」，內容改了。", f"{root.name} is still {standards.title(new)}, with other choices."))
    notices, steps = _held(new)
    return {"status": "CHANGED", "target": str(root), "standard": new, "data_mode": data_mode, "summary": told, "means": standards.table(new, was),
            "notices": [text for text in done.get("notices", []) if _standard_note(text)] + notices,
            "next_steps": [*steps, say("開一個新的對話才算數；開著的對話讀的還是舊的規則。", "It counts from the next conversation; one that is open has read the old rules.")]}


def _standard_note(text: str) -> bool:
    return any(text.startswith(f"Preserved existing {name}") for name in (manage.CODEX_CONFIG, manage.STEP_HOOKS["claude"]))


def _standard_words(standard: dict) -> list[str]:
    if not standards.strict(standard):
        return ["--standard", "loose"]
    return ["--standard", "strict", *(word for name in standard["readers"] for word in ("--readers", name)), *(word for name in standard.get("model_hosts", []) for word in ("--model-host", name)),
            "--web", standard["web"]["mode"], *(word for name in standard["web"]["sites"] for word in ("--site", name))]


def _first(root: Path, registry: dict, args) -> dict:
    found = detect(root, registry)
    asked = _pack_names(registry, args.product)
    guess = say("你選的", "your choice") if asked else say("看檔案猜的", "guessed from the files") if found else say("看不出來是哪一類，所以先都裝；用不到的不會被讀", "no sign of what kind of project this is, so all of them; one that is not needed is never read")
    packs = asked or set(found) or {name for name, module in catalog.packs(registry).items() if module["pack"]["signs"]}
    standard = _standard(root, args) or standards.of(root)
    data_mode = args.data_mode or (standards.data_mode(standard) if standards.strict(standard) or args.standard else manage.first_mode(root))
    if (data_mode == "commercial" or standards.strict(standard)) and "adopt-open-source" in catalog.packs(registry):
        packs.add("adopt-open-source")  # every licence matters in a product that is sold
    hosts = sorted(set(args.host or [])) or _hosts()
    nobody = not hosts
    hosts = hosts or sorted(manage.HOSTS)
    choices = {"host": hosts, "skill": args.skill, "packs": sorted(packs), "data_mode": data_mode, "standard": standard, "ai_traces": args.ai_traces, "source": args.source}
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
    again += _standard_words(standard) if args.standard or args.readers else []
    question = say(f"{root.name} 會裝核心，加上{_titles(registry, packs)}，標準是「{standards.title(standard)}」，對嗎？", f"{root.name} gets the core and {_titles(registry, packs)}, and is {standards.title(standard)}. Is that right?")
    result = {"status": "ASK", "target": str(root), "summary": say(f"還沒有改任何檔案。{question}", f"No file was changed yet. {question}"), "question": question, "packs_from": guess,
              "packs": [{"name": name, "title": _title(registry, name), "because": found.get(name, [])} for name in sorted(packs)],
              "left_out": [{"name": name, "title": catalog.title(module)}
                           for name, module in sorted(catalog.packs(registry).items()) if name not in packs and name not in plan["packs"]],
              "ai_tools": [manage.HOST_NAMES[host] for host in hosts], "ai_tools_found": not nobody, **({"get_an_ai_tool": _get_a_tool()} if nobody else {}), "files": len(sink), "your_files_kept": own,
              "data_mode": data_mode, "sends": say(*SENDS[data_mode]), "standard": standard, "means": standards.table(standard),
              "outside_the_folder_of_agf": plan["outside_managed_files"],
              "next_steps": [say(f"對的話：{_command(root, *again)}", f"If it is right: {_command(root, *again)}"), say(f"想換：{_command(root)} --product 名稱 --yes（可以重複）", f"To choose others: {_command(root)} --product NAME --yes (repeatable)"),
                             *([] if standards.strict(standard) else [say(f"先問使用者這個專案要「鬆」還是「嚴」。鬆就照上面；嚴（公司的專案、要賣的產品）要再問誰可以看、可以上哪些網站：{_command(root, '--standard', 'strict', '--readers', 'claude', '--web', 'only', '--site', 'docs.kernel.org', '--yes')}",
                                 f"Ask the user first: loose or strict? Loose is the line above. Strict (a company's project, a product) needs two more answers, who may see the files and which sites may be reached: {_command(root, '--standard', 'strict', '--readers', 'claude', '--web', 'only', '--site', 'docs.kernel.org', '--yes')}")])]}
    if not args.yes:
        if getattr(args, "as_json", False) or not sys.stdin.isatty() or not sys.stdout.isatty():
            return result
        print("\n".join(_view(result)))
        if not _yes(question, args):
            return {**result, "status": "NOT_INSTALLED", "summary": say("沒有改任何檔案。", "No file was changed.")}
        result["already_shown"] = True
    done = _engine(root, "install", True, **choices)
    place = _command(root).removeprefix("agf install ")
    told = say(f"裝好了：核心，加上{_titles(registry, packs)}。你原本的檔案一個都沒改。", f"Installed: the core and {_titles(registry, packs)}. None of your own files was changed.")
    if result.get("already_shown"):
        print(say("\n專案裝好了。", "\nThe project is ready."))
    guard = {} if nobody else _guard(root, args)
    held, steps = ([], []) if nobody else _held(standard)
    return {**result, "status": "INSTALLED", "question": None, "summary": told, **({"guard": guard["guard"]} if "guard" in guard else {}),
            "transaction": done.get("transaction"),
            "notices": [text for text in (done.get("event_warning"), done.get("ai_traces_warning")) if text] + _not_connected(plan, root) + [text for text in done.get("notices", []) if standards.strict(standard) and _standard_note(text)] + guard.get("notices", []) + held + (_get_a_tool() if nobody else []),
            **({} if nobody else {"try_now": _try(registry, packs)}),
            "next_steps": [say(f"{'裝好一個 AI 工具以後，' if nobody else ''}在 {place} 開一個新對話，照平常交代工作就好。", f"{'Once an AI tool is installed, start' if nobody else 'Start'} a new conversation in {place} and work as you always do."), *([say(f"到時候也可以接上守衛：{connect.command()}", f"Then you can connect the guard too: {connect.command()}")] if nobody else []), *(steps if held and not guard.get("steps") else guard.get("steps", [])),
                           say("以後不想要 AGF 了：agf install uninstall --computer（先列清單，你答應才移除）", "If you do not want AGF any more: agf install uninstall --computer (it shows a list first and waits for your yes)")]}


def _guard(root: Path, args) -> dict:
    """The guard is asked about once, after the project is done: it changes the person's own settings, for every project. `--yes` answers
    for the project only. Without a person at the terminal the question goes back with the result, and nothing outside the project changes."""
    tools, words = connect.offer(root)
    if not tools or args.guard is False:
        return {}
    if args.guard is None:
        if getattr(args, "as_json", False) or args.yes or not (sys.stdin.isatty() and sys.stdout.isatty()):
            return {"guard": {"connected": False, "tools": [item["tool"] for item in tools], "question": say(f"{connect.WHAT[0]}現在還沒接上，要接嗎？", f"{say(*connect.WHAT)} It is not connected yet. Connect it?"),
                              "if_the_user_says_yes": connect.command("--apply")},
                    "steps": [say(f"守衛還沒接上，問使用者要不要（它會改 AI 工具的個人設定，影響所有專案）。要的話：{connect.command('--apply')}", f"The guard is not connected. Ask the user whether they want it (it changes the personal settings of the AI tools, for every project). If so: {connect.command('--apply')}")]}
        if connect.said_no():
            return {"steps": [say(f"守衛沒有接（你之前說不要）。改變主意時：{connect.command('--apply')}", f"The guard is not connected (you said no before). If you change your mind: {connect.command('--apply')}")]}
        print("\n".join(words))
        answer = _yes(say("要接上守衛嗎？", "Connect the guard?"), args)
        if not answer:
            if answer is False:  # the terminal was closed without an answer: that is no "no"
                connect.remember_no()
            return {"steps": [say(f"守衛沒有接{'，以後也不再問' if answer is False else ''}。改變主意時：{connect.command('--apply')}", f"The guard is not connected{', and you will not be asked again' if answer is False else ''}. If you change your mind: {connect.command('--apply')}")]}
    done = connect.report(connect.each(connect.connect, [item["host"] for item in tools]))
    return {"guard": {"connected": done["status"] == "CONNECTED", "summary": done["summary"]}, "notices": [done["summary"], *done["rows"][len(tools):]], "steps": done["next_steps"]}


def _not_connected(plan: dict, root: Path) -> list[str]:
    """Settings files of the person that were left alone: without a word they would think that the hand-off runs there too."""
    return [say(f"{name} 是你原本的，沒有動，所以 {manage.HOST_NAMES[host]} 不會自動讀交接、也不會提醒記錄。要接上，把 agf install plan --target {_command(root).removeprefix('agf install ')} 列出的那一段加進去", f"{name} is your own and was left alone, so {manage.HOST_NAMES[host]} does not read the hand-off by itself and is not reminded to write it. To connect it, add the part that agf install plan --target {_command(root).removeprefix('agf install ')} shows")
            for host, name in manage.STEP_HOOKS.items() if any(text.startswith(f"Preserved existing {name},") for text in plan.get("notices", []))]


def _headings(before: list[str], after: list[str]) -> tuple[list[str], list[str], int, int]:
    """Which sections of a guide changed, the new lines, and how many lines came and went."""
    def above(lines: list[str], index: int) -> str:
        return next((line.lstrip("# ").strip() for line in reversed(lines[:index + 1]) if line.startswith("#")), say("開頭", "the beginning"))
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
            owners[f".agf/managed/guides/{PurePosixPath(guide).name}"].append(catalog.title(module) if module["pack"] else _core())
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
        item = {"kind": kind, "path": name, "change": say("新增", "new") if not before else say("拿掉", "gone") if not after else say("更新", "changed"), "lines_added": added, "lines_removed": removed}
        if kind == "rules":
            item.update(what=say("每次對話都會讀的規則", "the rules read in every conversation"), when=say("馬上，每次對話", "at once, in every conversation"), new_lines=[line[:120] for line in new[:6]], safety=any(SAFETY.search(line) for line in new))
        elif kind == "guide":
            item.update(what=say(f"指引 {PurePosixPath(name).name}（{'、'.join(owners.get(name) or [_core()])}）", f"guide {PurePosixPath(name).name} ({', '.join(owners.get(name) or [_core()])})"), when=say("做到那類工作時才讀", "read only when that kind of work comes up"), sections=sections[:4])
        elif kind == "skill":
            item.update(what=f"skill {name.split('/')[2]}", when=say("碰到對應的工作時", "when a matching task comes up"))
        else:
            item.update(what=say("AGF 工具的執行說明", "how to run the tools of AGF") if name == manage.CLI_NOTE else say(f"AI 工具的入口檔 {name}", f"the file {name}, which an AI tool reads first"), when=say("執行 agf 之前", "before agf is run") if name == manage.CLI_NOTE else say("開新對話時", "when a conversation starts"))
        found.append(item)
    if tools:
        found.append({"kind": "tools", "what": say(f"專案裡的工具副本（{tools} 個檔）", f"the copy of the tools in the project ({tools} files)"), "when": say("執行 agf 時", "when agf is run"), "change": say("更新", "changed"), "path": ".agf/managed/runtime/"})
    order = {"rules": 0, "entry": 1, "tools": 2, "skill": 3, "guide": 4}
    return sorted(found, key=lambda item: (order[item["kind"]], item["path"]))


def advice(affects: list[dict], new_packs=(), new_hosts=()) -> tuple[str, str]:
    """(now | soon | later | none, one sentence)."""
    rules = next((item for item in affects if item["kind"] == "rules"), None)
    if rules and rules["safety"]:
        return "now", say("建議現在更新：改到的規則和授權、推送、刪除或私人資料有關，舊的規則會讓 AI 照舊的做法走。", "Better update now: the changed rules are about permission, pushing, deleting or private data, and with the old ones an AI goes on the old way.")
    if rules or new_packs or new_hosts or any(item["kind"] in ("entry", "tools", "skill") for item in affects):
        reasons = ([say(f"每次對話都會讀的規則改了 {rules['lines_added'] + rules['lines_removed']} 行", f"{rules['lines_added'] + rules['lines_removed']} lines changed in the rules read in every conversation")] if rules else []) + ([say("專案多了新的一類工作", "the project has a new kind of work")] if new_packs else []) \
            + ([say("電腦上多了 AI 工具", "there is a new AI tool on this computer")] if new_hosts else [])
        return "soon", say(f"建議更新：{'；'.join(reasons) or '入口或工具有改'}。沒有安全問題，可以等手上的工作告一段落。", f"An update is worth it: {'; '.join(reasons) or 'an entry file or the tools changed'}. Nothing about security, so it can wait until the present work is done.")
    if affects:
        return "later", say("不急：只有指引改了，下次做到那類工作之前再更新就好。", "No hurry: only guides changed. Update before the next work of that kind.")
    return "none", say("不用更新。", "No update is needed.")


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
    result = {"status": "CURRENT", "target": str(root), "summary": say(f"{root.name} 裝的已經是最新的，不用做什麼。", f"{root.name} already has the newest version. Nothing to do."), "installed_from": since, "newest": today,
              "packs": [{"name": name, "title": _title(registry, name), "because": []} for name in sorted(here)], "affects": affects, "next_steps": []}
    if problem := _blocked(plan, root):
        return {**result, **problem}
    if not affects:
        return result
    added = say(f"，並加裝{_titles(registry, extra)}", f" and add {_titles(registry, extra)}") if extra else ""
    question = say(f"要把 {root.name} 更新到新的 AGF{added or ' '}嗎？", f"Update {root.name} to the new AGF{added}?")
    result.update(status="UPDATE_AVAILABLE", advice=level, advice_text=words, question=question, new_packs=sorted(extra), new_ai_tools=[manage.HOST_NAMES[host] for host in new_hosts],
                  summary=say(f"有新的 AGF（你裝的是 {since or '沒有記日期'}，新的是 {today or '沒有記日期'}）。{words}", f"There is a newer AGF (yours: {since or 'no date'}, newest: {today or 'no date'}). {words}"),
                  next_steps=[say(f"要更新：{_command(root, '--yes')}", f"To update: {_command(root, '--yes')}")])
    if not args.yes:
        if getattr(args, "as_json", False) or not sys.stdin.isatty() or not sys.stdout.isatty():
            return result
        print("\n".join([result["summary"], "", *_view(result)]))
        if not _yes(question, args):
            return {**result, "summary": say("沒有改任何檔案。", "No file was changed.")}
    done = _engine(root, "update", True, **choices)
    place = _command(root).removeprefix("agf install ")
    return {**result, "status": "UPDATED", "question": None, "summary": say(f"更新好了，改了 {len(done['changes'])} 個檔{added}。", f"Updated: {len(done['changes'])} files changed{added}."), "transaction": done.get("transaction"),
            "next_steps": [say(f"想退回去：agf install rollback --target {place}（先預覽，加 --apply 才退）", f"To go back: agf install rollback --target {place} (a preview; --apply does it)")]}


def _change(root: Path, old: dict | None, registry: dict, args) -> dict:
    """--add and --remove act at once and touch nothing but that pack: a newer framework never comes in by the side door."""
    if old is None:
        raise AgfError(say(f"{root} 還沒裝 AGF。先執行：{_command(root)}", f"{root} does not have AGF yet. First run: {_command(root)}"))
    here = set(old.get("modules") or []) & set(catalog.packs(registry))
    add, remove = _pack_names(registry, args.add), _pack_names(registry, args.remove)
    if both := add & remove:
        raise AgfError(say(f"同一包不能又加又拿掉：{_titles(registry, both)}", f"The same pack cannot be added and taken out at once: {_titles(registry, both)}"))
    names = add or remove
    guides = [f".agf/managed/guides/{PurePosixPath(guide).name}" for name in sorted(add) for guide in registry[name]["guides"]]
    after = (here | add) - remove
    routing = catalog.by_option(registry, "--data-mode")
    mode = old.get("data_mode", "off")
    data_mode = "off" if routing in remove else args.data_mode or mode
    if after == here and data_mode == mode:
        return {"status": "UNCHANGED", "target": str(root), "summary": say(f"{_titles(registry, names)}{'已經裝好了' if add else '本來就沒裝'}。", f"{_titles(registry, names)}: {'already installed' if add else 'was not installed'}."), "read_first": guides, "next_steps": _still_off(root, registry, add, data_mode)}
    choices = {"packs": sorted(after), "packs_only": True, "data_mode": data_mode, "source": args.source}
    plan = _engine(root, "plan", False, **choices)
    if problem := _blocked(plan, root):
        source = Path(plan["source"])
        return {**problem, "read_first": [str(source / guide) for name in sorted(add) for guide in registry[name]["guides"]],
                "meaning": say("沒裝成也不影響開工：read_first 列的是同樣內容的原檔，先讀再做，並告訴使用者哪個檔擋住了安裝。", "Work can start without it: read_first lists the original files with the same text. Read them first, and tell the user which file stopped the installation.") if add else ""}
    _engine(root, "update", True, **choices)
    if after == here:
        told = say(f"資料模式從 {mode} 改成 {data_mode}。", f"The data mode went from {mode} to {data_mode}.")
    elif add:
        told = say(f"已加裝{_titles(registry, add - here)}這一包，先讀完它的指引再開工。", f"Added {_titles(registry, add - here)}. Read its guides before starting.")
    else:
        told = say(f"已拿掉{_titles(registry, remove & here)}這一包，其他的都沒動。", f"Took out {_titles(registry, remove & here)}. Nothing else changed.")
    return {"status": "ADDED" if add else "REMOVED", "target": str(root), "summary": told, "read_first": guides,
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
    return None if level == "none" else say(f"這個專案裝的是舊的 AGF。{words}看會影響哪些部分：{_command(root)}", f"This project has an older AGF. {words} What an update changes: {_command(root)}")


def _tries(value: dict) -> list[str]:
    if not value.get("try_now"):
        return []
    rows = ["", say("現在就能試（在專案裡開新對話，貼其中一句）：", "Try it now (start a conversation in the project and paste one of these):")]
    for item in value["try_now"]:
        rows += [f"  • {item['ask']}", say(f"      你會看到：{item['you_see']}", f"      You will see: {item['you_see']}")]
    return rows


def _view(value: dict) -> list[str]:
    if value.get("already_shown"):  # the person has just read it and said yes
        return _tries(value) + ([""] if value.get("notices") else []) + list(value.get("notices", []))
    rows = []
    for item in value.get("packs", []):
        rows.append(f"  ✓ {item['title']}" + (say(f"（看到 {'、'.join(item['because'])}）", f" (seen: {', '.join(item['because'])})") if item.get("because") else ""))
    if value["status"] in ("ASK", "NOT_INSTALLED", "INSTALLED"):
        rows.insert(0, say(f"會裝的（{value['packs_from']}）：", f"To install ({value['packs_from']}):") if value["status"] != "INSTALLED" else say("裝了：", "Installed:"))
        rows.insert(1, say("  ✓ 核心（規則、做事流程、交接、授權）", "  ✓ Core (rules, ways of working, hand-off, permission)"))
        if value.get("left_out"):
            rows.append(say(f"  － 先不裝，用到時 AI 會自己加：{'、'.join(item['title'] for item in value['left_out'])}", f"  – Left out; the AI adds them when the work needs it: {', '.join(item['title'] for item in value['left_out'])}"))
        rows += ["", say(f"接上的 AI 工具：{'、'.join(value['ai_tools'])}", f"AI tools connected: {', '.join(value['ai_tools'])}") + ("" if value["ai_tools_found"] else say("（這台電腦沒找到，先都接好）", " (none was found on this computer; all are prepared)"))]
        if value["your_files_kept"]:
            rows.append(say(f"你原本的 {'、'.join(value['your_files_kept'])} 不會改；規則用另外的檔接上", f"Your own {', '.join(value['your_files_kept'])} will not be changed; the rules are connected through files of their own"))
        rows.append(say("AGF 的檔不會進 Git", "The files of AGF stay out of Git") if value["outside_the_folder_of_agf"] else say("AGF 的檔照專案現有的 Git 設定處理", "Git treats the files of AGF as the project is set up now"))
        rows += ["", say(f"標準：{standards.title(value['standard'])}", f"Standard: {standards.title(value['standard'])}"), *value["means"]]
        rows += [] if standards.strict(value["standard"]) else ["", value["sends"]]
    elif value.get("means"):
        rows += value["means"]
    elif value.get("affects"):
        rows.insert(0, say("已經裝的：", "Installed now:"))
        rows += ["", say("新的 AGF 會影響這個專案的：", "What the new AGF changes in this project:")]
        for item in value["affects"]:
            count = say(f"，多 {item['lines_added']} 行、少 {item['lines_removed']} 行", f", {item['lines_added']} lines more, {item['lines_removed']} less") if "lines_added" in item else ""
            rows.append(f"  {item['change']}  {item['what']}{count}{say('；', '; ')}{item['when']}")
            rows += [f"        + {line}" for line in item.get("new_lines", [])]
            if item.get("sections") and item["change"] == say("更新", "changed"):
                rows.append(say(f"        改到的段落：{'、'.join(item['sections'])}", f"        Sections: {', '.join(item['sections'])}"))
        rows += [say(f"  加裝  {name}", f"  add      {name}") for name in value.get("new_packs", [])] + [say(f"  接上  {name}", f"  connect  {name}") for name in value.get("new_ai_tools", [])]
    rows += _tries(value)
    if value.get("read_first"):
        rows += [say("開工前先讀：", "Read before starting:"), *(f"  {name}" for name in value["read_first"])]
    if value.get("meaning"):
        rows.append(value["meaning"])
    return rows + list(value.get("notices", []))


def install(args) -> dict:
    _tongue(args)
    root = Path(getattr(args, "root", None) or args.folder).expanduser().resolve()
    if not root.is_dir():
        raise AgfError(say(f"找不到資料夾：{root}", f"No such folder: {root}"))
    if manage._is_home(root):
        raise AgfError(say(f"{root} 是你的家目錄，裝在這裡會影響底下每一個專案。請指定專案的資料夾。", f"{root} is your home folder. Installing here would change every project below it. Name the folder of a project."))
    old = manage._manifest(root)
    source = Path(args.source or (old or {}).get("source") or manage.SOURCE)
    registry = catalog.load(source)
    if args.add or args.remove:
        if args.standard or args.readers or args.web or args.site or args.model_host:
            raise AgfError(say("一次做一件事：先換標準，再加裝或拿掉。", "One thing at a time: first the standard, then the packs."))
        return _change(root, old, registry, args)
    if old and (args.standard or args.readers or args.web or args.site or args.model_host):
        return _switch(root, old, registry, args)
    if not old:
        return _first(root, registry, args)
    result = _refresh(root, old, registry, args)
    if args.guard and result["status"] in ("CURRENT", "UPDATED"):  # said on the command line; a project that is already there is not asked
        guard = _guard(root, args)
        result = {**result, **({"guard": guard["guard"]} if "guard" in guard else {}), "notices": [*result.get("notices", []), *guard.get("notices", [])],
                  "next_steps": [*(result.get("next_steps") or []), *guard.get("steps", [])]}
    return result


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
    parser.add_argument("--standard", choices=standards.NAMES, help="loose (the default) or strict: who may see unpublished files, which sites may be reached, and asking about every licence")
    parser.add_argument("--readers", choices=tuple(standards.READERS), action="append", help="Strict: who may see files that are not published; local means models on the company's own computers (repeatable)")
    parser.add_argument("--model-host", action="append", metavar="COMPUTER", help="Strict, with --readers local: the computer that the company's own model runs on (repeatable)")
    parser.add_argument("--web", choices=tuple(standards.WEB), help="Strict: every site, every site except those named, only those named, or none")
    parser.add_argument("--site", action="append", metavar="SITE", help="Strict, with --web except or only: a site and what is below it; search stands for searching the web (repeatable)")
    parser.add_argument("--keep-ai-traces", dest="ai_traces", action="store_const", const="keep", help="Let the files of AI tools into Git")
    parser.add_argument("--guard", action=argparse.BooleanOptionalAction, default=None, help="Connect the guard too, or do not ask about it; it changes the settings of your AI tools for every project")
    parser.add_argument("--source", help="Framework checkout; defaults to this one, or the one recorded in the project")
    parser.set_defaults(func=install, terminal_view=_view)
