"""The two standards of a project, loose and strict: who may see its unpublished files, which sites may be reached, and what is asked
about licences.

Loose is the default. Strict is chosen for each project, and what it means is chosen with it (the user, 2026-12-27): some projects may be
shown only to models on the company's own computers. The choice stands in .agf/manifest.json. The rules tell the AI; the guard
(templates/claude-guard-hook.py) holds it for every tool; Claude Code and Codex get their own settings for it as well.
An AI may go from loose to strict; back, or from one strict to another, only the user goes: the guard sees to that.
"""

from __future__ import annotations

from pathlib import Path
import json
import re
from urllib.parse import urlsplit

from .commands import say
from .common import AgfError, json_text, user_folder

NAMES = ("loose", "strict")
READERS = {"claude": ("Claude", "Claude"), "codex": ("Codex", "Codex"), "gemini": ("Antigravity（Gemini）", "Antigravity (Gemini)"),
           "local": ("公司自己的模型", "models on the company's own computers")}
WEB = {"all": ("都可以", "every site"), "except": ("除了指定的網站，都可以", "every site but the ones you name"),
       "only": ("只有指定的網站可以", "only the sites you name"), "none": ("都不可以", "no site at all")}
SEARCH = "search"  # stands for searching the web in the list of sites: the words go to the search company
LOCALHOST = {"localhost", "127.0.0.1", "::1"}
LOOSE = {"name": "loose"}
HEAD = "## 這個專案的標準：嚴"
LICENCES = ("加入或使用任何第三方的程式碼、套件、skill、素材、模型或資料集之前，先列出它的授權與商用要注意的義務，"
            "請使用者確認再用。寬鬆授權也要提醒：MIT、BSD、ISC 要保留版權聲明，Apache-2.0 另要保留 NOTICE 並附專利條款；"
            "MPL-2.0 改過的那些檔要公開原始碼；GPL 會要求整個發佈的產品公開原始碼，LGPL 只在連結方式不對時，"
            "AGPL 連提供網路服務都算；CC0 不授予專利權；沒有授權或寫著非商用的不能用。"
            "加入或換版本之後、交付之前，執行 `agf check alerts --target .` 查資安消息，有中毒或重大漏洞的版本不能用。")


def site(value: str) -> str:
    """The name of a computer out of whatever was typed: an address, *.example.com, or the plain name."""
    text = value.strip().lower()
    host = urlsplit(text if "://" in text else f"//{text}").hostname or ""
    host = host.removeprefix("*.").strip(".")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?|[0-9a-f:]+", host):
        raise AgfError(say(f"看不懂這個網站：{value}。寫成 docs.kernel.org 這樣就好。", f"Not the name of a site: {value}. Write it like docs.kernel.org."))
    return host


