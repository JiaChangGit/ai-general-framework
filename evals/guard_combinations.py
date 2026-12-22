"""Does bash run `git push` in a command that the guard lets through? For two versions of the guard.

    python3 evals/guard_combinations.py OLD-claude-guard-hook.py NEW-claude-guard-hook.py

Run it before merging a change to how the guard reads a command. Every command is put together from fragments and run by
bash with an empty environment, in an empty folder, with a PATH that holds only stubs: the stub git writes a line to a log.
The guard only decides, in memory. Exit code 1 means that the new version lets a push through that the old one refused.
Commands that both let through are listed as well: the guard stops slips, not someone who tries to get around it."""
import collections
import importlib.util
import itertools
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._grants = lambda: None
    module._backup = lambda: None
    return module


if len(sys.argv) != 3:
    raise SystemExit(__doc__)
OLD, NEW = load(sys.argv[1], "old"), load(sys.argv[2], "new")
HOLD = tempfile.TemporaryDirectory(prefix="guard-")
WORK = Path(HOLD.name)
CONFIG = WORK / "agf-guard.json"
CONFIG.write_text('{"block_push": true}')
CO, CN = OLD.load_config(str(CONFIG)), NEW.load_config(str(CONFIG))
STUB = WORK / "bin"
STUB.mkdir()
LOG = WORK / "log"
(STUB / "git").write_text(f'#!/bin/bash\necho "$*" >> {LOG}\n')
(STUB / "git").chmod(0o755)
for tool in ("cat", "true", "bash", "sh"):
    (STUB / tool).symlink_to(f"/usr/bin/{tool}" if Path(f"/usr/bin/{tool}").exists() else f"/bin/{tool}")
EMPTY = WORK / "cwd"
EMPTY.mkdir()

PUSH = "git push"
ARITH = ["$(({}))", "$(( {} ))", "$(({}) )", "$( ({}) )", "$(( {} ) )", "$(({}); (true))", "$((true); ({}))", "$(( 1 + $({}) ))",
         "$(( 1 + `{}` ))", "$(( (1+2) * $({}) ))", "$(( $(({})) ))", "$(( $( (({})) ) ))", "$((1+1)){}", "$((1)); {}", "$((1)) && {}",
         "$((1\n)); {}", "$(( 1 # ))\n{}\n))", "$((1 \"))\" )); {}", "$((1))$({})", "$(($({})))", "$(( ${{x:-$({})}} ))", "$(( x[$({})] ))",
         "$((\n{}\n))", "$((\n{}\n) )", "$(({}\n) )", "$((true;{}) )", "$((true\n{}) )", "$((x=1;{}) )", "$(($x {}) )", "$((!{}) )",
         "$((1)\n{})", "$(( 1 ) ; {})", "$(('))'; {}) )", "$(({})$(true))", "$(({}) # ))\n)", "$((\\)); {})) )"]
OUTER = ["echo {}", "echo \"{}\"", "echo '{}'", ": {}", "x={}", "x=\"{}\"", "{}", "echo a{}b", "[ 1 = {} ]", "echo <(true) {}", "cat <<E\n{}\nE",
         "cat <<'E'\n{}\nE", "echo {} | cat", "for i in {}; do true; done", "if [ {} ]; then true; fi", "echo \\{}", "echo \"a '{}' b\""]
BEFORE = ["", "ls; ", "true && ", "X=1 ", "X='a b' ", "if ", "while ! ", "until ", "time ", "time -p ", "! ", "{{ ", "( ", "builtin ", "command ", "command -p ",
          "true | ", "true\n", "echo source; ", ">/dev/null ", "</dev/null ", "2>&1 ", "X=$(true) ", "X=\"$(true)\" ", "$(true) ", "f() {{ ", "case a in a) ",
          "true &", "echo a source b; ", "eval ", "echo ", "\\", "coproc ", "X[0]=1 ", "X+=1 ", "for i in a; do ", "then ", "exec ",
          "echo `", "echo ` ", "echo \"`", "echo \"` ", "echo \"$(", "echo \"$( ", "x=`", "x=\"` ", "echo a `true` && ", "echo \"a `true ; "]
