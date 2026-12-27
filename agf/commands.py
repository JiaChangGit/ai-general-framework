"""The names of the commands: eight groups, one table.

Until 2026-12-25 there were 31 commands with up to eleven operations each, and models had to read long documents to find one.
Everything that names a command comes from this table: the command line, its help in two languages, docs/cli/, and the short
list each project gets for its AI tools. An old name does nothing any more but say the new one (user, 2026-12-26).

A row: the words, the old words (cli.py still builds its parsers under them), one sentence in Traditional Chinese, the same in English. A group's own name alone is a
command only where a row says so (`agf install FOLDER`). A file or folder that is called like an action is written ./action.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
from pathlib import Path
import re
import shlex

from .common import AgfError, write_text

# group: (Chinese, English, example)
GROUPS = {
    "install": ("把 AGF 裝進專案、加裝一包、比較新版、移除", "Put AGF into a project, add a pack, compare with a newer version, remove it", "agf install --add web"),
    "start": ("接著做：每個專案停在哪裡、留交接、記經驗", "Pick up the work: where each project stands, leave a hand-off, record a lesson", "agf start step --done \"...\" --why \"...\" --next \"...\""),
    "check": ("檢查專案、執行命令並留證據、AI 痕跡、資安消息", "Check a project, run a command and keep the evidence, traces of AI tools, security news", "agf check run --output-dir out -- make test"),
    "ask": ("把瑣事交給別家的模型，或請別家審查 commit", "Hand small work to another vendor's model, or have it review commits", "agf ask --task summary --file notes.md --prompt \"...\""),
    "safe": ("推送、刪除、會丟掉東西的 Git 命令：先備份再做", "Push, delete, Git commands that discard work: back up first, then do it", "agf safe push --repo . -- git push origin main"),
    "read": ("讀規格和大檔案的一小段，核對引用", "Read a small part of a specification or a large file, check a citation", "agf read outline spec.pdf"),
    "make": ("做教學頁、圖、文章、影片，做完檢查", "Make a teaching page, a diagram, a text or a film, and check it", "agf make page FOLDER"),
    "limits": ("這台電腦還能承受多少；跑很重的命令；在乾淨的容器裡照 README 走", "What this computer can take; run heavy work; follow a README in a clean container", "agf limits run --need 4g -- make -j2"),
}

TABLE = [tuple(part.strip() for part in line.split("|")) for line in """
install | install | 裝進專案；已經裝了就比較新舊，答應才更新 | Install into a project; in an installed one, compare with the newer version and update only after a yes
install status | project status | 裝了什麼，檔案有沒有被改過、規則有沒有接上 | What is installed, whether files were changed, whether the rules are connected
install plan | project plan | 列出會寫哪些檔，不寫 | List the files that would be written; writes nothing
install exact | project install | 每個選項都自己寫清楚的安裝，不猜 | Install with every choice spelled out; nothing is guessed
install update | project update | 照紀錄的選擇更新，每個選項可以自己寫 | Update with the recorded choices; every option can be spelled out
install rollback | project rollback | 退回上一次安裝或更新之前 | Go back to before the last install or update
install remove | project remove | 拿掉一個 skill，你改過的檔留著 | Take one skill out; files you changed stay
install uninstall | project uninstall | 移除整個 AGF，你改過的檔留著並列出 | Remove AGF from the project; files you changed stay and are listed
install module list | module list | 列出每個模組、權限和常駐文字的大小 | List the modules, their permissions and the size of their resident text
install module show | module show | 一個模組的完整內容 | Everything one module declares
install module vet | module vet | 審查別人的 skill：固定版本、掃描、隔離試跑 | Review a third-party skill: pin, scan, trial run
install module approve | module approve | 記錄有人看過第三方模組裡會執行的檔 | Record that a person read the files of a third-party module that can run
install module verify | module verify | 重新核對第三方模組的雜湊 | Hash the third-party modules again
install profile show | profile show | 目前生效的個人與專案習慣 | The personal and project preferences in effect
install profile note | profile note | 記下使用者的一個要求，確認前不生效 | Note a request of the user; it changes nothing until they confirm it
install profile pending | profile pending | 還在等使用者確認的要求 | Requests that wait for the user's confirmation
install profile accept | profile accept | 使用者確認了，留下 | Keep requests the user confirmed
install profile drop | profile drop | 使用者沒有確認，忘掉 | Forget requests the user did not confirm
install profile init | profile init | 建立一份個人設定檔 | Write a first profile file
install guard | integration guard | 接上或拿掉守衛；影響這台電腦的所有專案 | Connect the guard, see whether it works, take it out; it counts for every project on this computer
install templates | integration list | 列出可以拿來用的範本 | List the templates
install template | integration template | 印出或寫出一份範本，例如守衛的設定 | Show or write one template, such as the guard's settings
install hook | integration hook | 產生 Git 或 AI 工具的 hook | Prepare a hook for Git or for an AI tool
start | overview | 一次看完資料夾裡每個專案停在哪裡、什麼在等人 | Every project in a folder: where it stands and what waits for a person
start step | step | 每做完一步記一次，改寫新對話先讀的那一頁；不加選項就看那一頁 | Record one finished step and rewrite the page a new conversation reads first; without options, show it
start pack | pack | 換電腦：把喜好、習慣和交接打包成一個檔，自己帶過去 | For another computer: put preferences, habits and hand-offs into one file that you carry yourself
start unpack | unpack | 在新電腦打開；已經有的不會蓋掉 | Open that file on the new computer; nothing there is overwritten
start tidy | task tidy | 把交接檔的舊進度移到旁邊的檔，太長時用 | Move old progress notes out of a long hand-off file
start lesson add | lessons add | 記一筆經驗：同一件事卡兩次、被工具誤導、被糾正 | Record a lesson: stuck twice, misled by a tool, corrected by the user
start lesson list | lessons list | 還沒有決定的經驗，又發生過的排前面 | Lessons without a decision, those that came back first
start lesson collect | lessons collect | 把各專案的經驗收集到框架 | Collect the lessons of projects into the framework
start lesson status | lessons status | 決定一筆經驗採用或不採用 | Decide a lesson: adopted or rejected
start lesson publish | lessons publish | 產生可以公開的經驗摘要 | Write a summary of lessons that may be published
check | check | 跑專案自己設定的檢查；沒設定不算過 | Run the checks the project configured; an empty list does not pass
check run | run | 執行一個命令，留下退出碼和有限的輸出 | Run one command and keep its exit code and a bounded output
check alerts | alerts | 用到的工具有沒有資安消息；給更新或退版的建議 | Security news about the tools in use, with advice to update or go back
check traces | traces check | 找出 AI 工具的檔和署名有沒有進 Git | Find files and signatures of AI tools that reached Git
check traces hook | traces hook | 裝上擋 AI 署名的 commit-msg hook | Install the commit-msg hook that refuses AI signatures
check traces exclude | traces exclude | 讓 Git 看不到 AI 工具的檔 | Keep the files of AI tools out of Git
check traces remove | traces remove | 拿掉上面那個設定 | Take that setting out again
check tools | doctor | 這台電腦有哪些 AI 工具和開發工具 | Which AI tools and developer tools this computer has
check framework | health | 框架自己的體檢，不花錢 | The framework's own checks that cost nothing
check package | audit | 框架的檔案結構、連結、文件和程式是否一致 | Structure, links, and whether the documents agree with the code
ask | ask | 把快查、摘要、核對格式、初審交給量過的模型 | Hand quick lookups, summaries, format checks and first reviews to measured models
ask review | review | 請 Codex 正式審查一段 commit | A formal review of commits by the Codex CLI
safe push | safe-remote | 掃密鑰、備份遠端，再 push、開 PR 或發行 | Scan for secrets, back up the remote, then push, open a PR or release
safe git | safe-git | 備份後執行會丟掉修改的 Git 命令 | Back up, then run a Git command that discards work
safe delete | safe-delete | 備份後刪除專案裡的檔案 | Back up, then delete files of a project
safe backups | backup list | 列出備份 | List the backups
safe restore | backup restore | 從備份放回去 | Put a backup back
safe prune | backup prune | 清掉過期的備份 | Remove backups that are too old
safe scan | gate scan | 用固定版本的掃描器檢查一個資料夾 | Check a folder with scanners of fixed versions
read info | source inspect | 文件的格式、大小、雜湊，不印內容 | Format, size and hash of a document, without its text
read text | source excerpt | 讀指定的頁或行，或找字出現的地方 | Read chosen pages or lines, or the places where some words stand
read outline | source outline | PDF 的章節目錄，或某一節的文字 | The sections of a PDF, or the text of one section
read table | source table | PDF 表格的列，欄位和 bit 不會對錯 | Rows of a table in a PDF, with bits and fields kept together
read cite | source cite | 核對一句引文和它的頁碼、圖號 | Check a quote with its page and figure number
read quotes | source quotes | 查別的模型給的引文是不是真的在檔案裡 | Look up the quotes of another model's findings in the files
read names | source names | 同一個縮寫有幾種全名，這一頁用哪個 | Abbreviations with more than one full name
read diff | source diff | 兩版文件差在哪裡 | What changed between two versions of a document
read recall | memory recall | 以前做過什麼：一次查完經驗、交接、文件、程式和 commit 的理由，附出處 | What was done before: lessons, hand-offs, documents, code and the reasons in commits in one search, with the place of each
read callers | memory callers | 誰呼叫這個函式，它又呼叫誰（codegraph） | Who calls a function, and what it calls (codegraph)
make page | page build | 把一個資料夾的 Markdown 和圖做成教學網頁（VitePress、D2） | Build teaching pages from a folder of Markdown and drawings (VitePress, D2)
make page check | page check | 拿 PDF 核對頁面上的每一個出處 | Compare every source on the pages with its PDF
make page review | page review | 請 Codex 拿來源逐句核對教學頁 | The Codex CLI compares pages with their sources
make page site | page site | 找整個網站斷掉的連結（lychee） | List the broken links of a site (lychee)
make page example | page example | 寫出一份可以照著改的範例 | Write a small example to start from
make page steps | page steps | 寫出一個按「下一步」看的網頁，內容是程式真的跑過的紀錄 | Write a page that shows a recorded run one step at a time
make text compare | draft compare | 新的一段和寫好的部分有沒有前後不一 | Compare a new part with the finished ones
make text tone | draft tone | 和使用者認可的文字比，哪裡像 AI 寫的 | Compare the tone with a text the user approved
make natural text | natural text | 中文裡像 AI 寫的句子 | Sentences in a Chinese text that read as machine-written
make natural motion | natural motion | 動畫的節奏 | The timing of an animation
make natural voice | natural voice | 旁白念錯的字、停頓、速度 | Misread words, pauses and speed of a narration
make natural page | natural page | 網頁有哪些 AI 常見的樣子 | Habits of machine-made web pages
make film | film start | 寫下影片計畫，列出還要決定的事 | Write the plan of a film and list what is still open
make film check | film check | 對照計畫檢查做好的影片 | Compare the finished film with its plan
limits | limits | 現在還有多少記憶體、磁碟、電力 | Memory, disk and power left now
limits run | limits run | 有空間才開始跑很重的命令，不夠時先停掉它 | Start only when there is room, and stop it before the computer runs out
limits give-back | limits give-back | 把檔案快取的記憶體還給 Windows，只有 WSL 用得到 | WSL: return memory used as file cache to Windows
limits fresh | fresh | 在乾淨的容器裡照 README 或 CI 走一次 | Follow a README or a CI workflow in a clean container
""".strip().splitlines()]
BY_NEW = {tuple(row[0].split()): row for row in TABLE}
BY_OLD = {tuple(row[1].split()): row for row in TABLE}
SHARED = {name[:2] for name in BY_NEW if len(name) == 3} - set(BY_NEW)  # (make, natural): not a command, several commands begin with it
HELP = Path(__file__).with_name("help.json")
WORD = {"zh": {"options": "選項", "positional arguments": "要寫的內容", "show this help message and exit": "顯示這份說明"}, "en": {}}


def _language_file() -> Path:
    from . import profiles
    return profiles.user_path().parent / "language"


def chosen_language() -> str | None:
    """What a person said: AGF_LANG, then their profile, then the answer they once gave the installer. None when nobody said anything."""
    from . import profiles
    if os.environ.get("AGF_LANG"):
        return os.environ["AGF_LANG"]
    try:
        chosen = json.loads(profiles.user_path().read_text(encoding="utf-8-sig")).get("language")
    except (OSError, ValueError, AttributeError, AgfError):
        chosen = None
    if not isinstance(chosen, str) or not chosen:
        try:
            chosen = _language_file().read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            chosen = None
    return chosen or None


def remember_language(tongue: str) -> None:
    write_text(_language_file(), tongue + "\n", overwrite=True)


def language() -> str:
    """zh or en: what the person chose, or else the computer's own setting."""
    chosen = chosen_language()
    if not chosen:
        chosen = next((os.environ[name] for name in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(name)), "")
        if os.name == "nt" and not chosen:
            import ctypes
            chosen = "zh" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x04 else "en"
    return "zh" if chosen.lower().startswith("zh") else "en"


