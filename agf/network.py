"""agf network: which commands of the framework contact another computer, whom, and what they send.

The list is written by hand, because a program cannot say why something is sent. tests/test_network.py keeps it true: every
command has to be here or in OFFLINE, every place in the code that starts a program or loads a network library has to be
classified, and the common commands run once with the network taken away. A new connection that nobody wrote down fails there.
"""

from __future__ import annotations

USES = (
    {"command": "ask", "contacts": "the model you allowed: the gateway on this computer (which passes it on), or Anthropic or OpenAI through their own command-line tool; "
                                   "GitHub, to see whether the repository is public",
     "sends": "your question and the files you named, after a check for keys, e-mail addresses, phone and card numbers; to GitHub only the name of the repository",
     "off": "a project set to commercial sends no project data; without a gateway and a signed-in tool nothing can be sent"},
    {"command": "review", "contacts": "OpenAI, through the Codex command-line tool", "off": "do not run it; no other command starts a review",
     "sends": "what the reviewing model reads in a copy of the commits you chose: no older history, no authors, no ignored or uncommitted files"},
    {"command": "page review", "contacts": "OpenAI, through the Codex command-line tool", "off": "it refuses to start without --sources-may-be-sent",
     "sends": "the pages and the sources you named"},
    {"command": "gate scan", "contacts": "the registries of the scanner images (only with --pull); Trivy's list of known weaknesses; Semgrep's rules", "off": "--tool gitleaks and --tool zizmor work without a network",
     "sends": "requests for these downloads; the scanned files are mounted read-only, and Trivy and Semgrep run with the network on, because they fetch their lists themselves"},
    {"command": "module vet", "contacts": "the same as gate scan", "sends": "the same as gate scan", "off": "do not vet third-party modules; the framework's own need no scan"},
    {"command": "fresh", "contacts": "whatever the README's or the workflow's commands contact, from inside a container; the registry of the image (only with --pull)", "off": "--list shows the commands and runs nothing",
     "sends": "what those commands send; the project is copied into the container"},
    {"command": "film check", "contacts": "the sources named in film.json, only with --open-sources", "sends": "an ordinary request for each page, nothing about the project",
     "off": "without --open-sources it reads only this computer"},
    {"command": "page site", "contacts": "the site whose address you give, no other", "sends": "an ordinary request for each page of that site", "off": "give it the folder of the built site instead"},
    {"command": "safe-remote", "contacts": "the address in your push grant, for example GitHub", "sends": "the commits, the pull request or the release you asked for, after a scan for secrets",
     "off": "without a push grant it stops; without --apply it only shows what it would do"},
    {"command": "run", "contacts": "whatever the command you give contacts", "sends": "what that command sends", "off": "AGF adds nothing of its own"},
    {"command": "check", "contacts": "whatever the checks in your project's settings contact", "sends": "what those checks send", "off": "AGF adds nothing of its own"},
    {"command": "limits run", "contacts": "whatever the command you give contacts", "sends": "what that command sends", "off": "AGF adds nothing of its own"},
    {"command": "safe-git", "contacts": "nothing, unless the git command you give does", "sends": "what that git command sends", "off": "AGF adds nothing of its own"},
    {"command": "python -m agf.ecosystem refresh, candidate", "contacts": "GitHub (through gh) and api.securityscorecards.dev", "sends": "the names of the open-source projects in the list",
     "off": "only for whoever maintains the framework; due works without a network, --news asks GitHub"},
)
OFFLINE = ("doctor", "project", "module", "gate", "health", "overview", "limits", "network", "profile", "integration", "context", "task", "safe-delete", "backup",
           "lessons", "diagram", "page", "source", "draft", "natural", "film", "binary", "traces", "audit")


def _view(value: dict) -> str:
    lines = ["AGF sends no usage statistics and looks for no updates. These commands contact another computer:", ""]
    for use in value["uses"]:
        lines += [f"agf {use['command']}" if not use["command"].startswith("python") else use["command"], f"  contacts: {use['contacts']}", f"  sends:    {use['sends']}", f"  without:  {use['off']}", ""]
    return "\n".join([*lines, f"Everything else works without a network: {', '.join(value['offline'])}.", "The guard hook reads the command and answers; it contacts nobody."]) + "\n"


def listing(args=None) -> dict:
    return {"status": "LISTED", "summary": f"{len(USES)} commands can contact another computer, and only when you run them; no usage statistics, no search for updates",
            "uses": [dict(use) for use in USES], "offline": list(OFFLINE)}


def register(subparsers) -> None:
    item = subparsers.add_parser("network", help="Which commands contact another computer, whom, and what they send")
    item.set_defaults(func=listing, terminal_view=_view)