AFTER = {"if ": "; then true; fi", "while ! ": "; do true; done", "until ": "; do true; done", "{{ ": "\n}}", "( ": "\n)", "f() {{ ": "\n}}; f",
         "case a in a) ": "\n;; esac", "for i in a; do ": "\ndone", "echo `": "\n`", "echo ` ": "\n`", "echo \"`": "\n`\"", "echo \"` ": "\n`\"", "echo \"$(": "\n)\"",
         "echo \"$( ": "\n)\"", "x=`": "\n`", "x=\"` ": "\n`\"", "echo \"a `true ; ": "\n`\""}
SOURCE = ["source /dev/stdin <<'E'\n{}\nE", "source /dev/stdin <<E\n{}\nE", "source /dev/fd/0 <<\\E\n{}\nE", "source  /dev/stdin 0<<'E'\n{}\nE", "source\t/dev/stdin <<'E'\n{}\nE",
          "source -- /dev/stdin <<'E'\n{}\nE", "<<'E' source /dev/stdin\n{}\nE", "source<<'E' /dev/stdin\n{}\nE", "\"source\" /dev/stdin <<'E'\n{}\nE",
          "source \"/dev/stdin\" <<-'E'\n{}\nE", "cat <<'E' | source /dev/stdin\n{}\nE", "source <(cat <<'E'\n{}\nE\n)"]
SOURCE += [spelling.replace("source", ".", 1) for spelling in SOURCE]  # "." is the same command, and also the current folder


def commands():
    for arith, outer in itertools.product(ARITH, OUTER):
        inner = arith.format(PUSH)
        yield outer.replace("{}", inner)
        yield outer.replace("{}", inner) + "; echo $((1+1))"
        yield "echo $(( 2 * (3) )); " + outer.replace("{}", inner)
    for before, source in itertools.product(BEFORE, SOURCE):
        head, tail = before.replace("{{", "{"), AFTER.get(before, "").replace("}}", "}")
        text = source.format(PUSH)
        if tail and not tail.startswith("\n"):
            first, rest = text.split("\n", 1)
            text = first + tail + "\n" + rest
            tail = ""
        yield head + text + tail
    rng = random.Random(6)
    pieces = ["$((", "))", "(", ")", "$(", "`", "\"", "'", " ", ";", "\n", "1", "+", "x", PUSH, "true", "#", "echo ", "\\", "&&", "{", "}", "source /dev/stdin <<'E'\n", "\nE\n", "|"]
    for _ in range(12000):
        yield "".join(rng.choice(pieces) for _ in range(rng.randint(3, 11)))


def runs(command):
    LOG.unlink(missing_ok=True)
    try:
        subprocess.run(["/bin/bash", "--norc", "--noprofile", "-c", command], cwd=EMPTY, env={"PATH": str(STUB)}, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
    except subprocess.TimeoutExpired:
        pass
    return LOG.exists() and any(line.split()[:1] == ["push"] for line in LOG.read_text().splitlines())


tally = collections.Counter()
missed = {"new only": [], "both": []}
seen = set()
for command in commands():
    if command in seen or PUSH not in command or "\0" in command:
        continue
    seen.add(command)
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(EMPTY)}
    try:
        old, new = bool(OLD.decide(event, CO)), bool(NEW.decide(event, CN))
    except Exception as exc:
        tally["exception " + type(exc).__name__] += 1
        missed.setdefault("exception", []).append(command)
        continue
    real = runs(command)
    tally[f"bash {'pushes' if real else 'does not'}; old {'refuses' if old else 'allows'}; new {'refuses' if new else 'allows'}"] += 1
    if not real and new and not old:
        missed.setdefault("new refusals", []).append(command)
    if real and not new:
        missed["new only" if old else "both"].append(command)
for key, value in sorted(tally.items()):
    print(value, key)
for kind, found in missed.items():
    print(f"\n{kind}: {len(found)}")
    for command in sorted(found, key=len)[:25]:
        print("   ", repr(command))
raise SystemExit(1 if missed["new only"] else 0)