def say(chinese: str, english: str) -> str:
    """A text for a person, in their language. The two stand side by side in the code, so that neither is forgotten when one changes."""
    return chinese if language() == "zh" else english


def _longest(words: list[str], names: dict) -> tuple | None:
    return next((tuple(words[:size]) for size in (3, 2, 1) if tuple(words[:size]) in names), None)


def resolve(argv: list[str]) -> tuple[tuple | None, list[str], bool]:
    """(row of the table, the arguments after the name, whether an old name was typed)."""
    if argv and argv[0] in GROUPS:
        found = _longest(argv, BY_NEW)
        return (BY_NEW[found], argv[len(found):], False) if found else (None, argv[1:], False)
    found = _longest(argv, BY_OLD)
    return (BY_OLD[found], argv[len(found):], True) if found else (None, argv, False)


# Taken out on 2026-12-26, because other programs do it better or it helped nobody: old or new name -> what to use now.
GONE = {
    ("read bytes", "read bits", "read dump", "binary"): ("用 xxd 看位元組，用 readelf 或 objdump 看執行檔", "use xxd for bytes, readelf or objdump for programs"),
    ("start handoff", "start record-check", "start record-handoff", "start record", "task checkpoint", "task check", "task handoff", "task record"): ("用 agf start step --done 做了什麼 --why 為什麼 --next 下一步", "use agf start step --done WHAT --why WHY --next NEXT"),
    ("read lines", "context extract"): ("用 AI 工具自己的讀檔，或 sed -n '10,40p' 檔案；PDF 和要附行號時用 agf read text --start-line", "read it with the AI tool itself or sed -n '10,40p' FILE; for PDFs, or to quote lines, agf read text --start-line"),
    ("read search", "context search"): ("用 AI 工具自己的搜尋，或 rg", "search with the AI tool itself, or with rg"),
    ("make diagram validate", "make diagram render", "diagram validate", "diagram render"): ("用 mermaid-cli：mmdc -i 圖.mmd -o 圖.svg，畫不出來就會說哪一行錯", "use mermaid-cli: mmdc -i x.mmd -o x.svg; it names the line that is wrong"),
    ("make diagram transitions", "make diagram trace", "diagram transitions", "diagram trace"): ("紀錄檔用 trace-cmd、KernelShark 或 GDB 自己的工具看", "read such logs with trace-cmd, KernelShark or GDB itself"),
    ("make diagram", "make diagram create", "diagram create", "diagram"): ("AI 直接照 templates/diagrams 的樣板寫 Mermaid，再用 mmdc 畫出來", "write Mermaid from a sample in templates/diagrams and draw it with mmdc"),
    ("make natural vote", "make natural tally", "natural vote", "natural tally"): ("盲選投票拿掉了：猜不出使用者的喜好，直接問他", "the blind vote is gone: it did not foretell what the user likes, so ask them"),
    ("check bug", "bug"): ("照 docs/debugging.md 的四步做，用 agf check run 重跑出錯的命令，紀錄就會留下", "follow the four steps in docs/debugging.md, and run the failing command again with agf check run, which keeps the record"),
}