def make(name: str | None, readers=None, web: str | None = None, sites=None, model_hosts=None, old: dict | None = None) -> dict | None:
    """The standard that these choices make; None when nothing was said. What is left out of a strict one stays as it is now."""
    said = readers or web or sites or model_hosts
    if name is None and not said:
        return None
    if name == "loose":
        if said:
            raise AgfError(say("「鬆」沒有這些選項；--readers、--web、--site、--model-host 只給「嚴」用。", "Loose has no such options; --readers, --web, --site and --model-host belong to strict."))
        return dict(LOOSE)
    before = old if (old or {}).get("name") == "strict" else {}
    if name is None and not before:
        raise AgfError(say("這幾個選項要和 --standard strict 一起用。", "These options go with --standard strict."))
    readers = sorted(set(readers or before.get("readers") or []), key=list(READERS).index)
    mode = web or (before.get("web") or {}).get("mode")
    if not readers or not mode:
        raise AgfError(say("「嚴」要先選兩件事：誰可以看沒公開的檔（--readers claude、codex、gemini 或 local，可以重複），可以上哪些網站（--web all、except、only 或 none）。",
                           "Strict needs two choices: who may see unpublished files (--readers claude, codex, gemini or local, repeatable), and which sites may be reached (--web all, except, only or none)."))
    names = sorted({item if item == SEARCH else site(item) for item in sites}) if sites else (before.get("web") or {}).get("sites", []) if mode in ("only", "except") and web in (None, (before.get("web") or {}).get("mode")) else []
    if mode in ("only", "except") and not names:
        raise AgfError(say(f"「{WEB[mode][0]}」要說是哪些網站：--site docs.kernel.org（可以重複；搜尋寫 --site search）。", f"Name the sites for \"{WEB[mode][1]}\": --site docs.kernel.org (repeatable; --site search stands for searching the web)."))
    if mode in ("all", "none") and sites:
        raise AgfError(say(f"「{WEB[mode][0]}」不用列網站。要列就用 --web only 或 --web except。", f"\"{WEB[mode][1]}\" takes no list of sites. Use --web only or --web except."))
    own = sorted({site(item) for item in model_hosts or before.get("model_hosts") or []}) if "local" in readers else []
    if model_hosts and "local" not in readers:
        raise AgfError(say("--model-host 是公司自己的模型所在的電腦，要和 --readers local 一起用。", "--model-host names the computer of the company's own model; it goes with --readers local."))
    if "local" in readers and not own:
        raise AgfError(say("公司自己的模型在哪一台？加 --model-host 名稱或位址，例如 --model-host llm.example.com。在這台電腦上就寫 localhost。",
                           "Where does the company's own model run? Add --model-host with its name or address, such as --model-host llm.example.com, or localhost for this computer."))
    return {"name": "strict", "readers": readers, "web": {"mode": mode, "sites": names}, **({"model_hosts": own} if own else {})}


def written_down() -> Path:
    return user_folder("XDG_STATE_HOME", ".local", "state") / "agf" / "strict.json"


def remember(root: Path, standard: dict | None) -> None:
    """Write down which projects of this computer are strict. The guard needs it for commands that read a whole tree from above: it cannot
    look through every folder each time. A project that is missing here is still held where a path names it."""
    file, here = written_down(), str(root.resolve())
    try:
        listed = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        listed = []
    listed = [item for item in listed if isinstance(item, str)] if isinstance(listed, list) else []
    new = sorted({*(item for item in listed if item != here and (Path(item) / ".agf/manifest.json").is_file()), *([here] if strict(standard) else [])})
    if new != listed:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json_text(new), encoding="utf-8")


def main_tree(folder: Path) -> Path | None:
    """The main folder of a Git worktree: Git copies no .agf into the worktree, but it is the same project."""
    try:
        text = (folder / ".git").read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return None
    place = Path(folder, text.removeprefix("gitdir:").strip())
    return place.parents[2] if place.parent.name == "worktrees" and place.parents[1].name == ".git" else None


def of(root: Path) -> dict:
    """The standard of the project that holds this folder; of several around one another, the strict one."""
    places = [place for folder in (root, *root.parents) for place in (folder, main_tree(folder)) if place]
    for folder in places:
        try:
            found = json.loads((folder / ".agf/manifest.json").read_text(encoding="utf-8")).get("standard")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, ValueError, AttributeError) as error:
            raise AgfError(say(f"讀不了 {folder / '.agf/manifest.json'}（{type(error).__name__}），不知道這個專案是鬆還是嚴。", f"Cannot read {folder / '.agf/manifest.json'} ({type(error).__name__}), so nothing tells whether this project is loose or strict.")) from error
        if isinstance(found, dict) and found.get("name") == "strict":
            return found
    return dict(LOOSE)


def strict(standard: dict | None) -> bool:
    return (standard or {}).get("name") == "strict"


def data_mode(standard: dict) -> str:
    """What agf ask may send with this standard. Its free models are sites too, and its last resort is Claude."""
    if not strict(standard):
        return "personal"
    return "commercial" if standard["web"]["mode"] in ("all", "except") and "claude" in standard["readers"] else "off"


