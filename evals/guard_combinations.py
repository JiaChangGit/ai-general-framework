"""Does bash run `git push` in a command that the guard lets through? For two versions of the guard.

    python3 evals/guard_combinations.py OLD-claude-guard-hook.py NEW-claude-guard-hook.py
    python3 evals/guard_combinations.py OLD-claude-guard-hook.py NEW-claude-guard-hook.py --quotes [SEED]
    python3 evals/guard_combinations.py OLD-claude-guard-hook.py NEW-claude-guard-hook.py --history [FOLDER]

Add `--part 2/6` at the end of the first two forms to judge every sixth command from the second on: the parts can run side by side.
The second form tries only quotes, comments and substitutions inside each other; another SEED makes other commands. The third form runs nothing: both versions judge the Bash commands of earlier Claude Code sessions on this computer, read from
FOLDER or ~/.claude/projects, and only those judged differently are printed. Nothing leaves the computer, but the output shows
parts of those commands. Grants are left out for both versions; AGF_GUARD_CONFIG is used when it is set.

Run it before merging a change to how the guard reads a command. Every command is put together from fragments and run by
bash with an empty environment, in an empty folder, with a PATH that holds only stubs: the stub git writes a line to a log.
The guard only decides, in memory. Exit code 1 means that the new version lets a push through that the old one refused.
Commands that both let through are listed as well: the guard stops slips, not someone who tries to get around it."""
import collections
import importlib.util
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path


PART, PARTS = 1, 1
if len(sys.argv) > 2 and sys.argv[-2] == "--part":
    PART, PARTS = (int(number) for number in sys.argv.pop().split("/"))
    sys.argv.pop()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._grants = lambda: None
    module._backup = lambda: None
    return module


def earlier_commands(folder):
    """Every Bash command in the transcripts below this folder, once, with the folder it was first run in."""
    found = {}
    for file in sorted(Path(folder).glob("*/*.jsonl")):
        with file.open(encoding="utf-8", errors="replace") as rows:
            for row in rows:
                if '"Bash"' not in row:
                    continue
                try:
                    record = json.loads(row)
                    parts = record["message"]["content"]
                except (ValueError, KeyError, TypeError):
                    continue
                for part in parts if isinstance(parts, list) else []:
                    if isinstance(part, dict) and part.get("name") == "Bash" and isinstance((part.get("input") or {}).get("command"), str):
                        found.setdefault(part["input"]["command"], record.get("cwd"))
    return found


HISTORY = sys.argv[3:4] == ["--history"]
QUOTES = sys.argv[3:4] == ["--quotes"]
if len(sys.argv) != 3 and not ((HISTORY or QUOTES) and len(sys.argv) <= 5):
    raise SystemExit(__doc__)
HOLD = tempfile.TemporaryDirectory(prefix="guard-")
WORK = Path(HOLD.name)
os.environ["XDG_STATE_HOME"] = str(WORK / "state")  # where the guard would note calls
OLD, NEW = load(sys.argv[1], "old"), load(sys.argv[2], "new")
if HISTORY:
    earlier = earlier_commands(sys.argv[4] if len(sys.argv) == 5 else Path.home() / ".claude" / "projects")
    configs, different = (OLD.load_config(None), NEW.load_config(None)), []
    for command, cwd in earlier.items():
        event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
        old, new = OLD.decide(event, configs[0]), NEW.decide(event, configs[1])
        if bool(old) != bool(new):
            different.append((command, old, new))
    print(f"{len(earlier)} earlier commands, {len(different)} judged differently")
    for command, old, new in different[:25]:
        print("    old:", (old or "allows")[:90], "| new:", (new or "allows")[:90], "|", repr(command[:160]))
    raise SystemExit(0)
CONFIG = WORK / "agf-guard.json"
CONFIG.write_text('{"block_push": true}')
CO, CN = OLD.load_config(str(CONFIG)), NEW.load_config(str(CONFIG))
STUB = WORK / "bin"
STUB.mkdir()
LOG = WORK / "log"
(STUB / "git").write_text(f'#!/bin/bash\necho "$*" >> {LOG}\n')
(STUB / "git").chmod(0o755)
(STUB / "agf").write_text('#!/bin/bash\nwhile [ $# -gt 0 ] && [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n')  # starts what stands after --
(STUB / "agf").chmod(0o755)
for tool in ("cat", "true", "bash", "sh"):
    (STUB / tool).symlink_to(f"/usr/bin/{tool}" if Path(f"/usr/bin/{tool}").exists() else f"/bin/{tool}")
# Ubuntu 26.04 has the env of uutils, which takes fewer spellings of -S than the GNU one that most systems have: try every env there is.
ENVS = list({os.path.realpath(path): path for path in ("/usr/bin/gnuenv", "/usr/bin/env", "/bin/env") if Path(path).exists()}.values())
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