def gone(argv: list[str], tongue: str) -> str | None:
    """What to use instead of a command that was taken out; None for every other one."""
    typed = " ".join(argv[:3]) + " "
    for names, (zh, en) in GONE.items():
        if name := next((name for name in names if typed.startswith(name + " ")), None):
            return f"`agf {name}` 已經拿掉了：{zh}。\n" if tongue == "zh" else f"`agf {name}` was taken out: {en}.\n"
    return None


# An old first word alone, as in "`agf source` reads a PDF", and where its commands are now.
FAMILIES = {"project": "install", "module": "install module", "integration": "install template", "profile": "install profile", "task": "start", "lessons": "start lesson",
            "traces": "check traces", "backup": "safe backups", "gate": "safe scan", "source": "read", "page": "make page",
            "draft": "make text", "natural": "make natural", "film": "make film"}


def rename(text: str) -> str:
    """Old names in a sentence or a document become the new ones."""
    names = [(" ".join(old), row[0]) for old, row in BY_OLD.items() if " ".join(old) != row[0]]
    for old, new in [*sorted(names, key=lambda pair: -len(pair[0])), *FAMILIES.items()]:
        text = re.sub(rf"((?:(?<![\w/.-])agf|agf\.py)[\"']?[ \t]+){re.escape(old)}(?![\w-])", rf"\g<1>{new}", text)
    return text