def allows(standard: dict, address: str) -> bool:
    """May this project's work reach this address?"""
    if not strict(standard):
        return True
    host, web = (urlsplit(address).hostname or "").lower(), standard["web"]
    if host in LOCALHOST or host in standard.get("model_hosts", []) or web["mode"] == "all":
        return True
    listed = any(host == name or host.endswith("." + name) for name in web["sites"])
    return listed if web["mode"] == "only" else web["mode"] == "except" and not listed


def _names(standard: dict, language: int) -> str:
    return ("、", ", ")[language].join(READERS[name][language] for name in standard["readers"])


def _sites(standard: dict, language: int) -> str:
    web = standard["web"]
    names = ("、", ", ")[language].join((("搜尋", "searching the web")[language] if name == SEARCH else name) for name in web["sites"])
    return {"all": ("都可以", "every site"), "none": ("都不可以", "no site at all"), "only": (f"只有 {names}", f"only {names}"), "except": (f"除了 {names}，都可以", f"every site but {names}")}[web["mode"]][language]


def rows(standard: dict | None) -> list[tuple[str, str]]:
    """What this standard means, one line for each matter."""
    language = say(0, 1)
    if not strict(standard):
        values = (("可以送給量過的免費模型幫忙", "都可以", "AGF 自己檢查，有問題才問你", "可以寫進筆記"), ("may go to the free models that were measured", "every site", "AGF checks it and asks only when something is wrong", "may go into notes"))
    else:
        values = ((f"只有 {_names(standard, 0)} 可以看", _sites(standard, 0), "先列出授權，等你確認；GPL 這類另外說明影響和替代品", "不抄進筆記，只寫章節和自己的話"),
                  (f"only {_names(standard, 1)} may see them", _sites(standard, 1), "the licence is listed first and waits for your yes; for the GPL and its like also what it would mean, and what else could be used", "never copied into notes: only the section and own words"))
    heads = (("還沒公開的檔", "上網", "別人的程式和素材", "規格書原文", "密碼、金鑰、個資"), ("Unpublished files", "The web", "Other people's code and material", "The text of a specification", "Passwords, keys, personal data"))
    return list(zip(heads[language], (*values[language], (("一律不送", "never sent")[language]))))


def title(standard: dict | None) -> str:
    return say("嚴", "strict") if strict(standard) else say("鬆", "loose")


def table(new: dict, old: dict | None = None) -> list[str]:
    """The matters of a standard; with `old`, only what becomes different."""
    if old is None:
        return [f"  {head}{say('：', ': ')}{value}" for head, value in rows(new)]
    return [f"  {head}{say('：', ': ')}{was} → {value}" for (head, value), (_, was) in zip(rows(new), rows(old)) if value != was]


def rules(standard: dict) -> str:
    """The paragraph for the project's rules. The guard refuses what these words ask for; the words say why, and what no hook can see."""
    if not strict(standard):
        return ""
    search = standard["web"]["mode"] in ("all", "except") and SEARCH not in standard["web"]["sites"] or standard["web"]["mode"] == "only" and SEARCH in standard["web"]["sites"]
    return (f"{HEAD}\n\n這是使用者決定的；AI 不改它，也不繞過它。守衛擋下來的事，做完其他的再告訴使用者。\n\n"
            f"- 還沒公開的檔只有 {_names(standard, 0)} 可以看：不貼進別的 AI、網站、公開的 issue 或貼文，也不交給別的模型。\n"
            f"- 可以上的網站：{_sites(standard, 0)}。" + ("搜尋只用一般的技術名詞，不寫專案名稱、程式碼、規格原文和錯誤訊息裡的私人內容。" if search else "查不到資料時直接說，請使用者提供。") + "守衛看不到程式自己連出去的網路，所以也不寫會連到其他網站的程式來繞過。\n"
            "- 規格書的原文不抄進筆記和註解，只寫章節編號和自己的話。\n"
            f"- {LICENCES}是 GPL、LGPL、AGPL 這類的，再說明用了會怎樣、有什麼可以替代，等使用者決定。\n")


