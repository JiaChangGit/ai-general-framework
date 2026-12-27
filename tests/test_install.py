"""agf install: guess the product, install what it needs, add a pack in the middle of the work, and compare before an update."""

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from agf import cli, install, manage, modules, traces
from agf.common import AgfError
from tests.support import isolate_user_settings

SOURCE = Path(__file__).resolve().parents[1]


class PackTests(unittest.TestCase):
    """The packs of the framework itself."""

    def setUp(self):
        self.registry = modules.load(SOURCE)
        self.packs = modules.packs(self.registry)

    def test_the_packs_the_user_chose(self):  # memory was added on 2026-12-26, after ten questions
        self.assertEqual(set(self.packs), {"memory", "firmware", "web", "teaching", "creative", "other-models", "adopt-open-source"})

    def test_every_guide_is_in_the_core_or_in_a_pack(self):
        installed = {guide for module in self.registry.values() for guide in module["guides"]}
        self.assertEqual({path.relative_to(SOURCE).as_posix() for path in (SOURCE / "docs/packs").glob("*.md")} - installed, set())

    def test_the_file_names_of_guides_do_not_collide(self):
        by_name = {}
        for module in self.registry.values():
            for guide in module["guides"]:
                self.assertEqual(by_name.setdefault(Path(guide).name, guide), guide)

    def test_a_pack_must_say_when_it_is_needed(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)
            (source / "modules/x").mkdir(parents=True)
            (source / "guide.md").write_text("text\n", encoding="utf-8")
            good = {"schema": 1, "name": "x", "summary": "s", "guides": ["guide.md"], "pack": {"title": "X", "when": "doing x", "signs": ["*.x", "x/"]}}
            for change in ({"pack": {"title": "X"}}, {"pack": {"title": "X", "when": "two\nlines"}}, {"pack": {"title": "X", "when": "x", "signs": ["/"]}},
                           {"pack": {"title": "X", "when": "x", "other": 1}}, {"guides": []}, {"pack": []}):
                with self.subTest(change=change):
                    (source / "modules/x/module.json").write_text(json.dumps({**good, **change}), encoding="utf-8")
                    with self.assertRaisesRegex(AgfError, "pack"):
                        modules.load(source)