def _texts() -> dict:
    return json.loads(HELP.read_text(encoding="utf-8"))


def _describe(leaf: argparse.ArgumentParser, row: tuple, tongue: str) -> None:
    """Names, one sentence, and a help text for every option in the wanted language."""
    name, _, chinese, english = row
    texts = _texts()
    leaf.prog = f"agf {name}"
    leaf.description = chinese if tongue == "zh" else english
    for group in leaf._action_groups:
        group.title = WORD[tongue].get(group.title, group.title)
    for action in leaf._actions:
        key = action.option_strings[-1] if action.option_strings else action.dest
        if isinstance(action, argparse._SubParsersAction):
            action.help = argparse.SUPPRESS
            leaf._positionals._group_actions = [item for item in leaf._positionals._group_actions if item is not action]
            action.metavar = ""
            continue
        if action.dest == "help":
            action.help = WORD[tongue].get(action.help, action.help)
            continue
        if not action.help:
            pair = texts["options"].get(f"{name}:{key}") or texts["options"].get(key)
            action.help = pair[tongue == "zh"].replace("%", "%%") if pair else None
        elif tongue == "zh" and action.help in texts["zh"]:
            action.help = texts["zh"][action.help].replace("%", "%%")


PLACE = ("--root", "--target", "--repo", "--cwd")