def claude_settings(standard: dict | None) -> dict:
    """Claude Code's own rules for the same thing. It has no "only these sites": there the guard is alone."""
    if not strict(standard) or standard["web"]["mode"] not in ("none", "except"):
        return {}
    if standard["web"]["mode"] == "none":
        return {"permissions": {"deny": ["WebFetch(domain:*)", "WebSearch"]}}
    return {"permissions": {"deny": [rule for name in standard["web"]["sites"] for rule in (["WebSearch"] if name == SEARCH else [f"WebFetch(domain:{name})", f"WebFetch(domain:*.{name})"])]}}


def codex_settings(standard: dict | None) -> str | None:
    """Codex searches the web on OpenAI's side, where no hook sees it, so its own setting has to say it (read on 2026-12-27)."""
    if not strict(standard) or standard["web"]["mode"] == "all":
        return None
    mode, sites = standard["web"]["mode"], standard["web"]["sites"]
    off = mode == "none" or mode == "only" and SEARCH not in sites or mode == "except" and SEARCH in sites
    return "# agf: this project is strict (.agf/manifest.json). Codex reads this file once the project is trusted.\n" + \
        ('web_search = "disabled"\n' if off else 'web_search = "cached"  # OpenAI\'s own index; no other site is reached\n')


def ask(answer) -> dict:
    """Ask at a terminal. `answer` reads one line. Enter means loose; a strict one is asked until it is complete."""
    print(say("\n這個專案要「鬆」還是「嚴」？以後隨時可以換。", "\nLoose or strict for this project? You can change it at any time."))
    print(say("  1 鬆：沒公開的檔可以送給免費模型幫忙，網站都能上。個人專案適合。", "  1 loose: free models may help with unpublished files, and every site may be reached. Fits personal projects."))
    print(say("  2 嚴：只有你選的 AI 看得到，網站由你決定，用別人的東西先問你。公司的專案或要賣的產品適合。", "  2 strict: only the AIs you choose see the files, you decide on the sites, and other people's work is asked about first. Fits company projects and products."))
    if answer(say("直接按 Enter 是鬆；要嚴就打 2：", "Enter means loose; type 2 for strict: ")).strip().lower() not in ("2", "嚴", "strict", "s"):
        return dict(LOOSE)
    names, modes = list(READERS), list(WEB)
    print(say("\n誰可以看還沒公開的檔？", "\nWho may see files that are not published?"))
    print("\n".join(f"  {index} {say(*READERS[name])}" for index, name in enumerate(names, 1)))
    readers: list[str] = []
    while not readers:
        readers = [names[int(part) - 1] for part in re.findall(r"\d", answer(say("打號碼，可以選好幾個：", "Type the numbers, several if you like: "))) if 0 < int(part) <= len(names)]
    hosts: list[str] = []
    while "local" in readers and not hosts:
        hosts = _several(answer(say("公司的模型在哪一台電腦？名稱或位址，在這台就打 localhost：", "Which computer does the company's model run on? Its name or address, or localhost: ")))
    print(say("\nAI 可以上哪些網站？", "\nWhich sites may the AI reach?"))
    print("\n".join(f"  {index} {say(*WEB[name])}" for index, name in enumerate(modes, 1)))
    mode = ""
    while not mode:
        picked = re.search(r"[1-4]", answer(say("打號碼：", "Type the number: ")))
        mode = modes[int(picked[0]) - 1] if picked else ""
    sites: list[str] = []
    while mode in ("only", "except") and not sites:
        sites = _several(answer(say("哪些網站？用空格隔開，例如 docs.kernel.org github.com；網路搜尋打 search：", "Which sites? Put spaces between them, such as docs.kernel.org github.com; search stands for searching the web: ")))
    return make("strict", readers, mode, sites or None, hosts or None)


def _several(line: str) -> list[str]:
    try:
        return [item if item == SEARCH else site(item) for item in re.split(r"[\s,、，]+", line.strip()) if item]
    except AgfError as error:
        print(error)
        return []