class Project(unittest.TestCase):
    def setUp(self):
        isolate_user_settings(self)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "project"
        self.root.mkdir()
        hosts = patch.object(install, "_hosts", return_value=["claude", "codex"])
        self.hosts = hosts.start()
        self.addCleanup(hosts.stop)
        self.source = SOURCE

    def put(self, **files):
        for name, text in files.items():
            self.write(name.replace("__", "/").replace("_dot_", "."), text)

    def write(self, name, text=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def agf(self, *words):
        """Through the real command line, as a program that reads the pipe gets it."""
        out = io.StringIO()
        with patch("sys.stdout", out):
            code = cli.main(["install", str(self.root), *(["--source", str(self.source)] if self.source != SOURCE else []), *words])
        return {**json.loads(out.getvalue()), "code": code}

    def packs(self):
        manifest = json.loads((self.root / manage.MANIFEST).read_text(encoding="utf-8"))
        return set(manifest["modules"]) & set(modules.packs(modules.load(SOURCE)))

    def rules(self):
        return (self.root / manage.RULES).read_text(encoding="utf-8")

    def tree(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes() for path in self.root.rglob("*")
                if path.is_file() and "history" not in path.parts and ".git" not in path.parts}


class DetectTests(Project):
    def detected(self):
        return install.detect(self.root, modules.load(SOURCE))

    def test_one_sign_is_enough(self):
        for name, pack in (("src/boot.S", "firmware"), ("board.dts", "firmware"), ("site/index.html", "web"), ("Dockerfile", "web"),
                           ("docs/tutorial/1.md", "teaching"), ("DOCS/pcie-course/1.md", "teaching"), ("教學/一.md", "teaching"), ("out.srt", "creative"), ("chapters/01.md", "creative")):
            with self.subTest(name=name):
                self.write(name)
                top = self.root / name.split("/")[0]  # all of it goes: on Windows DOCS/ would land in the docs/ of the round before
                self.addCleanup(shutil.rmtree, top, True)
                found = self.detected()
                shutil.rmtree(top) if top.is_dir() else top.unlink()
                self.assertEqual(found, {pack: [name]})

    def test_other_peoples_code_and_the_frameworks_own_files_are_no_sign(self):
        for name in ("node_modules/x/index.html", "vendor/lib/a.c", "build/out.elf", ".agents/skills/a/page.html", "sub/node_modules/y/z.css", "opencode.json",
                     ".github/workflows/ci.yml"):  # nearly every project on GitHub has one
            self.write(name)
        self.assertEqual(self.detected(), {})

    @unittest.skipUnless(shutil.which("git"), "Git")
    def test_in_a_git_project_ignored_files_are_no_sign(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write(".gitignore", "*.elf\n")
        self.write("kernel.elf")
        self.assertEqual(self.detected(), {})
        self.write("kernel.ld")
        self.assertEqual(self.detected(), {"firmware": ["kernel.ld"]})


class FirstInstallTests(Project):
    def test_without_a_yes_it_only_asks(self):
        self.write("boot.S")
        self.write("lessons/1.md")
        result = self.agf()
        self.assertEqual((result["status"], result["code"]), ("ASK", 0))
        self.assertEqual({item["name"]: item["because"] for item in result["packs"]}, {"firmware": ["boot.S"], "teaching": ["lessons/1.md"]})
        self.assertIn("「韌體與系統程式」、「教學與讀規格」", result["question"])
        self.assertFalse((self.root / ".agf").exists())
        self.assertTrue(any("--yes" in step for step in result["next_steps"]))

    def test_yes_installs_the_core_and_only_what_the_product_needs(self):
        self.write("boot.S")
        self.assertEqual(self.agf("--yes")["status"], "INSTALLED")
        self.assertEqual(self.packs(), {"firmware", "other-models"})
        guides = {path.name for path in (self.root / ".agf/managed/guides").iterdir()}
        self.assertLessEqual({"workflow.md", "tools.md", "firmware.md", "spec-reading.md"}, guides)
        self.assertFalse({"web.md", "creative.md", "security-process.md"} & guides)
        self.assertEqual(manage._manifest(self.root)["hosts"], ["claude", "codex"])

    def test_the_rules_have_one_row_for_each_guide_or_missing_pack_and_a_command_that_runs(self):
        self.write("boot.S")
        self.agf("--yes")
        rows = [line for line in self.rules().split(manage.PACKS_HEAD)[1].splitlines() if line.startswith("| ")][1:]
        self.assertEqual([("還沒裝" in row) for row in rows], [False] * 6 + [True] * 5, "five guides of firmware, and the pack that comes with sending")
        self.assertIn(f'"{SOURCE / "scripts/agf.py"}" install --add', self.rules())

    def test_a_guide_that_two_packs_bring_has_one_row(self):
        self.agf("--yes", "--product", "firmware", "--product", "teaching")
        self.assertEqual(self.rules().count("`spec-reading.md`"), 1)

    def test_when_nothing_shows_what_it_is_every_kind_of_product_is_installed(self):
        # "Too few, and the result gets worse" is what the user accepts least.
        self.write("notes.txt")
        result = self.agf("--yes")
        self.assertEqual(self.packs(), {"firmware", "web", "teaching", "creative", "other-models"})
        self.assertIn("看不出來", result["packs_from"])

    def test_the_person_can_choose_by_name_or_by_title(self):
        self.write("boot.S")
        self.agf("--yes", "--product", "web", "--product", "教學與讀規格")
        self.assertEqual(self.packs(), {"web", "teaching", "other-models"})
        with self.assertRaisesRegex(AgfError, "firmware（韌體與系統程式）"):
            install._pack_names(modules.load(SOURCE), ["nonsense"])

    def test_sending_is_allowed_from_the_start_and_said_plainly(self):
        """The user, 2026-12-25: allowed by default, with a special note; stricter for a product that is sold."""
        self.write("boot.S")
        asked = self.agf()
        self.assertEqual((asked["status"], asked["data_mode"]), ("ASK", "personal"))
        for part in ("還沒公開的檔案也可以送", "金鑰", "--data-mode off", "--data-mode commercial"):
            self.assertIn(part, asked["sends"])
        self.assertIn(asked["sends"], install._view(asked))
        self.assertNotIn("other-models", [pack["name"] for pack in asked["packs"]], "it is no kind of product")
        self.agf("--yes")
        self.assertEqual((manage._manifest(self.root)["data_mode"], self.packs()), ("personal", {"firmware", "other-models"}))

    def test_a_commercial_product_is_stricter(self):
        self.write("boot.S")
        self.assertIn("只收已經公開的檔案", self.agf("--yes", "--data-mode", "commercial")["sends"])
        self.assertLessEqual({"adopt-open-source", "other-models"}, self.packs())
        rules = (self.root / manage.RULES).read_text(encoding="utf-8")
        self.assertIn("agf check alerts --target .", rules)
        self.assertIn("GPL", rules)

    def test_a_folder_of_a_stricter_project_starts_as_strict(self):
        """Review 2026-12-25: an AI could install AGF in a folder of a commercial product, and that folder's files were sent."""
        self.write("boot.S")
        self.write("part/index.html")
        self.agf("--yes", "--data-mode", "commercial")
        code, out = 0, io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["install", str(self.root / "part"), "--yes"])
        self.assertEqual((code, manage._manifest(self.root / "part")["data_mode"]), (0, "commercial"), out.getvalue())

    def test_adding_a_pack_never_turns_sending_on_again(self):
        self.write("boot.S")
        self.agf("--yes", "--data-mode", "off")
        # The rules tell a model to add packs without asking; it must not turn on again what the person turned off.
        result = self.agf("--add", "other-models")
        self.assertEqual((result["status"], result["data_mode"], manage._manifest(self.root)["data_mode"]), ("ADDED", "off", "off"))
        self.assertTrue(any("--data-mode personal" in step for step in result["next_steps"]))
        self.assertTrue((self.root / ".agf/managed/guides/other-models.md").is_file())
        self.assertNotIn("## agf ask", (self.root / manage.CLI_NOTE).read_text(encoding="utf-8"))
        self.assertEqual(self.agf("--add", "other-models", "--data-mode", "personal")["data_mode"], "personal")
        self.assertIn("## agf ask", (self.root / manage.CLI_NOTE).read_text(encoding="utf-8"))
        self.agf("--remove", "other-models")
        self.assertEqual((manage._manifest(self.root)["data_mode"], "other-models" in self.packs()), ("off", False))
        self.assertNotIn("## agf ask", (self.root / manage.CLI_NOTE).read_text(encoding="utf-8"))
        self.agf("--add", "other-models")
        self.assertEqual(manage._manifest(self.root)["data_mode"], "off")

    def test_choosing_that_pack_does_not_turn_sending_on_either(self):
        self.agf("--product", "other-models", "--yes", "--data-mode", "off")
        self.assertEqual((manage._manifest(self.root)["data_mode"], self.packs()), ("off", {"other-models"}))
        self.agf("--yes")  # and an update keeps both as they are
        self.assertEqual((manage._manifest(self.root)["data_mode"], "other-models" in self.packs()), ("off", True))

    @unittest.skipIf(os.name == "nt", "symbolic links")
    def test_a_linked_claude_folder_is_left_alone(self):
        (self.root / "dot").mkdir()
        (self.root / ".claude").symlink_to("dot")
        self.write("CLAUDE.md", "mine\n")
        self.write("index.html")
        self.assertEqual(self.agf("--yes")["status"], "INSTALLED")
        self.assertEqual(list((self.root / "dot").iterdir()), [])

    def test_what_is_printed_to_be_pasted_is_one_word_each(self):
        result = self.agf("--source", str(SOURCE), "--product", "web")
        step = next(step for step in result["next_steps"] if "--source" in step)
        self.assertIn(manage._quote(SOURCE), step)
        with patch.object(manage.os, "name", "nt"):
            self.assertEqual([manage._quote(text) for text in ("C:\\a b", "C:\\$(calc)", "it's $x", "C:\\a")], ['"C:\\a b"', "'C:\\$(calc)'", "'it''s $x'", "C:\\a"])
        with patch.object(manage.os, "name", "posix"):
            self.assertEqual(manage._quote("/a/$(id) b"), "'/a/$(id) b'")

    def test_a_product_that_is_sold_gets_the_licence_pack_from_the_start(self):
        self.write("index.html")
        self.agf("--yes", "--data-mode", "commercial")
        self.assertEqual(self.packs(), {"web", "adopt-open-source", "other-models"})
        self.assertIn("商用產品", self.rules())

    def test_without_an_ai_tool_on_the_computer_every_tool_is_connected(self):
        self.hosts.return_value = []
        self.write("index.html")
        result = self.agf("--yes")
        self.assertFalse(result["ai_tools_found"])
        self.assertEqual(manage._manifest(self.root)["hosts"], sorted(manage.HOSTS))
        told = "\n".join(result["notices"])  # AGF alone does nothing: which tools there are, what they cost, the official command
        for text in ("Claude Code：要付費", "Codex", "Antigravity", "OpenCode", "claude.ai/install"):
            self.assertIn(text, told)
        self.assertNotIn("guard", result)

    @unittest.skipUnless(shutil.which("git"), "Git")
    def test_git_sees_none_of_the_frameworks_files(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.hosts.return_value = list(manage.HOSTS)
        self.write("AGENTS.md", "mine\n")
        self.write("CLAUDE.md", "mine\n")
        self.write("index.html")
        subprocess.run(["git", "-C", str(self.root), "add", "-A"], check=True)
        self.agf("--yes")
        status = subprocess.run(["git", "-C", str(self.root), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout
        self.assertEqual({line for line in status.splitlines() if not line.startswith("A  ")}, set())
        self.assertEqual((self.root / "AGENTS.md").read_text(encoding="utf-8"), "mine\n")

    def test_the_home_directory_and_a_missing_folder_are_refused(self):
        with patch.object(manage.Path, "home", return_value=self.root):
            self.assertIn("家目錄", self.agf("--yes")["error"])
        self.root = self.root / "absent"
        self.assertIn("找不到資料夾", self.agf()["error"])

    def test_a_person_at_a_terminal_is_asked_and_no_means_no(self):
        self.write("boot.S")
        for answer, status in (("n", "NOT_INSTALLED"), ("", "INSTALLED")):
            with self.subTest(answer=answer), patch("sys.stdin.isatty", return_value=True, create=True), patch("builtins.input", return_value=answer), \
                    patch("sys.stdout", type("Terminal", (io.StringIO,), {"isatty": lambda self: True})()) as out:
                cli.main(["install", str(self.root)])
                self.assertIn(f"agf install: {status}", out.getvalue())
                self.assertIn("韌體與系統程式（看到 boot.S）", out.getvalue())
        self.assertEqual(self.packs(), {"firmware", "other-models"})


class LanguageTests(Project):
    """A computer that runs in English can belong to someone who reads Chinese: its setting alone would pick the wrong one (2026-12-26)."""

    CHINESE = re.compile("[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")

    def person(self, answers, *words, **environment):
        """Run the command as a person at a terminal who types these answers; returns what was on the screen and what was asked."""
        asked, answers = [], iter(answers)
        def answer(question=""):
            asked.append(question)
            return next(answers)
        with patch.dict(os.environ, {"LANG": "en_US.UTF-8", **environment}), patch("sys.stdin.isatty", return_value=True, create=True), patch("builtins.input", answer), \
                patch("sys.stdout", type("Terminal", (io.StringIO,), {"isatty": lambda self: True})()) as out:
            for name in ("AGF_LANG", "LC_ALL", "LC_MESSAGES"):
                if name not in environment:
                    os.environ.pop(name, None)
            self.assertEqual(cli.main(["install", *words]), 0)
        return out.getvalue(), asked

    def test_a_person_is_asked_once_and_the_answer_counts_for_every_command(self):
        screen, asked = self.person(["1", "", "y"], str(self.root), "--no-guard")
        self.assertIn("中文", asked[0])
        self.assertIn("裝好了", screen)
        screen, asked = self.person([], "uninstall", "--target", str(self.root), "--apply")
        self.assertEqual(asked, [])
        self.assertIn("移除好了", screen)

    def test_nobody_is_asked_when_the_language_is_known_or_nobody_is_there(self):
        self.assertEqual(len(self.person(["", "y"], str(self.root), "--no-guard", LANG="zh_TW.UTF-8")[1]), 2, "loose or strict, and the packs")
        self.assertEqual(self.person([], str(self.root), "--yes")[1], [])

    def test_an_english_screen_holds_no_chinese(self):
        self.write("boot/start.S")
        from agf import connect
        with patch.object(connect, "hosts", return_value=["claude"]):
            screens = [self.person(["", "", "y", "n"], str(self.root))]
            self.assertEqual(len(screens[0][1]), 4, "the language, loose or strict, the packs, the guard")
            screens.append(self.person([], str(self.root)))
            rules = self.root / manage.RULES
            rules.write_text(rules.read_text(encoding="utf-8") + "one line of my own\n", encoding="utf-8")
            with patch.dict(os.environ, {"AGF_LANG": "en"}):
                self.assertEqual(self.CHINESE.findall("\n".join(str(text) for text in install.install(self.args()).values())), [])
            (self.root / "HANDOFF.md").write_text("<!-- agf-now -->\n", encoding="utf-8")
            screens += [self.person([], "uninstall", "--target", str(self.root)), self.person([], "uninstall", "--target", str(self.root), "--apply")]
        for screen, asked in screens:
            for line in (*screen.splitlines(), *asked[1:]):
                self.assertEqual(self.CHINESE.findall(line), [], line)

    def args(self):
        return argparse.Namespace(folder=str(self.root), yes=False, product=None, add=None, remove=None, host=None, skill=None, data_mode=None, ai_traces=None, guard=None, source=None, as_json=True,
                                  standard=None, readers=None, web=None, site=None, model_host=None)


class TryTests(Project):
    """After his own trial he did not know what the framework was good for: say what to ask an AI now, and what one will see."""

    def test_the_end_of_an_installation_names_things_to_try(self):
        self.write("boot/start.S")
        done = self.agf("--yes")
        self.assertEqual(len(done["try_now"]), 2)
        self.assertIn("明天接著做", done["try_now"][0]["ask"])
        self.assertIn("暫存器", done["try_now"][1]["ask"], "the second one is about this kind of project")
        shown = "\n".join(install._view(done))
        self.assertIn(done["try_now"][1]["you_see"], shown)

    def test_a_project_without_a_known_kind_gets_the_general_ones(self):
        self.assertIn("commit", install._try(modules.load(SOURCE), {"other-models"})[1]["ask"])

    def test_every_pack_a_project_shows_signs_of_has_one(self):
        for name, module in modules.packs(modules.load(SOURCE)).items():
            if module["pack"]["signs"]:
                self.assertEqual(set(module["pack"]["try"]), {"zh", "en"}, name)
                self.assertNotRegex(module["pack"]["title_en"] + "".join(module["pack"]["try"]["en"]), "[\u4e00-\u9fff]")


class MidwayTests(Project):
    def setUp(self):
        super().setUp()
        self.source = Path(tempfile.mkdtemp(dir=self.root.parent)) / "agf"
        shutil.copytree(SOURCE, self.source, ignore=shutil.ignore_patterns(".git", "__pycache__", "studies", "evals", "ecosystem", "tests", "examples", "en", ".agf*", ".tools"))
        self.write("boot.S")
        self.agf("--yes")

    def newer(self, name, old, new):
        path = self.source / name
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, name)
        path.write_text(text.replace(old, new), encoding="utf-8")

    def test_adding_a_pack_acts_at_once_and_says_what_to_read(self):
        result = self.agf("--add", "web")
        self.assertEqual(result["status"], "ADDED")
        self.assertIn("已加裝「網頁、App 與部署」", result["summary"])
        self.assertTrue(all((self.root / name).is_file() for name in result["read_first"]), result["read_first"])
        self.assertEqual(self.packs(), {"firmware", "web", "other-models"})
        self.assertIn("| 做網頁的畫面、部署、自動測試、資料庫變更 | `web.md` |", self.rules())
        self.assertNotIn("加裝 `web`", self.rules())
        self.assertEqual(self.agf("--add", "web")["status"], "UNCHANGED")

    def test_adding_a_pack_never_lets_a_newer_framework_in(self):
        # Updating is the user's choice, after a comparison; a pack that a model adds in the middle of the work must not do it.
        before = self.tree()
        self.newer("templates/project-rules.md", "# 專案協作約定", "# 新的專案協作約定")
        self.newer("docs/workflow.md", "# 對齊、分工與續接工作", "# 新的工作流程")
        self.agf("--add", "web")
        after = self.tree()
        changed = {name for name in before if before[name] != after.get(name)}
        self.assertEqual(changed, {manage.RULES, manage.LOCK, manage.MANIFEST})
        self.assertNotIn("新的專案協作約定", self.rules())
        self.assertEqual({item["kind"] for item in self.agf()["affects"]}, {"rules", "guide"})
        self.agf("--remove", "web")
        self.assertEqual({name: data for name, data in self.tree().items() if name != manage.MANIFEST}, {name: data for name, data in before.items() if name != manage.MANIFEST})

    def test_a_shared_guide_is_not_a_side_door_either(self):
        shared = self.root / ".agf/managed/guides/spec-reading.md"
        before = shared.read_bytes()
        path = self.source / "docs/packs/spec-reading.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nnewer\n", encoding="utf-8")
        self.agf("--add", "teaching")
        self.assertEqual(shared.read_bytes(), before)
        self.agf("--remove", "firmware")
        self.assertEqual(shared.read_bytes(), before)

    def test_an_older_install_keeps_its_data_mode_and_a_retired_skill(self):
        # Before 2026-12-25 the module was called model-routing; "debug" stands for any skill that has been taken out since.
        path, note = self.root / manage.MANIFEST, (self.root / manage.CLI_NOTE).read_bytes()
        manifest = json.loads(path.read_text(encoding="utf-8"))
        self.write(".agents/skills/debug/SKILL.md", "old\n")
        manifest["files"][".agents/skills/debug/SKILL.md"] = {"sha256": manage._sha(b"old\n"), "source": "x"}
        manifest.update(modules=sorted(manifest["modules"] + ["model-routing", "debug"]), data_mode="commercial", skills=["debug"])
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(self.agf("--add", "web")["status"], "ADDED")
        self.assertEqual(manage._manifest(self.root)["data_mode"], "commercial")
        self.assertEqual(self.packs(), {"firmware", "web", "other-models"})
        self.assertTrue((self.root / ".agents/skills/debug/SKILL.md").is_file())
        self.assertEqual((self.root / manage.CLI_NOTE).read_bytes(), note)

    def test_a_copy_from_before_this_command_is_told_to_use_the_checkout(self):
        choices = argparse.Namespace(target=str(self.root), operation="update", apply=True, source=str(self.source), host=None, skill=None, tools="copy", module=None,
                                     accept_warn=None, data_mode=None, ai_traces=None)
        manage.project(choices)
        self.agf("--add", "web")
        self.assertIn(f'"{manage.RUNTIME_SCRIPT}" install --add', self.rules())
        path = self.root / manage.MANIFEST
        manifest = json.loads(path.read_text(encoding="utf-8"))
        del manifest["files"][".agf/managed/runtime/agf/install.py"]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.agf("--add", "creative")
        self.assertIn(f'"{self.source / "scripts/agf.py"}" install --add', self.rules())

    def test_a_guide_that_two_packs_share_stays_while_one_of_them_does(self):
        shared = self.root / ".agf/managed/guides/spec-reading.md"
        self.agf("--add", "teaching")
        self.agf("--remove", "firmware")
        self.assertTrue(shared.is_file())
        self.agf("--remove", "teaching")
        self.assertFalse(shared.exists())

    def test_when_a_changed_file_blocks_it_the_work_can_still_go_on(self):
        (self.root / manage.RULES).write_text("my own rules\n", encoding="utf-8")
        result = self.agf("--add", "web")
        self.assertEqual((result["status"], result["code"]), ("BLOCKED", 1))
        self.assertTrue(all(Path(name).is_file() for name in result["read_first"]), result["read_first"])
        self.assertEqual(self.rules(), "my own rules\n")

    def test_nothing_new_means_nothing_to_do(self):
        result = self.agf()
        self.assertEqual((result["status"], result["affects"]), ("CURRENT", []))
        self.assertIsNone(install.reminder(self.root))

    def test_the_comparison_says_what_the_project_would_notice(self):
        self.newer("docs/packs/web.md", "# 網頁、App 與部署", "# 網頁")  # not installed here: no concern of this project
        self.assertEqual(self.agf()["status"], "CURRENT")
        self.newer("docs/packs/firmware.md", "## 照規格寫\n", "## 照規格寫\n\n多一段。\n")
        result = self.agf()
        self.assertEqual((result["status"], result["advice"]), ("UPDATE_AVAILABLE", "later"))
        self.assertEqual((result["affects"][0]["sections"], result["affects"][0]["lines_added"]), (["照規格寫"], 2))
        self.assertIn("韌體與系統程式", result["affects"][0]["what"])
        self.newer("templates/project-rules.md", "# 專案協作約定", "# 專案協作約定\n\n先看天氣。")
        result = self.agf()
        self.assertEqual((result["advice"], result["affects"][0]["new_lines"]), ("soon", ["先看天氣。"]))
        self.newer("templates/project-rules.md", "先看天氣。", "刪除之前一定先問。")
        self.assertEqual(self.agf()["advice"], "now")
        self.assertIn("agf install", install.reminder(self.root / "deep/inside"))

    def test_an_update_waits_for_a_yes_and_can_be_undone(self):
        self.newer("templates/project-rules.md", "# 專案協作約定", "# 新的專案協作約定")
        before = self.tree()
        self.agf()
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.agf("--yes")["status"], "UPDATED")
        self.assertIn("新的專案協作約定", self.rules())
        install._engine(self.root, "rollback", True)
        self.assertNotIn("新的專案協作約定", self.rules())

    def test_a_new_kind_of_work_and_a_new_tool_are_part_of_the_comparison(self):
        self.write("index.html")
        self.hosts.return_value = ["claude", "codex", "opencode"]
        result = self.agf()
        self.assertEqual((result["new_packs"], result["new_ai_tools"], result["advice"]), (["web"], ["OpenCode"], "soon"))
        self.agf("--yes")
        self.assertEqual(self.packs(), {"firmware", "web", "other-models"})

    @unittest.skipUnless(shutil.which("git"), "Git")
    def test_the_check_before_a_commit_carries_the_reminder(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.newer("templates/project-rules.md", "# 專案協作約定", "# 新的專案協作約定")
        self.assertIn("舊的 AGF", " ".join(traces.command_check(self.root)["next_steps"]))

    def test_an_add_before_the_first_install_says_what_to_do(self):
        install._engine(self.root, "uninstall", True)
        self.assertIn("還沒裝 AGF", self.agf("--add", "web")["error"])


if __name__ == "__main__":
    unittest.main()