def leaf(root: argparse.ArgumentParser, row: tuple, tongue: str | None = None) -> argparse.ArgumentParser:
    """The parser of one command, described under its new name."""
    found = root
    for word in row[1].split():
        found = next(action for action in found._actions if isinstance(action, argparse._SubParsersAction)).choices[word]
    # Claude Haiku wrote --root for every command and was refused 4 times in 10 (2026-12-25): which project is meant can be
    # said with any of the four words, wherever a command has one of them. The guard reads the same four.
    known = found._option_string_actions
    place = next((known[word] for word in PLACE if word in known), None)
    for word in PLACE if place else ():
        known.setdefault(word, place)
    _describe(found, row, tongue or language())
    return found


def overview(tongue: str) -> str:
    chinese = tongue == "zh"
    rows = ["AGF：8 個命令。看其中一個：agf 命令 --help" if chinese else "AGF: 8 commands. More about one: agf COMMAND --help", ""]
    for name, (zh, en, example) in GROUPS.items():
        rows += [f"  {name:<8} {zh if chinese else en}", f"           {'例' if chinese else 'e.g.'} {example}"]
    rows += ["", "結果：終端機是短文字；接到別的程式，或加 --json，是 JSON。" if chinese else "Results: short text at a terminal; JSON in a pipe or with --json.",
             "退出碼：0 完成，1 檢查發現問題，2 用法或操作錯誤，3 缺少工具，5 被政策擋下。" if chinese else
             "Exit codes: 0 done, 1 a check found problems, 2 wrong use or a failed operation, 3 a tool is missing, 5 refused by policy."]
    return "\n".join(rows) + "\n"