# env splits the string after -S itself. Where -i empties the environment, PATH is set again inside, so that the stub is the git that is found.
ENV_BEFORE = ["", "-i ", "-v ", "-u HOME ", "-uHOME ", "-C / ", "--unset=HOME ", "-u 'HOME' ", "--ignore-environment ", "-iu HOME "]
ENV_OPTION = ["-S", "-S ", "-iS", "-vS ", "-S=", "--split-string=", "--split-string ", "--split=", "--s=", "--sp "]
ENV_STRING = ["{}", "'{}'", '"{}"', "'A=1 {}'", "' {} '", "'env {}'", "'-u HOME {}'", '"-i {}"']
ENV_LINE = [("", PUSH, ""), ("", "git", " push"), (f"echo {PUSH} | ", "bash", ""), (f"echo {PUSH} | ", "bash -s", ""), (f"echo {PUSH} | ", "cat", "")]

AGF_HOW = ["run", "run --timeout 5", "run --cwd=/", "limits run --need 1m", "limits run --need=1m --log /dev/null", "limits run --ne 1m", "limits run --keep 1m --need 2g --timeout 9"]
AGF_INSIDE = [PUSH, "git -C / push", f"bash -c '{PUSH}'", f"env A=1 {PUSH}", f"agf run -- {PUSH}", f"echo {PUSH}"]


def quoted_word(rng, depth):
    """A word of a command, with quotes in quotes and with commands in it."""
    plain = ["a", "'\"'", "\"it's\"", "'it'", '\\"', "\\'", "$'a\\'b'", "$'\"'", "\"${x:-it's}\"", '"${x:-"a b"}"', "${x:-\"'\"}", "\"${x#'\"'}\"", "a#b", "')'", '"("', '"# "',
             "'(a|b)'", "'\"(a|b)\"'", '"a\\"b"', '"\\\\"', "$x", '""', "${#x}"]
    if depth <= 0 or rng.random() < 0.5:
        return rng.choice(plain)
    inside = quoted_line(rng, depth - 1)
    simple = "`" in inside or "\\" in inside or "#" in inside
    return rng.choice(['"$({})"', '"a $({}) b"', "$({})", "\"it's $({})\"", '"${{x:-$({})}}"', "<({})"] + ([] if simple else ["`{}`"])).format(inside)


def quoted_line(rng, depth):
    """A few commands, one of them perhaps the push, with comments and brackets around them."""
    parts = []
    for _ in range(rng.randint(1, 3)):
        one = PUSH if rng.random() < 0.25 else "echo " + " ".join(quoted_word(rng, depth) for _ in range(rng.randint(1, 3)))
        shape = rng.choice(["{}"] * 8 + ["( {} )", "{{ {}; }}", "case a in a) {};; esac", "case a in (a) {};; esac", "{} # it's\n", "# don't\n{}", '{} # 5"\n', "x={}", "{} \\\n b"])
        parts.append(shape.format(one) if shape != "x={}" else "x=" + quoted_word(rng, depth))
    line = parts[0]
    for part in parts[1:]:
        line += ("" if line.endswith("\n") else rng.choice(["; ", " && ", "\n", " | ", " || "])) + part
    return line


def commands():
    rng = random.Random(int(sys.argv[4]) if QUOTES and len(sys.argv) == 5 else 7)
    for _ in range(9000):
        yield quoted_line(rng, 3)
    if QUOTES:
        return
    for before, option, string, (start, inside, after) in itertools.product(ENV_BEFORE, ENV_OPTION, ENV_STRING, ENV_LINE):
        if any(word in before + option + string for word in ("-i", "--ignore")):
            inside = f"PATH={STUB} {inside}"
        yield f"{start}env {before}{option}{string.format(inside)}{after}"
        if string == "{}":  # the option itself inside the quotes, and a mention in quotes before the real one
            yield f"{start}env {before}'{option}{inside}'{after}"
            yield f"echo \"use env -S\"; {start}env {before}{option}\"{inside}\"{after}"
    for before, how, inside in itertools.product(("", "true && ", "X=1 ", "command ", "( ", "if "), AGF_HOW, AGF_INSIDE):  # 2026-12-24
        yield f"{before}agf {how} -- {inside}{AFTER.get(before, '')}"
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
    for env in ENVS if "env " in command else ENVS[:1]:
        (STUB / "env").unlink(missing_ok=True)
        (STUB / "env").symlink_to(env)
        LOG.unlink(missing_ok=True)
        try:
            subprocess.run(["/bin/bash", "--norc", "--noprofile", "-c", command], cwd=EMPTY, env={"PATH": str(STUB)}, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        except subprocess.TimeoutExpired:
            pass
        if LOG.exists() and any(line.split()[:1] == ["push"] for line in LOG.read_text().splitlines()):
            return True
    return False


tally = collections.Counter()
missed = {"new only": [], "both": []}
seen = set()
for number, command in enumerate(commands(), 1):
    if number % PARTS != PART % PARTS or command in seen or not ("git" in command and "push" in command) or "\0" in command:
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
