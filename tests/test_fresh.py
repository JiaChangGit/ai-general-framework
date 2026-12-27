import contextlib
import io
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import unittest
from unittest import mock

from agf import cli, fresh
from agf.common import AgfError

README = """# Thing

```bash
echo before the section
```

## Run it yourself

```bash
git clone https://github.com/someone/thing.git
cd thing
make check
```

1. In a list:

   ```console
   $ ./thing --version
   thing 1.0
   $ ./thing run
   ```

```python
print("not a shell block")
```

### A part of the same section

~~~sh
```
inside another fence
~~~

**Heavy:** needs special hardware

```bash
make heavy
```

## Next section

```bash
echo after
```
"""


def git(folder, *arguments):
    names = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "a"), ("EMAIL", "a@example.invalid"))}
    return subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True, env={**os.environ, **names}).stdout


class Docker:
    """Answers like the docker client; the output of the reader's shell is given by the test."""

    def __init__(self, output=b"", image=0, prepare=0, late=False):
        self.output, self.image, self.prepare, self.late, self.calls, self.files = output, image, prepare, late, [], {}

    def __call__(self, *arguments, timeout=120, **options):
        self.calls.append(arguments)
        done = lambda code=0, out=b"": subprocess.CompletedProcess(arguments, code, out, b"")
        if arguments[:2] == ("image", "inspect"):
            return done(self.image)
        if arguments[0] == "cp":
            self.files = {path.name: path.read_bytes() for path in Path(arguments[1]).iterdir()}
        if arguments[0] == "exec" and "reader" not in arguments:
            return done(self.prepare, b"no network")
        if arguments[0] == "exec":
            output = self.output.replace(b"WORD", arguments[-1].encode())  # the word is made up for each run
            if self.late:
                raise subprocess.TimeoutExpired(arguments, timeout, output=output)
            return done(0, output)
        return done()


class FreshTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve() / "thing"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        (self.root / "README.md").write_text(README, encoding="utf-8")
        git(self.root, "add", "README.md")
        git(self.root, "commit", "-q", "-m", "first")

    def run_with(self, docker, **options):
        with mock.patch.object(fresh, "_docker", docker), mock.patch.object(fresh, "_client", return_value="docker"):
            return fresh.fresh(self.root, section="Run it", until="**Heavy", **options)

    def test_the_blocks_of_one_section_are_read_as_a_reader_would_type_them(self):
        found = fresh.blocks(README, "Run it")
        self.assertEqual([block["lines"] for block in found], [
            ["git clone https://github.com/someone/thing.git", "cd thing", "make check"],
            ["./thing --version", "./thing run"],  # the prompt and the output are not typed; the indent of the list is gone
            ["```", "inside another fence"],
            ["make heavy"]])
        self.assertEqual([block["line"] for block in found], [9, 17, 29, 36])
        self.assertEqual(len(fresh.blocks(README, "Run it", "**Heavy")), 3)
        self.assertEqual(len(fresh.blocks(README)), 6)
        with self.assertRaisesRegex(AgfError, "No heading"):
            fresh.blocks(README, "Nowhere")

    def test_the_clone_takes_the_committed_copy_and_a_missing_clone_is_added(self):
        found, cloned = fresh._local([{"line": 1, "lines": ["git clone --depth 1 https://host/a/b.git", "cd b"]}], "x")
        self.assertEqual((found[0]["lines"][0], cloned), ("git clone -q /agf/source.bundle b", True))
        found, _ = fresh._local([{"line": 1, "lines": ["git clone git@host:a/b.git other"]}], "x")
        self.assertEqual(found[0]["lines"], ["git clone -q /agf/source.bundle other"])
        found, cloned = fresh._local([{"line": 1, "lines": ["git clone https://host/a/b.git ~/b && sh ~/b/install.sh my-project"]}], "x")
        self.assertEqual((found[0]["lines"], cloned), (["git clone -q /agf/source.bundle ~/b && sh ~/b/install.sh my-project"], True))
        found, cloned = fresh._local([{"line": 5, "lines": ["make"]}], "thing")
        self.assertEqual((found[0]["lines"], found[1]["lines"], cloned), (["git clone -q /agf/source.bundle thing", "cd thing"], ["make"], False))

    def test_the_first_command_that_fails_is_named_and_the_container_is_removed(self):
        docker = Docker(b"\x1eagf-step WORD 1 127 0 make check\nbash: make: command not found\n")
        result = self.run_with(docker)
        self.assertEqual((result["status"], result["_exit_code"]), ("FAIL", 1))
        self.assertEqual(result["summary"], "A newcomer stops at line 9 of README.md: make check (exit 127)")
        self.assertEqual(result["steps"][0]["output"], ["bash: make: command not found"])
        self.assertEqual(docker.calls[-1][:2], ("rm", "-f"))
        self.assertIn(b"git clone -q /agf/source.bundle thing", docker.files["1.sh"])
        started = next(call for call in docker.calls if call[0] == "run")
        self.assertFalse({"-v", "--volume", "--mount", "--privileged"} & set(started))  # nothing of this computer is in there

    def test_all_blocks_ran(self):
        result = self.run_with(Docker(b"".join(b"\x1eagf-step WORD %d 0 2 \n" % number for number in (1, 2, 3))))
        self.assertEqual((result["status"], result["_exit_code"], len(result["steps"])), ("PASS", 0, 3))
        self.assertNotIn("output", result["steps"][0])

    def test_fewer_steps_than_blocks_is_never_a_pass(self):
        ended = self.run_with(Docker(b"\x1eagf-step WORD 1 0 2 \n"))  # an "exit 0" in a block ends the shell
        self.assertEqual(ended["status"], "FAIL")
        self.assertIn("line 17", ended["summary"])
        late = self.run_with(Docker(b"\x1eagf-step WORD 1 0 2 \n", late=True), timeout=5)
        self.assertIn("did not end within 5 s", late["summary"])
        self.assertEqual(self.run_with(Docker(b""))["status"], "FAIL")
        # Every block reported, and then the shell did not end: a trap on EXIT that waits, for example.
        late = self.run_with(Docker(b"".join(b"\x1eagf-step WORD %d 0 2 \n" % number for number in (1, 2, 3)), late=True), timeout=5)
        self.assertEqual((late["status"], "did not end within 5 s" in late["summary"]), ("FAIL", True))

    def test_output_that_looks_like_a_result_is_not_one(self):
        result = self.run_with(Docker(b"\x1eagf-step WORD 1 0 2 \nx\n\x1eagf-step 99 0 0\n\x1eagf-step guess 2 0 0 \n"))
        self.assertEqual((result["status"], len(result["steps"])), ("FAIL", 1))

    def test_a_command_over_several_lines_keeps_all_of_them(self):
        def typed(*lines):
            return fresh._commands("console", list(lines))

        self.assertEqual(typed("$ printf '%s\\n' \\", ">   hello", "hello"), ["printf '%s\\n' \\", "  hello"])
        self.assertEqual(typed("$ ./run --one \\", "    --two", "> built"), ["./run --one \\", "    --two"])
        self.assertEqual(typed("$ cat <<'EOF' > a", "> one", "> EOF", "$ cat a", "one"), ["cat <<'EOF' > a", "one", "EOF", "cat a"])
        self.assertEqual(typed("$ for i in 1 2; do", ">   echo $i", "> done", "1", "2"), ["for i in 1 2; do", "  echo $i"] + ["done"])
        self.assertEqual(typed("$ cat <<A <<B", "> alpha", "> A", "> beta", "> B", "$ echo done", "done"), ["cat <<A <<B", "alpha", "A", "beta", "B", "echo done"])
        self.assertEqual(typed("$ for i in 1 2; do cat <<-EOF", "> it's $i", "> EOF", "> done", "it's 1"), ["for i in 1 2; do cat <<-EOF", "it's $i", "EOF", "done"])
        self.assertEqual(typed("$ cat <<< hello", "hello", "$ echo $((1 << 3))", "8", "$ ls"), ["cat <<< hello", "echo $((1 << 3))", "ls"])
        self.assertEqual(typed("$ npm run build", "> site@1.0 build", "$ ls"), ["npm run build", "ls"])

    @unittest.skipIf(os.name == "nt", "Windows ends a program without telling it")
    def test_the_container_goes_when_the_program_is_told_to_end(self):
        class Ended(Docker):
            def __call__(self, *arguments, **options):
                if "reader" in arguments or arguments[:1] == ("rm",):  # once at work, and once more during the removal
                    os.kill(os.getpid(), number)
                return super().__call__(*arguments, **options)

        for number in (signal.SIGTERM, signal.SIGHUP):  # SIGHUP: the terminal was closed
            before = signal.signal(number, signal.SIG_DFL)  # the tests themselves may run under nohup
            try:
                docker = Ended()
                with self.subTest(signal=number), self.assertRaises(SystemExit) as ended:
                    self.run_with(docker)
                self.assertEqual((ended.exception.code, docker.calls[-1][:2], signal.getsignal(number)), (128 + number, ("rm", "-f"), signal.SIG_DFL))
            finally:
                signal.signal(number, before)

    @unittest.skipIf(os.name == "nt", "needs bash")
    def test_here_documents_are_seen_where_bash_sees_them(self):
        # bash says "here-document ... delimited by end-of-file" when one is still open.
        for text in ("cat <<EOF", "cat <<EOF\na\nEOF", "echo '<<EOF'", 'echo "<<EOF"', "echo '<<EOF'\ntrap - ERR", "echo a # <<EOF", "echo a#b <<EOF",
                     "echo \\<\\<EOF", 'x="$(cat <<EOF', 'x="$(cat <<EOF\na\nEOF\n)"', "echo $((1 << 3))", "((x = 1 << 3))", "cat <<< word", "cat <<'E.O-F'",
                     "cat <<-EOF\na\n\tEOF", "cat <<EOF\na\n\tEOF", "cat <<EOF\na\n EOF", "cat <<A <<B\na\nA", "cat <<A <<B\na\nA\nb\nB", "echo 'a\n<<EOF\nb'",
                     "echo \"it's\" <<EOF", "(cat <<EOF", "(cat <<EOF\na\nEOF\n)", "cat <<\\EOF", "echo \"$(echo '<<EOF')\"", "echo ${x:-1} <<EOF | cat"):
            with self.subTest(text=text):
                said = subprocess.run(["bash", "-n", "-c", text], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "LC_ALL": "C"}).stderr
                self.assertEqual(bool(fresh._here_documents(text)[1]), "here-document" in said, said)

    def test_a_block_that_hides_its_failures_is_refused(self):
        (self.root / "README.md").write_text("## Run it\n```bash\ntrap - ERR; false; true\n```\n", encoding="utf-8")
        git(self.root, "commit", "-q", "-am", "trap")
        with self.assertRaisesRegex(AgfError, "line 2 .*handles errors itself"):
            self.run_with(Docker())
        (self.root / "README.md").write_text("## Run it\n```bash\necho '<<EOF'\ntrap - ERR; false; true\n```\n", encoding="utf-8")
        git(self.root, "commit", "-q", "-am", "behind a quoted <<")
        with self.assertRaisesRegex(AgfError, "handles errors itself"):
            self.run_with(Docker())
        for harmless in ("echo 'trap ERR'", "cat > a.sh <<'EOF'\ntrap 'exit 1' ERR\nEOF", "# trap - ERR"):
            (self.root / "README.md").write_text(f"## Run it\n```bash\n{harmless}\n```\n", encoding="utf-8")
            git(self.root, "commit", "-q", "-am", "harmless")
            self.assertEqual(self.run_with(Docker(b"\x1eagf-step WORD 1 0 1 \n\x1eagf-step WORD 2 0 1 \n"))["status"], "PASS", harmless)

    WORKFLOW = """
env: {A: 1, B: true}
jobs:
  check:
    runs-on: ubuntu-26.04
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v6
      - {name: 測試, run: "make test\\nmake more", env: {A: "two words"}, working-directory: sub}
      - {name: 失敗才傳, if: failure(), run: x}
"""

    def test_a_workflow_runs_step_by_step_in_its_own_shells(self):  # 2026-12-23: four projects were checked this way with a hand-written script before a push
        with self.need_yaml():
            (self.root / "ci.yml").write_text(self.WORKFLOW, encoding="utf-8")
            git(self.root, "add", "ci.yml")
            git(self.root, "commit", "-q", "-m", "ci")
            docker = Docker(b"\x1eagf-step WORD 1 0 0 \n\x1eagf-step WORD 2 0 0 \n\x1eagf-step WORD 3 2 4 cd ~/thing\nboom\n")
            with mock.patch.object(fresh, "_docker", docker), mock.patch.object(fresh, "_client", return_value="docker"):
                result = fresh.fresh(self.root, workflow="ci.yml")
            self.assertEqual((result["summary"], result["steps"][-1]["output"]), ("ci.yml, job check, stops at: 測試 (exit 2)", ["boom"]))
            self.assertEqual(result["not_run_here"], ["actions/setup-python@v6", "失敗才傳 (if: failure())"])
            self.assertEqual(docker.files["step-3.sh"].decode(), "export A='two words'\nexport B=true\nmake test\nmake more\n")
            self.assertIn("cd ~/thing/sub && bash --noprofile --norc -e /agf/step-3.sh", docker.files["3.sh"].decode())  # GitHub adds pipefail only when the step says shell: bash
            chosen = fresh.workflow_steps(self.WORKFLOW.replace("name: 測試,", "name: 測試, shell: bash,"), "thing")[0]
            self.assertIn("bash --noprofile --norc -eo pipefail /agf/step-3.sh", chosen[0]["lines"][0])
            self.assertIn("RUNNER_OS=Linux", docker.files["2.sh"].decode())

    def test_a_workflow_that_needs_github_is_refused(self):
        with self.need_yaml():
            for change in (("make more", "echo ${{ matrix.os }}"), ("make more", "echo a=b >> $GITHUB_ENV"), ("make more", "test $GITHUB_EVENT_NAME = push || exit 0"), ("ubuntu-26.04", "windows-latest"), ("    steps:", "    strategy: {matrix: {os: [a, b]}}\n    steps:"), ("env: {A: \"", "shell: pwsh, env: {A: \"")):
                with self.subTest(change[1]), self.assertRaisesRegex(AgfError, "act"):
                    fresh.workflow_steps(self.WORKFLOW.replace(*change), "thing")
            for label in ("[ubuntu-latest]", "{group: a, labels: ubuntu-24.04}"):
                self.assertEqual(len(fresh.workflow_steps(self.WORKFLOW.replace("ubuntu-26.04", label), "thing")[0]), 1)
            with self.assertRaisesRegex(AgfError, "runs-on"):
                fresh.workflow_steps(self.WORKFLOW.replace("ubuntu-26.04", "[self-hosted, ubuntu]"), "thing")
            with self.assertRaisesRegex(AgfError, "--job"):
                fresh.workflow_steps(self.WORKFLOW + "  other: {steps: [{run: x}]}\n", "thing")
            for text in ("a: [", "- x", "jobs: {check: {uses: ./other.yml}}", "jobs: {check: {steps: [abc]}}", "jobs: {check: {steps: [{run: x, env: [1]}]}}", "jobs: {check: {defaults: x, steps: [{run: x}]}}"):
                with self.subTest(text), self.assertRaisesRegex(AgfError, "not a workflow"):
                    fresh.workflow_steps(text, "thing")

    @contextlib.contextmanager
    def need_yaml(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("PyYAML is not installed")
        yield

    def test_listing_runs_nothing_and_committed_text_counts(self):
        (self.root / "README.md").write_text("# Changed\n", encoding="utf-8")
        docker = Docker()
        result = self.run_with(docker, listing=True)
        self.assertEqual((result["status"], len(result["blocks"]), docker.calls), ("LISTED", 3, []))
        self.assertTrue(result["uncommitted_changes_left_out"])

    def test_what_the_text_says_in_words_is_reported_apart(self):
        docker = Docker(b"".join(b"\x1eagf-step WORD %d 0 1 \n" % number for number in (1, 2, 3, 4)))
        result = self.run_with(docker, packages="cmake g++", setup=["echo ready"])
        self.assertEqual(result["done_before"], {"packages": ["cmake", "g++"], "commands": ["echo ready"]})
        self.assertTrue(docker.files["prepare.sh"].endswith(b"cmake g++\n"))
        self.assertEqual(docker.files["1.sh"], b"echo ready\n")
        with self.assertRaisesRegex(AgfError, "names of Debian packages"):
            self.run_with(Docker(), packages="cmake; echo")

    def test_a_missing_image_or_network_says_so(self):
        with self.assertRaisesRegex(AgfError, "--pull"):
            self.run_with(Docker(image=1))
        docker = Docker(prepare=1)
        with self.assertRaisesRegex(AgfError, "no network"):
            self.run_with(docker)
        self.assertEqual(docker.calls[-1][:2], ("rm", "-f"))

    def test_the_command_line_shows_where_a_newcomer_stops(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True

        out = Terminal()
        with mock.patch.object(fresh, "_docker", Docker(b"\x1eagf-step WORD 1 2 0 make check\nboom\n")), \
                mock.patch.object(fresh, "_client", return_value="docker"), contextlib.redirect_stdout(out):
            code = cli.main(["limits", "fresh", "--root", str(self.root), "--section", "Run it"])
        self.assertEqual(code, 1)
        self.assertIn("line 9: STOPPED", out.getvalue())
        self.assertIn("boom", out.getvalue())


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs bash")
class DriveTests(unittest.TestCase):
    """The shell part, run for real in a temporary home."""

    def drive(self, *scripts):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            for number, text in enumerate(scripts, 1):
                (home / f"{number}.sh").write_text(text + "\n", encoding="utf-8")
            (home / "drive.sh").write_text(fresh.DRIVE.replace("/agf/", f"{home}/").replace("/tmp/agf.log", f"{home}/log"), encoding="utf-8")
            done = subprocess.run(["bash", str(home / "drive.sh"), str(len(scripts)), "word"], capture_output=True, text=True, timeout=30, env={**os.environ, "HOME": str(home)})
            return fresh._steps(done.stdout, [{"line": number, "lines": [text]} for number, text in enumerate(scripts, 1)], "word")

    def test_folder_and_variables_carry_over(self):
        steps = self.drive("mkdir a; cd a; NAME=x", 'test "$(basename "$PWD")$NAME" = ax')
        self.assertEqual([step["exit_code"] for step in steps], [0, 0])

    def test_a_failure_in_the_middle_counts_and_ends_the_run(self):
        steps = self.drive("echo one\nls /no-such-folder\necho last", "echo never")
        self.assertEqual(len(steps), 1)
        self.assertNotEqual(steps[0]["exit_code"], 0)
        self.assertEqual(steps[0]["failed"], "ls /no-such-folder")
        self.assertEqual(steps[0]["output"][-1], "last")

    def test_a_missing_command_and_a_failed_first_half(self):
        self.assertEqual(self.drive("no-such-command-here")[0]["exit_code"], 127)
        self.assertEqual(self.drive("false && echo same")[0]["exit_code"], 1)
        self.assertEqual(self.drive("exit 0", "echo never"), [])


if __name__ == "__main__":
    unittest.main()