def group_help(group: str, tongue: str) -> str:
    """Every command that begins with these words: `safe`, or `make natural`."""
    chinese = tongue == "zh"
    zh, en, example = GROUPS[group.split()[0]]
    rows = [f"agf {group}: {zh if chinese else en}", f"{'例' if chinese else 'e.g.'} {example}", ""] if group in GROUPS else []
    below = [row for row in TABLE if f"{row[0]} ".startswith(f"{group} ")]
    wide = max(len(row[0]) for row in below)
    rows += [f"  agf {row[0]:<{wide}}  {row[2] if chinese else row[3]}" for row in below]
    rows += ["", "選項：在上面任何一行後面加 --help。" if chinese else "Options: add --help to any line above."]
    return "\n".join(rows) + "\n"


OWN = ("check framework", "check package")  # for work on AGF itself; no project needs them


# Names that do not say by themselves what they do; `agf GROUP` explains the others.
UNCLEAR = {"exact", "tidy", "pack", "unpack", "names", "quotes", "give-back", "fresh", "bug"}


def note(ask: bool = True) -> str:
    """The list for .agf/managed/agf-cli.md, which every AI tool reads before it runs agf: enough to choose without --help.
    Without `ask` when the project sends nothing to other vendors."""
    rows = []
    for group, (zh, _, example) in GROUPS.items():
        if group == "ask" and not ask:
            continue
        # The free model that read only the bare names took `check package` for a check of the project's packages (2026-12-25).
        below = {}
        for row in TABLE:
            words = row[0].split()
            if words[0] == group and len(words) > 1 and row[0] not in OWN:
                short = re.split("[，：；（]", row[2])[0] if len(words) == 2 and words[1] in UNCLEAR else ""
                below[words[1]] = below.get(words[1]) or short
        below = [f"{word}（{short}）" if short else word for word, short in below.items()]
        rows.append(f"- `agf {group}`：{zh}。例：`{example}`" + (f"。底下還有 {'、'.join(below)}" if below else ""))
    return "\n".join([f"## {len(rows)} 個命令", "", "`agf` 代表上面那個路徑。拿不準時不用猜：`agf safe` 列出底下的每一個是做什麼的，`agf safe push --help` 列出選項。"
                      "會改東西的命令先預覽，加 `--apply` 才做。專案一律用 `--root 資料夾` 指定，不寫就是目前的資料夾。", "", *rows, "",
                      "結果是 JSON：先看 `status`、`summary`、`next_steps`。退出碼：0 完成、1 檢查發現問題、2 用法錯誤、3 缺工具（不算通過）、5 被擋下（不要換方法繞過，告訴使用者）。"]) + "\n"


def moved(row: tuple, rest: list[str], tongue: str) -> str:
    """An old name: nothing ran, and this is the same line under the name of today."""
    line = " ".join(["agf", row[0], *map(shlex.quote, rest)])
    return f"`agf {row[1]}` 改名了，什麼都沒有執行。現在是：\n  {line}\n" if tongue == "zh" else f"`agf {row[1]}` has a new name; nothing ran. Now it is:\n  {line}\n"


def unknown(argv: list[str], tongue: str) -> str:
    """What to say when no command has this name: the nearest ones, so that a model can go on without reading a document."""
    typed = " ".join(word for word in argv[:3] if not word.startswith("-"))
    first = argv[0] if argv else ""
    family = [row[0] for row in TABLE if first and (row[1].split()[0] == first or first in GROUPS and row[0].split()[0] == first)]
    near = difflib.get_close_matches(typed, [*map(" ".join, BY_NEW), *map(" ".join, BY_OLD)], n=3, cutoff=0.5)
    near = [BY_OLD[tuple(name.split())][0] if tuple(name.split()) in BY_OLD else name for name in near]
    holds = [row[0] for row in TABLE if typed and typed.split()[-1] in row[0].split() + row[1].split()]
    names = list(dict.fromkeys([*holds, *near, *family]))[:7]
    say = f"沒有 `agf {typed}` 這個命令。" if tongue == "zh" else f"There is no command `agf {typed}`."
    rows = [f"  agf {name}  {BY_NEW[tuple(name.split())][2 if tongue == 'zh' else 3]}" for name in names]
    return "\n".join([say, *(["最接近的：" if tongue == "zh" else "The nearest:"] + rows if rows else []), "agf --help"]) + "\n"


# --- the generated part of docs/cli.md, docs/cli/<group>.md and their English twins ------------------------------------------

START, END = "<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->", "<!-- agf commands: end -->"
FOLDERS = {"zh": "docs", "en": "docs/en"}


def _cell(text: str) -> str:
    return text.replace("%%", "%").replace("|", "\\|")


def _usage(parser: argparse.ArgumentParser) -> tuple[str, list[tuple[str, str]]]:
    """The words after the name, and (option, help) for each option."""
    words, rows = [], []
    for action in parser._actions:
        if action.dest in ("help", "operation") or action.help == argparse.SUPPRESS:
            continue
        values = "{" + ",".join(map(str, action.choices)) + "}" if action.choices else (action.metavar or action.dest.upper())
        if action.option_strings:
            takes = action.nargs != 0
            name = ", ".join(action.option_strings) + (f" {values}" if takes else "")
            if action.required:
                words.append(f"{action.option_strings[-1]} {values}")
        else:
            name = values if action.nargs != argparse.REMAINDER else "-- COMMAND"
            words.append(f"[{name}]" if action.nargs in ("?", "*") else f"{name} ..." if action.nargs == "+" else name)
        rows.append((name, action.help or ""))
    return " ".join(sorted(words, key=lambda word: word.startswith("-- "))), rows


def generated(page: str, tongue: str) -> str:
    """The generated part of one page: the overview (cli) or one group."""
    chinese = tongue == "zh"
    if page == "cli":
        head = "| 命令 | 什麼時候用 | 例子 |" if chinese else "| Command | When | Example |"
        rows = [head, "|---|---|---|"] + [f"| [`agf {name}`](cli/{name}.md) | {zh if chinese else en} | `{example}` |" for name, (zh, en, example) in GROUPS.items()]
        return "\n".join([START, "", *rows, "", END])
    from . import cli
    root, out, shown = cli.parser(), [START, "", "## 命令和選項" if chinese else "## Commands and options"], {}
    for row in TABLE:
        if row[0].split()[0] != page:
            continue
        words, options = _usage(leaf(root, row, tongue))
        out += ["", f"### `agf {row[0]}`", "", row[2] if chinese else row[3], "", f"`agf {row[0]}{' ' + words if words else ''}`"]
        same = shown.setdefault(tuple(options), row[0])
        if len(options) > 3 and same != row[0]:
            out += ["", f"選項和 `agf {same}` 相同。" if chinese else f"The options are those of `agf {same}`."]
        elif options:
            out += ["", "| 選項 | 說明 |" if chinese else "| Option | What it does |", "|---|---|"] + [f"| `{_cell(name)}` | {_cell(text)} |" for name, text in options]
    return "\n".join([*out, "", END])


def documents(root: Path) -> dict[Path, str]:
    """Every page with its generated part up to date; a page without the two marks is left out."""
    found = {}
    for tongue, folder in FOLDERS.items():
        for page in ("cli", *GROUPS):
            file = root / folder / ("cli.md" if page == "cli" else f"cli/{page}.md")
            text = file.read_text(encoding="utf-8") if file.is_file() else ""
            if START in text and END in text:
                found[file] = text[:text.index(START)] + generated(page, tongue) + text[text.index(END) + len(END):]
    return found


def stale(root: Path) -> list[str]:
    """For agf check package: pages whose generated part no longer matches the commands."""
    pages = documents(root)
    wanted = [root / folder / name for folder in FOLDERS.values() for name in ("cli.md", *(f"cli/{group}.md" for group in GROUPS))]
    problems = [f"{file.relative_to(root).as_posix()}: missing, or without the marks of the generated part" for file in wanted if file not in pages]
    return problems + [f"{file.relative_to(root).as_posix()}: the commands changed; run `python -m agf.commands`" for file, text in pages.items()
                       if text != file.read_text(encoding="utf-8")]


if __name__ == "__main__":
    for file, text in documents(Path(__file__).resolve().parents[1]).items():
        if text != file.read_text(encoding="utf-8"):
            file.write_text(text, encoding="utf-8", newline="\n")
            print(file)
