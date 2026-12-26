"""agf ask: data levels, project data modes, the model order, fallback with a daily cap, and the backends (Phase 5)."""

import http.server
import io
import json
import os
import re
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import types
import time
import unittest
from unittest import mock

from agf import ask
from agf.common import AgfError
from tests.support import needs_sockets

ROOT = Path(__file__).resolve().parents[1]


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


class FakeGateway:
    """A local stand-in for LiteLLM: answers per model, records what it was sent."""

    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.calls.append({"model": body["model"], "auth": self.headers.get("Authorization"), "body": body})
                behaviour = outer.behaviour.get(body["model"], (200, "fake answer"))
                if callable(behaviour):
                    return behaviour(self)
                code, text = behaviour
                payload = ({"choices": [{"message": {"content": text}, "finish_reason": "length" if text.startswith("cut off") else "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}
                           if code == 200 else {"error": {"message": text}})
                data = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)  # a slow answer must not hold up the next call
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@needs_sockets
class AskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.key = self.base / "gateway.key"
        self.key.write_text("sk-test-key", encoding="utf-8")
        if os.name != "nt":
            self.key.chmod(0o600)
        self.ledger = self.base / "ledger.jsonl"
        patcher = mock.patch.dict(os.environ, {"AGF_ASK_LEDGER": str(self.ledger), "AGF_ASK_VISIBILITY": "unknown"})
        patcher.start()
        self.addCleanup(patcher.stop)
        scanner = mock.patch.object(ask, "gitleaks_check", return_value=([], "not run (tests)"))  # no Docker in unit tests
        scanner.start()
        self.addCleanup(scanner.stop)
        self.gateway = FakeGateway({})
        self.addCleanup(self.gateway.close)

    def models(self, order, limits=None, **extra):
        value = {"schema": 1, "gateway": {"url": self.gateway.url, "key_file": str(self.key)},
                 "fallback": {"model": "claude-haiku-5-5", "daily_usd": 1.0},
                 "models": {name: {"backend": "gateway", "provider": name.split("/")[0], "measured": {"date": "2026-11-29"}} for name in order},
                 "tasks": {"review": {"purpose": "first-pass review", "order": order}, "summary": {"purpose": "summaries", "order": order}}}
        for name, limit in (limits or {}).items():
            value["models"][name]["limit"] = limit
        value["models"]["claude-haiku-5-5"] = {"backend": "claude", "provider": "anthropic", "measured": {"date": "2026-11-29"}}
        value.update(extra)
        path = self.base / "models.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def project(self, mode="personal"):  # None: an install from before data modes
        root = self.base / "project"
        (root / ".agf/history").mkdir(parents=True, exist_ok=True)
        manifest = {"version": 2}
        if mode:
            manifest["data_mode"] = mode
        (root / ".agf/manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        git(root, "init", "-q")
        return root

    # Gitleaks besides the built-in rules (2026-12-15, item 4 of studies/records/inventory-2026-12-15.md)
    def test_an_answer_that_stopped_at_the_limit_is_not_an_answer(self):
        """2026-12-25: it was passed on as if it were complete; LiteLLM's own routing does the same."""
        self.gateway.behaviour["openrouter/a:free"] = (200, "cut off in the mid")
        report = ask.run_ask("review", [], "Review this.", self.project(), models_path=self.models(["openrouter/a:free", "openrouter/c:free"]))
        self.assertEqual((report["model"], report["text"]), ("openrouter/c:free", "fake answer"))
        self.assertIn("cut off at the model's limit", report["attempts"][0]["error"])

    def test_the_version_of_the_gateway_is_read_from_the_gateway(self):
        page = {"info": {"title": "LiteLLM", "version": "1.107.0"}}

        class Answer(io.BytesIO):
            pass
        with mock.patch.object(ask.urllib.request, "urlopen", return_value=Answer(json.dumps(page).encode())) as opened, mock.patch.object(ask.alerts, "before_use", return_value={}) as news:
            ask._news({"url": "http://127.0.0.1:4000/v1/chat/completions", "tool": "LiteLLM"}, "commercial")
        self.assertEqual((opened.call_args.args[0], news.call_args.args), ("http://127.0.0.1:4000/openapi.json", ("LiteLLM", "1.107.0", True)))
        with mock.patch.object(ask.urllib.request, "urlopen", side_effect=OSError), mock.patch.object(ask.alerts, "before_use", return_value={}) as news:
            ask._news({"url": "http://127.0.0.1:4000/v1/chat/completions", "tool": "LiteLLM"}, "personal")
        self.assertEqual(news.call_args.args, ("LiteLLM", None, False))

    def test_gitleaks_stops_what_the_built_in_rules_miss(self):
        root = self.project()
        (root / "notes.md").write_text("The old key was in the deploy notes.\n", encoding="utf-8")
        seen = {}

        def scanner(tool, folder, strict=False):
            texts = sorted(path.read_text(encoding="utf-8") for path in folder.iterdir())
            seen.update(tool=tool, strict=strict, texts=texts, mode=oct(folder.stat().st_mode & 0o777))
            first = sorted(folder.iterdir())[0].name
            return {"status": "ran", "findings": [{"tool": "gitleaks", "level": "BLOCK", "rule": "stripe-access-token", "path": first, "line": 1}]}
        with mock.patch.object(ask, "gitleaks_check", lambda texts: ask._gitleaks(texts, scanner)):
            report = ask.run_ask("review", [root / "notes.md"], "Review this.", root, models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(report["_exit_code"], 5)
        self.assertIn("stripe-access-token", report["blocked"][0]["reason"])
        self.assertEqual(report["blocked"][0]["file"], str(root / "notes.md"))
        self.assertEqual((seen["tool"], seen["strict"]), ("gitleaks", True))
        self.assertEqual(seen["texts"], ["Review this.", "notes.md\nThe old key was in the deploy notes.\n"], "the prompt and the name are scanned too")
        if os.name == "posix":
            self.assertEqual(seen["mode"], "0o700")
        self.assertEqual(self.gateway.calls, [], "nothing was sent")

    def test_file_names_are_scanned_too(self):
        # Codex review 2026-12-15: names go out with the contents (headers, the split index), but only contents were scanned.
        root = self.project()
        token = "ghp_" + "b" * 36
        (root / f"notes-{token}.md").write_text("harmless\n", encoding="utf-8")
        report = ask.run_ask("review", [root / f"notes-{token}.md"], "Review this.", root, models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(report["_exit_code"], 5, "the built-in rules see the name")
        seen = []

        def scanner(tool, folder, strict=False):
            seen.extend(path.read_text(encoding="utf-8") for path in folder.iterdir())
            return {"status": "ran", "findings": []}
        (root / "plain.md").write_text("harmless\n", encoding="utf-8")
        with mock.patch.object(ask, "gitleaks_check", lambda texts: ask._gitleaks(texts, scanner)):
            ask.run_ask("review", [root / "plain.md"], "Review this.", root, models_path=self.models(["openrouter/a:free"]))
        self.assertTrue(any(text.startswith("plain.md\n") for text in seen), seen)

    def test_without_gitleaks_the_built_in_rules_decide_and_the_report_says_so(self):
        root = self.project()
        unavailable = lambda tool, folder, strict=False: {"status": "unavailable", "reason": "docker not found"}
        with mock.patch.object(ask, "gitleaks_check", lambda texts: ask._gitleaks(texts, unavailable)):
            report = ask.run_ask("review", [], "Review this.", root, models_path=self.models(["openrouter/a:free"]))
        self.assertTrue(report["ok"], report.get("summary"))
        self.assertIn("docker not found", report["secret_scan"])
        self.assertIn("built-in rules", report["secret_scan"])

    @unittest.skipUnless(shutil.which("docker"), "needs Docker and the pinned Gitleaks image")
    def test_the_real_gitleaks_catches_a_token_the_built_in_rules_miss(self):
        token = "sk_" + "live_" + "4eC39HqLyjWDarjtT1zdp7dcQbZ9"  # a fake Stripe key, split so this file does not hold one
        self.assertIsNone(ask.scan_text(f"The value was {token} in the old setup."))
        found, status = ask._gitleaks([("note.md", f"The value was {token} in the old setup.\n")])
        if "did not run" in status:
            self.skipTest(status)
        self.assertEqual(status, "built-in rules and Gitleaks")
        self.assertEqual([item["file"] for item in found], ["note.md"])

    # Data levels
    def test_private_files_are_never_sent(self):
        root = self.project()
        cases = {".env": "A=1\n", "config/.env.local": "A=1\n", "id_rsa": "x\n", "server.pem": "x\n", "aws_credentials.json": "{}\n",
                 "notes.txt": "key = " + "AKIA" + "QYLPMN5HHHFPZAM2" + "\n", "deploy.txt": "-----BEGIN OPENSSH " + "PRIVATE KEY-----\n",
                 "token.txt": "ghp_" + "a" * 36 + "\n", "contact.md": "Mail me at someone@mail.example.tw\n"}
        for name, text in cases.items():
            with self.subTest(name=name):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
                self.assertEqual(ask.classify(path, root)[0], "private")

    def test_files_under_the_users_own_settings_are_private(self):
        for path in [Path.home() / ".ssh/config", Path.home() / ".claude/projects/x.jsonl", Path.home() / ".config/agf/litellm.env"]:
            with self.subTest(path=path):
                self.assertEqual(ask.classify(path, path.parent, read=False)[0], "private")

    def test_a_pushed_file_in_a_public_repo_is_public_and_a_changed_one_is_project(self):
        upstream = self.base / "upstream.git"
        git(self.base, "init", "-q", "--bare", str(upstream))
        root = self.project()
        (root / "app.py").write_text("print(1)\n", encoding="utf-8")
        git(root, "add", "app.py")
        git(root, "commit", "-q", "-m", "x")
        git(root, "remote", "add", "origin", str(upstream))
        git(root, "push", "-q", "-u", "origin", "HEAD")
        with mock.patch.dict(os.environ, {"AGF_ASK_VISIBILITY": "public"}):
            self.assertEqual(ask.classify(root / "app.py", root)[0], "public")
            (root / "app.py").write_text("print(2)\n", encoding="utf-8")
            self.assertEqual(ask.classify(root / "app.py", root)[0], "project")
        git(root, "checkout", "-q", "--", "app.py")
        self.assertEqual(ask.classify(root / "app.py", root)[0], "project", "a repository not known to be public is project data")

    # Modes
    def test_personal_mode_sends_project_data_and_commercial_mode_does_not(self):
        self.assertTrue(ask.allowed("project", "personal", "openrouter"))
        self.assertFalse(ask.allowed("project", "commercial", "openrouter"))
        self.assertTrue(ask.allowed("project", "commercial", "anthropic"), "the host's own provider already sees the project")
        self.assertTrue(ask.allowed("public", "commercial", "gemini"))
        for mode in ("personal", "commercial"):
            self.assertFalse(ask.allowed("private", mode, "anthropic"))

    def test_the_mode_comes_from_the_project_manifest_and_defaults_to_personal(self):
        self.assertEqual(ask.mode_of(self.project("commercial")), "commercial")
        self.assertEqual(ask.mode_of(self.project()), "personal")
        self.assertEqual(ask.mode_of(self.base / "nowhere"), "personal")
        with self.assertRaises(AgfError):
            ask.run_ask("review", [], "x", self.project("off"), models_path=self.models(["openrouter/a:free"]))

    # The model order
    def test_the_first_model_that_answers_is_used_and_failures_move_on(self):
        self.gateway.behaviour.update({"openrouter/a:free": (429, "rate limited"), "gemini/b": (503, "overloaded")})
        report = ask.run_ask("review", [], "Review this.", self.project(), models_path=self.models(["openrouter/a:free", "gemini/b", "openrouter/c:free"]))
        self.assertEqual(report["model"], "openrouter/c:free")
        self.assertEqual([item["model"] for item in report["attempts"]], ["openrouter/a:free", "gemini/b", "openrouter/c:free"])
        self.assertEqual(self.gateway.calls[-1]["auth"], "Bearer sk-test-key")
        self.assertTrue(self.gateway.calls[-1]["body"].get("disable_fallbacks"))

    def test_workers_ai_models_get_room_for_an_answer(self):
        # 2026-12-04: Workers AI stops at 256 output tokens unless told otherwise, so gpt-oss spent them on
        # reasoning and every answer came back empty. Other providers keep their own defaults.
        report = ask.run_ask("review", [], "Review this.", self.project(), models_path=self.models(["cloudflare/@cf/x/y", "openrouter/c:free"]))
        self.assertEqual(report["model"], "cloudflare/@cf/x/y")
        self.assertEqual(self.gateway.calls[-1]["body"]["max_tokens"], ask.CLOUDFLARE_MAX_TOKENS)
        ask.run_ask("review", [], "Review this.", self.project(), models_path=self.models(["openrouter/c:free"]))
        self.assertNotIn("max_tokens", self.gateway.calls[-1]["body"])

    def test_only_free_openrouter_models_are_allowed(self):
        with self.assertRaises(AgfError):
            ask.load_models(self.models(["openrouter/paid-model"]))
        with self.assertRaises(AgfError):
            ask.run_ask("review", [], "x", self.project(), models_path=self.models(["openrouter/a:free"]), model="openrouter/paid-model")

    def test_a_key_file_others_can_read_is_refused(self):
        if os.name == "nt":
            self.skipTest("POSIX file modes")
        self.key.chmod(0o644)
        report = ask.run_ask("review", [], "x", self.project(), models_path=self.models(["openrouter/a:free"]), fallback=False)
        self.assertFalse(report["ok"])
        self.assertIn("readable by others", report["attempts"][0]["error"])
        self.assertEqual(self.gateway.calls, [])

    def test_when_every_free_model_fails_haiku_answers_within_the_daily_cap(self):
        self.gateway.behaviour.update({"openrouter/a:free": (429, "limit")})
        answer = {"ok": True, "text": "haiku answer", "cost_usd": 0.2, "tokens": {}}
        with mock.patch.object(ask, "call_claude", return_value=answer) as claude:
            reports = [ask.run_ask("review", [], "x", self.project(), models_path=self.models(["openrouter/a:free"])) for _ in range(5)]
        self.assertEqual([report["model"] for report in reports[:4]], ["claude-haiku-5-5"] * 4)
        self.assertFalse(reports[4]["ok"], "0.8 USD spent; the next call could pass the 1 USD cap")
        self.assertIn("daily cap", reports[4]["attempts"][-1]["error"])
        self.assertEqual(claude.call_count, 4)
        self.assertAlmostEqual(ask.spent_today(), 0.8)

    def test_a_review_answered_by_the_fallback_says_it_may_be_the_same_family(self):
        # 2026-12-12: the gateway had stopped, Haiku answered, and the review was first taken for one by another family.
        self.gateway.behaviour.update({"openrouter/a:free": (429, "limit")})
        answer = {"ok": True, "text": "haiku answer", "cost_usd": 0.01, "tokens": {}}
        with mock.patch.object(ask, "call_claude", return_value=answer):
            review = ask.run_ask("review", [], "x", self.project(), models_path=self.models(["openrouter/a:free"]))
            summary = ask.run_ask("summary", [], "x", self.project(), models_path=self.models(["openrouter/a:free"]))
            chosen = ask.run_ask("review", [], "x", self.project(), models_path=self.models(["openrouter/a:free"]), model="claude-haiku-5-5")
        self.assertEqual(len(review["warnings"]), 1)
        self.assertIn("not a review by another family", review["warnings"][0])
        self.assertIn(review["warnings"][0], review["summary"])
        self.assertNotIn("warnings", summary, "the family matters for a review only")
        self.assertNotIn("warnings", chosen, "the caller named the model")

    def test_an_answer_from_another_family_has_no_warning(self):
        report = ask.run_ask("review", [], "x", self.project(), models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(report["model"], "openrouter/a:free")
        self.assertNotIn("warnings", report)

    def test_a_gateway_that_is_down_is_named_as_the_reason(self):
        models = self.models(["openrouter/a:free", "gemini/b"])
        port = self.gateway.server.server_port
        self.gateway.close()
        held = socket.socket()  # bound and not listening: without it another test running side by side can get this port and answer
        self.addCleanup(held.close)
        held.bind(("127.0.0.1", port))
        answer = {"ok": True, "text": "haiku answer", "cost_usd": 0.01, "tokens": {}}
        with mock.patch.object(ask, "call_claude", return_value=answer):
            fell_back = ask.run_ask("summary", [], "x", self.project(), models_path=models)
        nobody = ask.run_ask("review", [], "x", self.project(), models_path=models, fallback=False)
        for report in (fell_back, nobody):
            self.assertIn("gateway", report["warnings"][0])
            self.assertIn("did not answer", report["warnings"][0])
            self.assertIn(report["warnings"][0], report["summary"])

    def test_split_warns_when_the_fallback_answered_a_piece(self):
        root = self.project()
        (root / "change.patch").write_text("".join(diff_section(f"m{number}.py", [f"f{number}"], 150) for number in range(3)), encoding="utf-8")
        self.gateway.behaviour["groq/small"] = (503, "high demand")
        answers = [{"ok": False, "error": "claude: timed out", "cost_usd": 0.0}] + [{"ok": True, "text": "ok", "cost_usd": 0.0, "tokens": {}}] * 3
        with mock.patch.object(ask, "call_claude", side_effect=answers):
            report = ask.run_ask("review", [str(root / "change.patch")], "List real defects.", root,
                                 models_path=self.models(["groq/small"], {"groq/small": {"tokens": 4000, "per": "request"}}), split=True)
        self.assertEqual(report["split"]["pieces"], 3)
        self.assertIn("3 of 3 pieces", report["warnings"][0])

    def test_a_spend_grant_raises_the_daily_cap_to_its_amount(self):
        # 2026-12-06: the user's spend grant (sudo agf-grant add <project> spend 6h 30) lets a round spend up to its amount.
        self.gateway.behaviour.update({"openrouter/a:free": (429, "limit")})
        answer = {"ok": True, "text": "haiku answer", "cost_usd": 0.2, "tokens": {}}
        root = self.project()
        with mock.patch.object(ask, "call_claude", return_value=answer) as claude, \
                mock.patch.object(ask.grants, "spend_cap", lambda project, session=None: 2.0 if Path(project) == root.resolve() else None):
            reports = [ask.run_ask("review", [], "x", root, models_path=self.models(["openrouter/a:free"])) for _ in range(10)]
        self.assertTrue(all(report["ok"] for report in reports[:9]), "1.8 USD stays inside the 2 USD grant (the daily cap is 1 USD)")
        self.assertFalse(reports[9]["ok"], "1.8 spent plus the 0.25 reserve would pass 2 USD")
        self.assertEqual(claude.call_count, 9)

    def test_project_data_is_not_sent_to_free_models_in_commercial_mode(self):
        root = self.project("commercial")
        (root / "draft.md").write_text("an unpublished plan\n", encoding="utf-8")
        with mock.patch.object(ask, "call_claude", return_value={"ok": True, "text": "ok", "cost_usd": 0.01, "tokens": {}}):
            report = ask.run_ask("review", [root / "draft.md"], "Check it.", root, models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(self.gateway.calls, [])
        self.assertEqual(report["model"], "claude-haiku-5-5")
        self.assertIn("commercial", report["attempts"][0]["error"])

    def test_private_data_stops_the_whole_call(self):
        root = self.project()
        (root / ".env").write_text("TOKEN=x\n", encoding="utf-8")
        report = ask.run_ask("review", [root / ".env"], "Check it.", root, models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(report["_exit_code"], 5)
        self.assertEqual(self.gateway.calls, [])

    def test_events_record_the_call_but_not_its_content(self):
        root = self.project()
        ask.run_ask("review", [], "SECRET-PROMPT-TEXT", root, models_path=self.models(["openrouter/a:free"]))
        events = (root / ".agf/history/events.jsonl").read_text(encoding="utf-8")
        self.assertIn('"kind": "ask"', events)
        self.assertNotIn("SECRET-PROMPT-TEXT", events)
        self.assertNotIn("fake answer", events)

    def test_addresses_that_belong_to_nobody_are_not_personal_data(self):
        for text in ("write to someone@example.com", "x@mail.example.org, y@example.invalid", "git@github.com:owner/repo.git", "a@b.test"):
            with self.subTest(text=text):
                self.assertIsNone(ask.personal(text))
        for name, host in (("wang", "example.com.tw"), ("wang", "myexample.com"), ("wang", "mail.tw"), ("digit", "github.com"), ("git.wang", "mail.tw"), ("wang", "test.com")):
            with self.subTest(host=host):
                self.assertIn("e-mail", ask.personal(f"git@github.com and {name}@{host}") or "")

    def test_codex_runs_read_only_through_its_cli(self):
        if os.name == "nt":
            self.skipTest("the fake codex is a POSIX script")
        fake = self.base / "codex"
        fake.write_text("#!/bin/sh\nout=''\nwhile [ $# -gt 0 ]; do case \"$1\" in -o|--output-last-message) out=$2; shift;; esac; shift; done\n"
                        "printf 'codex says hi' > \"$out\"\n", encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        with mock.patch.dict(os.environ, {"AGF_CODEX": str(fake)}):
            result = ask.call_codex("x", 30)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["text"], "codex says hi")
        self.assertIn("read-only", " ".join(result["argv"]))
        self.assertNotIn("-m", result["argv"])
        with mock.patch.dict(os.environ, {"AGF_CODEX": str(fake)}):
            named = ask.call_codex("x", 30, "gpt-x")["argv"]
        self.assertEqual(named[named.index("-m") + 1], "gpt-x")  # evals/models/run.py measured the default under another name

    # Findings of the Phase 5 independent review (2026-12-04), each reproduced before the fix.
    def test_review_the_mode_is_found_from_a_subfolder_of_the_project(self):
        root = self.project("off")
        (root / "src").mkdir()
        self.assertEqual(ask.mode_of(root / "src"), "off")
        with self.assertRaises(AgfError):
            ask.run_ask("review", [], "x", root / "src", models_path=self.models(["openrouter/a:free"]))

    def test_review_a_manifest_without_a_usable_mode_sends_nothing(self):
        root = self.project(None)  # an install from before data modes: no data_mode
        self.assertEqual(ask.mode_of(root), "off")
        for broken in ("{not json", json.dumps({"version": 2, "data_mode": ["personal"]}), json.dumps({"version": 2, "data_mode": "open"})):
            (root / ".agf/manifest.json").write_text(broken, encoding="utf-8")
            self.assertEqual(ask.mode_of(root), "off", broken)
        self.assertEqual(ask.mode_of(self.base / "no-project"), "personal", "without any manifest the user's default applies")

    def test_review_public_means_pushed_to_origin_not_any_upstream(self):
        upstream, fork = self.base / "upstream.git", self.base / "fork.git"
        git(self.base, "init", "-q", "--bare", str(upstream))
        git(self.base, "init", "-q", "--bare", str(fork))
        root = self.project("personal")
        (root / "app.py").write_text("print(1)\n", encoding="utf-8")
        git(root, "add", "app.py")
        git(root, "commit", "-q", "-m", "x")
        git(root, "remote", "add", "origin", str(upstream))
        git(root, "remote", "add", "fork", str(fork))
        git(root, "push", "-q", "fork", "HEAD:feat")
        git(root, "fetch", "-q", "fork")
        git(root, "branch", "-q", "--set-upstream-to=fork/feat")
        with mock.patch.dict(os.environ, {"AGF_ASK_VISIBILITY": "public"}):
            self.assertEqual(ask.classify(root / "app.py", root)[0], "project", "tracking a fork is not being on the public origin")
            git(root, "branch", "-q", "side")
            git(root, "branch", "-q", "--set-upstream-to=side")
            self.assertEqual(ask.classify(root / "app.py", root)[0], "project", "a local upstream is not a push")

    def test_review_unquoted_secrets_env_style_names_and_binary_files_are_private(self):
        root = self.project("personal")
        fake = "".join(chr(ord("a") + n % 26) for n in range(20))  # built at run time so the test file does not look like a secret
        cases = {"cfg.txt": f"password = {fake[:7]}\n", "env.txt": f"API_KEY={fake}\n", "sh.txt": f"export TOKEN={fake}\n",
                 "settings.yml": f"db_password: {fake[:11]}\n", ".envrc": "x\n", "prod.env": "x\n", "id_rsa_backup": "x\n"}
        for name, text in cases.items():
            with self.subTest(name=name):
                (root / name).write_text(text, encoding="utf-8")
                self.assertEqual(ask.classify(root / name, root)[0], "private")
        (root / "wide.txt").write_bytes(("AKIA" + "QYLPMN5HHHFPZAM2").encode("utf-16"))
        self.assertEqual(ask.classify(root / "wide.txt", root)[0], "private")
        (root / "code.py").write_text("password = getpass()\ntoken = request.headers['x']\n", encoding="utf-8")
        self.assertEqual(ask.classify(root / "code.py", root)[0], "project", "reading a secret at run time is not a secret")

    @unittest.skipUnless(os.name == "posix", "file owners and modes")
    def test_the_users_own_temporary_folder_is_not_a_system_path(self):
        # 2026-12-15: on macOS the temporary folder is /var/folders/.../T (really /private/var/...), so every file there,
        # the tests' projects included, counted as a system file; Linux's /tmp never did.
        system = self.base / "var"
        own = system / "folders" / "T"
        own.mkdir(parents=True)
        os.chmod(own, 0o700)
        (own / "change.diff").write_text("a change\n", encoding="utf-8")
        (system / "log.txt").write_text("a system log\n", encoding="utf-8")
        layout = mock.patch.object(ask, "MAC_TEMP", ask.re.compile(ask.re.escape(str(own.resolve()))))
        with mock.patch.object(ask, "SYSTEM", (*ask.SYSTEM, str(system))), mock.patch("tempfile.gettempdir", return_value=str(own)), layout, \
                mock.patch.object(ask, "MACOS", True):
            self.assertEqual(ask.classify(own / "change.diff", own)[0], "project")
            self.assertEqual(ask.classify(system / "log.txt", system)[0], "private")
            os.chmod(own, 0o755)  # readable by others: not the user's private temporary folder
            self.assertEqual(ask.classify(own / "change.diff", own)[0], "private")
            os.chmod(own, 0o700)
        # Codex review: TMPDIR pointed at another user-owned 0700 folder under a system path stays private,
        # and on other systems than macOS nothing is exempt.
        with mock.patch.object(ask, "SYSTEM", (*ask.SYSTEM, str(system))), mock.patch("tempfile.gettempdir", return_value=str(own)), \
                mock.patch.object(ask, "MACOS", True):
            self.assertEqual(ask.classify(own / "change.diff", own)[0], "private")
        with mock.patch.object(ask, "SYSTEM", (*ask.SYSTEM, str(system))), mock.patch("tempfile.gettempdir", return_value=str(own)), layout, \
                mock.patch.object(ask, "MACOS", False):
            self.assertEqual(ask.classify(own / "change.diff", own)[0], "private")
        for text, ok in (("/private/var/folders/ab/xyz123/T", True), ("/private/var/folders/ab/xyz123/C", False),
                         ("/private/var/lib/T", False), ("/private/var/folders/ab/T", False)):
            with self.subTest(text=text):
                self.assertEqual(bool(ask.MAC_TEMP.fullmatch(text)), ok)

    def test_review_dotfiles_in_home_system_paths_and_files_outside_the_project_stay_home(self):
        for path in [Path.home() / ".bash_history", Path.home() / ".gitconfig", Path.home() / ".claude.json", Path.home() / ".codex/auth.json",
                     Path("/proc/self/environ"), Path("/etc/hostname")]:
            with self.subTest(path=path):
                self.assertEqual(ask.classify(path, path.parent, read=False)[0], "private")
        root = self.project("personal")
        outside = self.base / "elsewhere.md"
        outside.write_text("unrelated notes\n", encoding="utf-8")
        report = ask.run_ask("review", [outside], "x", root, models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(report["_exit_code"], 5)
        self.assertEqual(self.gateway.calls, [])

    def test_a_folder_without_an_agf_project_sends_its_own_files(self):
        # Found running agf ask in the framework repository itself, which has no manifest: --root is the project then.
        root = self.base / "plain"
        (root / "src").mkdir(parents=True)
        (root / "src/app.py").write_text("print(1)\n", encoding="utf-8")
        report = ask.run_ask("review", [root / "src/app.py"], "Review it.", root, models_path=self.models(["openrouter/a:free"]))
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["level"], "project")
        outside = self.base / "elsewhere.md"
        outside.write_text("notes\n", encoding="utf-8")
        self.assertEqual(ask.run_ask("review", [outside], "x", root, models_path=self.models(["openrouter/a:free"]))["_exit_code"], 5)

    def test_review_the_daily_cap_is_reserved_before_the_call_and_kept_when_the_cost_is_unknown(self):
        self.gateway.behaviour.update({"openrouter/a:free": (429, "limit")})
        timeouts = {"ok": False, "error": "claude: timed out"}
        with mock.patch.object(ask, "call_claude", return_value=timeouts) as claude:
            for _ in range(5):
                ask.run_ask("review", [], "x", self.project(), models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(claude.call_count, 4, "four reservations of 0.25 USD reach the 1 USD cap")
        self.assertAlmostEqual(ask.spent_today(), 1.0)

    def test_review_codex_gets_public_data_only_and_its_prompt_cannot_be_read_as_an_option(self):
        root = self.project("personal")
        self.assertFalse(ask.allowed("project", "personal", "openai"), "codex can read the whole disk, so project data stays home")
        self.assertTrue(ask.allowed("public", "personal", "openai"))
        if os.name == "nt":
            return
        fake = self.base / "codex"
        fake.write_text("#!/bin/sh\nout=''\nwhile [ $# -gt 0 ]; do case \"$1\" in -o) out=$2; shift;; --) shift; printf '%s' \"$1\" > \"$out\"; break;; esac; shift; done\n",
                        encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        with mock.patch.dict(os.environ, {"AGF_CODEX": str(fake)}):
            result = ask.call_codex("--dangerously-bypass-approvals-and-sandbox", 30)
        self.assertEqual(result["text"], "--dangerously-bypass-approvals-and-sandbox", "the prompt comes after --")

    def test_secrets_in_json_and_passphrases_with_spaces_stay_private(self):
        for line in ('{"password": "hunter2hunter2"}', '  "api_key": "abcdefghijklmnop",', '"client_secret": "s3cr3tvalue99"',
                     '"secretKey": "abcdefghijklmnop"', 'password = "correct horse battery staple"', "passphrase: 'correct horse battery staple'"):
            with self.subTest(line=line):
                self.assertIsNotNone(ask.scan_text(line))
        for line in ('password = "Enter your password here"', '"secret": "How to rotate a secret"', '"password": "string"', '"token": {"type": "string"}'):
            with self.subTest(line=line):
                self.assertIsNone(ask.scan_text(line))

    def test_logins_that_have_no_key_name_are_private(self):
        # 2026-12-15: an outside review asked; all of these passed. Built at run time, so this file holds nothing that looks real.
        part = "".join(chr(ord("a") + n % 26) for n in range(24)) + "09"
        for line in ("eyJ" + part + ".eyJ" + part + "." + part, "Authorization: Bearer " + part, "postgres://app:S3cr3t" + "Pw@dbhost:5432/prod",
                     "redis://:S3cr3t" + "Pw@cache/0", "https://hooks.slack" + ".com/services/T0001/B0001/" + part,
                     "https://discord" + ".com/api/webhooks/123456789012/" + part, "use this: api_key = " + part):
            with self.subTest(line=line[:30]):
                self.assertIn("key or password", ask.scan_text(line) or "")
        for line in ("Authorization: Bearer <token>", "Authorization: Bearer YOUR_ACCESS_TOKEN_GOES_HERE", "postgres://user:password@localhost/db",
                     "postgres://${USER}:${PASSWORD}@db/x", "http://localhost:8080/a@b", "git@github.com:o/r.git", "ssh://git@host:22/x", "eyJhbGciOi",
                     "https://hooks.slack.com/services/...", "id = models.AutoField(primary_key=True)",
                     "the API key: required for every call", "cache-key: ${{ hashFiles('**/lock') }}", "sort_key = lambda item: item.name", "`persist-credentials: false`、交接格式比參考清單少了哪些欄位"):
            with self.subTest(line=line):
                self.assertNotIn("key or password", ask.scan_text(line) or "")

    def test_personal_numbers_are_private_and_other_numbers_are_not(self):
        for line in ("card 4111 1111 1111 " + "1111", "5500-0000-0000-" + "0004", "3400000000" + "00009", "ID A1234" + "56789", "F131104" + "093",
                     "手機 0912-345" + "-678", "0912345" + "678", "+886 912 345" + " 678", "call +14155550" + "123"):
            with self.subTest(line=line):
                self.assertIn("personal data", ask.scan_text(line) or "")
        for line in ("4111 1111 1111 " + "1112", "A1234" + "56780", "1734220800123456789", "0.0912345678", "id 20912345678", "sha 4f1234567890123456", "1 + 2345678901",
                     "range 1000000000000000", "0x0912345678", "X123456789012", "2026-12-15 02:25:40", "0912-34-56"):
            with self.subTest(line=line):
                self.assertIsNone(ask.scan_text(line))

    def test_a_folder_nobody_set_up_says_that_the_default_mode_applies(self):
        root = self.base / "plain"
        root.mkdir()
        (root / "app.py").write_text("print(1)\n", encoding="utf-8")
        report = ask.run_ask("review", [root / "app.py"], "x", root, models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(report["data_mode_from"], "default")
        self.assertIn("--data-mode commercial", report["summary"])
        installed = self.project("personal")
        (installed / "app.py").write_text("print(1)\n", encoding="utf-8")
        report = ask.run_ask("review", [installed / "app.py"], "x", installed, models_path=self.models(["openrouter/a:free"]))
        self.assertEqual(report["data_mode_from"], "manifest")
        self.assertNotIn("--data-mode", report["summary"])

    def test_agf_codex_must_name_a_codex_executable(self):
        # Semgrep (2026-12-04): an environment variable chose the program to run.
        for value in ("/bin/sh", "codex", str(self.base / "missing" / "codex")):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"AGF_CODEX": value}):
                result = ask.call_codex("x", 5)
                self.assertFalse(result["ok"])
                self.assertIn("AGF_CODEX", result["error"])

    def test_review_the_measurement_script_uses_the_capped_fallback(self):
        text = (ROOT / "evals/models/run.py").read_text(encoding="utf-8")
        self.assertNotIn("ask.call_claude(", text)
        self.assertIn("ask.call_claude_capped(", text)

    def test_a_model_that_logs_prompts_gets_public_data_only(self):
        # 2026-12-04: OpenRouter's preview models log every prompt.
        path = self.models(["openrouter/logs:free", "openrouter/b:free"])
        value = json.loads(path.read_text(encoding="utf-8"))
        value["models"]["openrouter/logs:free"]["public_only"] = "preview model; the provider logs prompts"
        path.write_text(json.dumps(value), encoding="utf-8")
        report = ask.run_ask("review", [], "Check this unpublished plan.", self.project(), models_path=path)
        self.assertEqual(report["model"], "openrouter/b:free")
        self.assertIn("public data only", report["attempts"][0]["error"])
        self.assertNotIn("openrouter/logs:free", [call["model"] for call in self.gateway.calls])

    def test_the_shipped_models_file_is_valid(self):
        models = ask.load_models()
        for task in ("review", "summary", "quick-check", "check"):
            self.assertIn(task, models["tasks"])
        for task in models["tasks"].values():
            for name in task["order"]:
                self.assertTrue(models["models"][name].get("measured"), f"{name} is ordered without a measurement")
        self.assertEqual(models["models"]["groq/openai/gpt-oss-120b"]["limit"]["tokens"], 8000)

    # Size, time and split reviews (2026-12-06, from a Raft review that waited 45 minutes)
    def test_a_slow_answer_ends_at_the_timeout(self):
        def slow_body(handler):  # headers at once, then one byte every 0.05 s: every socket read succeeds
            handler.send_response(200)
            handler.send_header("Content-Length", "1000")
            handler.end_headers()
            try:
                for _ in range(80):
                    handler.wfile.write(b" ")
                    time.sleep(0.05)
            except OSError:
                pass

        def slow_status(handler):  # even the status line comes a byte at a time
            try:
                for byte in b"HTTP/1.0 200 OK\r\n\r\n":
                    handler.wfile.write(bytes([byte]))
                    time.sleep(0.2)
            except OSError:
                pass

        for name, behaviour in (("openrouter/body:free", slow_body), ("openrouter/status:free", slow_status)):
            with self.subTest(case=name):
                self.gateway.behaviour[name] = behaviour
                started = time.monotonic()
                report = ask.run_ask("review", [], "Review this.", self.project(), models_path=self.models([name]), fallback=False, timeout=1)
                self.assertLess(time.monotonic() - started, 2.5)
                self.assertFalse(report["ok"])
                self.assertRegex(report["attempts"][0]["error"], "deadline|within 1 s")

    def test_the_token_estimate_stays_above_what_groq_counted(self):
        self.assertGreaterEqual(ask.estimate_tokens("x" * 59_000), 16_381)  # 59 KB of Rust and diff, 2026-12-05
        self.assertEqual(ask.estimate_tokens("中文"), 3)

    def test_a_model_whose_limit_is_below_the_input_is_skipped_with_the_reason(self):
        root = self.project()
        (root / "big.py").write_text("value = 1  # a line\n" * 2_400, encoding="utf-8")  # about 16,000 tokens
        limits = {"groq/small": {"tokens": 8000, "per": "minute"}}
        report = ask.run_ask("review", [str(root / "big.py")], "Review this.", root, models_path=self.models(["groq/small", "gemini/large"], limits))
        self.assertEqual(report["model"], "gemini/large")
        self.assertIn("above its limit of 8000 per minute", report["attempts"][0]["error"])
        self.assertEqual([call["model"] for call in self.gateway.calls], ["gemini/large"])
        report = ask.run_ask("review", [str(root / "big.py")], "Review this.", root, models_path=self.models(["groq/small"], limits), fallback=False)
        self.assertFalse(report["ok"])
        self.assertIn("--split", report["summary"])

    def test_split_sends_pieces_that_fit_each_with_the_index_and_joins_the_answers(self):
        root = self.project()
        sections = [diff_section(f"pkg/{name}.py", [f"{name}_read", f"{name}_write", f"{name}_check"], 60) for name in ("store", "vote", "snap")]
        (root / "change.patch").write_text("".join(sections), encoding="utf-8")
        limits = {"groq/small": {"tokens": 4000, "per": "request"}}
        report = ask.run_ask("review", [str(root / "change.patch")], "List real defects.", root,
                             models_path=self.models(["groq/small"], limits), fallback=False, split=True)
        self.assertTrue(report["ok"], report["summary"])
        self.assertEqual(report["split"], {"pieces": 3, "piece_tokens": 4000, "index": "generated (names only)"})
        self.assertEqual(len(self.gateway.calls), 3)
        for number, call in enumerate(self.gateway.calls, 1):
            content = call["body"]["messages"][0]["content"]
            self.assertLessEqual(ask.estimate_tokens(content), 4000)
            self.assertIn(f"This is piece {number} of 3", content)
            self.assertIn("- pkg/vote.py: vote_read, vote_write, vote_check", content)  # every piece knows the whole change
            self.assertEqual(content.count("diff --git"), 1)  # each file section stays whole
        self.assertEqual([item["covers"] for item in report["pieces"]],
                         [["change.patch", "pkg/store.py"], ["change.patch", "pkg/vote.py"], ["change.patch", "pkg/snap.py"]])
        self.assertIn("=== piece 2 of 3 (change.patch, pkg/vote.py), answered by groq/small ===\nfake answer", report["text"])
        self.assertIn("say in the review that the first pass was split", report["summary"])

    def test_split_cuts_a_file_that_alone_does_not_fit_at_hunks_under_its_header(self):
        root = self.project()
        functions = [f"step_{number}" for number in range(10)]
        (root / "change.patch").write_text(diff_section("pkg/big.py", functions, 60), encoding="utf-8")
        limits = {"groq/small": {"tokens": 4000, "per": "request"}}
        report = ask.run_ask("review", [str(root / "change.patch")], "List real defects.", root,
                             models_path=self.models(["groq/small"], limits), fallback=False, split=True)
        self.assertGreater(len(self.gateway.calls), 2)
        seen = []
        for call in self.gateway.calls:
            content = call["body"]["messages"][0]["content"]
            self.assertLessEqual(ask.estimate_tokens(content), 4000)
            self.assertIn("=== change.patch ===\ndiff --git a/pkg/big.py b/pkg/big.py\n--- a/pkg/big.py\n+++ b/pkg/big.py\n@@",
                          content.replace("\r\n", "\n"))  # write_text gives CRLF on Windows; the cut is the same
            seen += re.findall(r"(?m)^\+def (step_\d+)", content)
        self.assertEqual(seen, functions)  # every hunk once, in order
        self.assertTrue(report["ok"])

    def test_split_waits_a_minute_between_pieces_to_a_per_minute_model(self):
        root = self.project()
        (root / "change.patch").write_text("".join(diff_section(f"m{number}.py", [f"f{number}"], 150) for number in range(3)), encoding="utf-8")
        limits = {"groq/small": {"tokens": 4000, "per": "minute"}}
        # A clock that only moves when the code waits: a slow machine (GitHub's Windows runner, 2026-12-18) spent over
        # 5 s between pieces, so the wait came out under 55 s and the bounds below failed for a reason unrelated to pacing.
        clock = [1000.0]
        sleep = mock.Mock(side_effect=lambda seconds: clock.__setitem__(0, clock[0] + seconds))
        fake_time = types.SimpleNamespace(monotonic=lambda: clock[0], time=time.time, sleep=sleep)
        with mock.patch.object(ask, "time", fake_time):
            report = ask.run_ask("review", [str(root / "change.patch")], "", root, models_path=self.models(["groq/small"], limits),
                                 fallback=False, split=True)
        self.assertEqual(report["split"]["pieces"], 3)
        self.assertEqual(len(sleep.call_args_list), 2)
        self.assertTrue(all(55 < call.args[0] <= 60 for call in sleep.call_args_list))

    def test_split_uses_a_given_index_and_a_private_one_stops_the_call(self):
        root = self.project()
        (root / "change.patch").write_text(diff_section("pkg/a.py", ["alpha"], 300), encoding="utf-8")  # about 4,500 tokens
        (root / "index.md").write_text("- pkg/a.py: alpha checks the vote count\n- pkg/b.py: beta stores the term", encoding="utf-8")
        models = self.models(["groq/small"], {"groq/small": {"tokens": 4000, "per": "request"}})
        report = ask.run_ask("review", [str(root / "change.patch")], "", root, models_path=models, fallback=False,
                             split=True, index=str(root / "index.md"))
        self.assertEqual(report["split"]["index"], "given")
        self.assertIn("beta stores the term", self.gateway.calls[-1]["body"]["messages"][0]["content"])
        sent = len(self.gateway.calls)
        (root / "index.md").write_text("api_key = 'abcdefghijklmnopqrstu'\n", encoding="utf-8")
        report = ask.run_ask("review", [str(root / "change.patch")], "", root, models_path=models, fallback=False,
                             split=True, index=str(root / "index.md"))
        self.assertEqual(report["_exit_code"], 5)
        self.assertEqual(len(self.gateway.calls), sent)

    def test_split_dry_run_sends_nothing_and_says_how_many_pieces(self):
        root = self.project()
        (root / "change.patch").write_text("".join(diff_section(f"m{number}.py", [f"f{number}"], 150) for number in range(3)), encoding="utf-8")
        limits = {"groq/small": {"tokens": 4000, "per": "request"}}
        report = ask.run_ask("review", [str(root / "change.patch")], "", root, models_path=self.models(["groq/small"], limits),
                             fallback=False, split=True, dry_run=True)
        self.assertEqual(self.gateway.calls, [])
        self.assertIn("No model can take the whole change", report["summary"])
        self.assertIn("would go in 3 piece(s)", report["summary"])
        report = ask.run_ask("review", [str(root / "change.patch")], "", root, models_path=self.models(["groq/small", "gemini/large"], limits),
                             fallback=False, split=True, dry_run=True)
        self.assertEqual(self.gateway.calls, [])
        self.assertIn("would go first to gemini/large, and into 3 piece(s) only if no model answers it", report["summary"])

    def test_split_sends_the_whole_change_when_a_model_takes_it(self):
        # Z9 (2026-12-12): pieces led models to report code from other pieces as missing; a model that sees it all does not.
        root = self.project()
        (root / "change.patch").write_text("".join(diff_section(f"m{number}.py", [f"f{number}"], 150) for number in range(3)), encoding="utf-8")
        limits = {"groq/small": {"tokens": 4000, "per": "request"}}
        report = ask.run_ask("review", [str(root / "change.patch")], "List real defects.", root,
                             models_path=self.models(["groq/small", "gemini/large"], limits), fallback=False, split=True)
        self.assertTrue(report["ok"])
        self.assertEqual(report["model"], "gemini/large")
        self.assertEqual(report["split"], {"pieces": 0, "sent_whole": True})
        self.assertIn("above its limit", report["attempts"][0]["error"])
        self.assertEqual([call["model"] for call in self.gateway.calls], ["gemini/large"])
        content = self.gateway.calls[0]["body"]["messages"][0]["content"]
        self.assertNotIn("This is piece", content)
        self.assertEqual(content.count("diff --git"), 3)
        self.assertIn("the whole change was sent, not split", report["summary"])

    def test_split_cuts_the_change_only_when_no_model_answers_it_whole(self):
        root = self.project()
        (root / "change.patch").write_text("".join(diff_section(f"m{number}.py", [f"f{number}"], 150) for number in range(3)), encoding="utf-8")
        self.gateway.behaviour["gemini/large"] = (503, "This model is currently experiencing high demand.")
        limits = {"groq/small": {"tokens": 4000, "per": "request"}}
        report = ask.run_ask("review", [str(root / "change.patch")], "List real defects.", root,
                             models_path=self.models(["groq/small", "gemini/large"], limits), fallback=False, split=True)
        self.assertTrue(report["ok"], report["summary"])
        self.assertEqual(report["split"]["pieces"], 3)
        self.assertEqual([attempt["piece"] for attempt in report["attempts"][:2]], ["whole", "whole"])
        self.assertIn("http 503", report["attempts"][1]["error"])
        self.assertEqual([call["model"] for call in self.gateway.calls], ["gemini/large", "groq/small", "groq/small", "groq/small"])
        self.assertTrue(report["summary"].startswith("No model answered the whole change"))

    def test_split_refuses_what_it_cannot_do(self):
        root = self.project()
        (root / "change.patch").write_text(diff_section("pkg/a.py", ["alpha"], 5), encoding="utf-8")
        (root / "index.md").write_text("- x\n" * 3000, encoding="utf-8")
        cases = [({"task": "summary", "split": True, "piece_tokens": 4000}, "--split is for --task review"),
                 ({"index": str(root / "index.md")}, "go with --split"),
                 ({"split": True}, "needs --piece-tokens"),  # no model records a limit
                 ({"split": True, "piece_tokens": 0}, "positive"),
                 ({"split": True, "piece_tokens": 2000, "index": str(root / "index.md")}, "shorten them")]
        for options, message in cases:
            with self.subTest(options=options):
                task = options.pop("task", "review")
                with self.assertRaisesRegex(AgfError, message):
                    ask.run_ask(task, [str(root / "change.patch")], "", root, models_path=self.models(["groq/small"]), fallback=False, **options)
        self.assertEqual(self.gateway.calls, [])

    def test_the_index_reads_hunk_headers_and_changed_definitions(self):
        change = ("diff --git a/src/log.rs b/src/log.rs\n--- a/src/log.rs\n+++ b/src/log.rs\n@@ -1,3 +1,4 @@ impl Log {\n"
                  "+    pub(crate) async fn append(&mut self) {}\n@@ -20,2 +21,2 @@ fn truncate(&mut self) {\n-    old();\n+    new();\n"
                  "diff --git a/drv/ring.c b/drv/ring.c\n--- a/drv/ring.c\n+++ b/drv/ring.c\n@@ -5,1 +5,4 @@ static int ring_init(struct ring *r)\n"
                  "+static struct ring *ring_alloc(size_t size,\n+\tif (size == 0)\n+\treturn foo(size);\n"
                  "diff --git a/old.py b/old.py\n--- a/old.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-def gone():\n-    pass\n")
        index = ask.build_index([("change.patch", change)])
        self.assertIn("- src/log.rs: Log, append, truncate", index)
        self.assertIn("- drv/ring.c: ring_init, ring_alloc", index)
        self.assertIn("- old.py: gone", index)
        self.assertIn("- notes.py: helper", ask.build_index([("notes.py", "import os\n\ndef helper():\n    return os.sep\n")]))

    def test_the_index_has_one_row_per_file_however_the_change_is_cut(self):
        # 2026-12-07: pieces cut from one diff repeat a file's header in every section; the index listed the file once
        # per section, tripled in size and pushed pieces of the Raft S17 review past Groq's limit.
        section = lambda name: f"diff --git a/src/core.rs b/src/core.rs\n--- a/src/core.rs\n+++ b/src/core.rs\n@@ -1 +1 @@ impl Core {{\n+    fn {name}(&self) {{}}\n"
        index = ask.build_index([("core-1.patch", section("vote") + section("append")), ("core-2.patch", section("vote"))])
        self.assertEqual(index.splitlines()[1:], ["- src/core.rs: Core, vote, append"])

    def test_a_limit_must_name_tokens_and_a_period(self):
        for limit in ({"tokens": 8000}, {"tokens": "8000", "per": "minute"}, {"tokens": 0, "per": "request"}, {"tokens": True, "per": "minute"}):
            with self.subTest(limit=limit), self.assertRaisesRegex(AgfError, "limit"):
                ask.load_models(self.models(["groq/small"], {"groq/small": limit}))

    # Token counts are not secrets, and nothing else got through (the user's rule, 2026-12-06)
    def test_a_token_count_line_passes_and_every_other_secret_line_still_stops_the_file(self):
        passes = ["CLOUDFLARE_MAX_TOKENS = 4096", "max_tokens: 8000", "TOKEN_LIMIT=8000", "TOKENS_PER_MINUTE=8000",
                  "max_output_tokens = 4096", "maxTokens: 4096", 'export MAX_TOKENS="4096"']
        stops = ["PASSWORD=12345678", "API_TOKEN=12345", "ACCESS_TOKEN=1234567", "GITHUB_TOKEN=ghp_abcdefghijklmnop",
                 "MAX_TOKENS=sk-abcdef", "MAX_TOKENS=12345678", "TOKEN=123456", "AUTH_MAX_TOKENS=4096", "PER_USER_TOKEN=123456",
                 "SESSION_TOKEN_LIMIT=4096", "max_tokens: 4096\nDB_PASSWORD=hunter22", 'MAX_TOKENS = "ghp_' + "a" * 36 + '"']
        for line in passes:
            with self.subTest(passes=line):
                self.assertIsNone(ask.scan_text(line))
        for line in stops:
            with self.subTest(stops=line):
                self.assertIsNotNone(ask.scan_text(line))
        root = self.project()
        (root / "settings.py").write_text("MAX_TOKENS = 4096\nAPI_TOKEN = 123456\n", encoding="utf-8")
        self.assertEqual(ask.classify(root / "settings.py", root)[0], "private")  # one real match stops the whole file
        self.assertNotEqual(ask.classify(ROOT / "agf" / "ask.py", ROOT)[0], "private")  # the module itself can be reviewed

    # A switch is not a key: `vf_token = true;` kept a published kernel file from review (the user's rule, 2026-12-23)
    def test_a_line_whose_value_is_true_false_or_null_passes_and_nothing_else_does(self):
        for line in ("vf_token = true;", "\t\t\t\tvf_token = true;", "use_api_key: false", "token = NULL;", '"password": null,', "KEEP_SECRET=True", 'export USE_TOKEN="false"'):
            with self.subTest(passes=line):
                self.assertIsNone(ask.scan_text(line))
        for line in ("PASSWORD=true1", "TOKEN=trueblue", "SECRET=nullable", "api_key = none1234", "PASSWORD=true;false", "token = true;\nDB_PASSWORD=hunter22",
                     "DB_PASSWORD=hunter22\ntoken = true;", "PASSWORD=12345678", "PASSWORD=None"):
            with self.subTest(stops=line):
                self.assertIsNotNone(ask.scan_text(line))

    def test_the_lines_of_a_key_are_named_wherever_it_stands(self):
        for text, lines in (("a\n\n\nDB_PASSWORD=hunter22\nb\n", [4]), ("a\npassword:\n  hunter22\n", [2, 3]), ("TOKEN=true\nMAX_TOKENS=4096\n", []),
                            ("API_TOKEN=123456\nx\nDB_PASSWORD=hunter22", [1, 3])):
            with self.subTest(text):
                self.assertEqual((ask.secret_lines(text), ask.looks_secret(text)), (lines, bool(lines)))

    # The total deadline (2026-12-06): stalled models used to wait 300 s each. Eight of them would take 8 s here, so a busy
    # computer cannot be mistaken for a missing deadline.
    def test_the_total_deadline_stops_trying_further_models(self):
        def silent(handler):
            time.sleep(3)

        order = [f"openrouter/{letter}:free" for letter in "abcdefgh"]
        for name in order:
            self.gateway.behaviour[name] = silent
        started = time.monotonic()
        report = ask.run_ask("review", [], "Review this.", self.project(), models_path=self.models(order), fallback=False,
                             timeout=1, deadline=2)
        self.assertLess(time.monotonic() - started, 6)
        self.assertFalse(report["ok"])
        self.assertTrue(report["deadline_reached"])
        self.assertEqual(report["attempts"][-1]["error"], "not tried: the total deadline of 2 s was reached")
        self.assertIn("total deadline of 2 s was reached", report["summary"])
        self.assertEqual(len(self.gateway.calls), 2)

    def test_the_total_deadline_is_not_rounded_up(self):
        def silent(handler):
            time.sleep(3)

        self.gateway.behaviour["openrouter/a:free"] = silent
        started = time.monotonic()
        report = ask.run_ask("review", [], "Review this.", self.project(), models_path=self.models(["openrouter/a:free"]), fallback=False,
                             timeout=300, deadline=0.5)
        self.assertRegex(report["attempts"][0]["error"], r"within 0\.\d+ s")  # the model got the 0.5 s left, not a whole second
        self.assertLess(time.monotonic() - started, 2.5)  # and did not run on to its 3 s; a busy computer may add a second

    def test_the_total_deadline_also_stops_pieces_and_the_minute_waits(self):
        root = self.project()
        (root / "change.patch").write_text("".join(diff_section(f"m{number}.py", [f"f{number}"], 150) for number in range(3)), encoding="utf-8")
        limits = {"groq/small": {"tokens": 4000, "per": "minute"}}
        report = ask.run_ask("review", [str(root / "change.patch")], "", root, models_path=self.models(["groq/small"], limits),
                             fallback=False, split=True, deadline=30)
        self.assertEqual([item["ok"] for item in report["pieces"]], [True, False, False])  # the next piece would wait 60 s
        self.assertEqual(report["attempts"][0]["piece"], "whole")  # the whole change is above the limit: skipped, not sent
        self.assertIn("before its per-minute limit allowed the next piece", report["attempts"][2]["error"])
        self.assertEqual(len(self.gateway.calls), 1)
        for bad in (0, -5):
            with self.subTest(deadline=bad), self.assertRaisesRegex(AgfError, "deadline"):
                ask.run_ask("review", [], "x", root, models_path=self.models(["groq/small"]), deadline=bad)


def diff_section(path, functions, lines):
    """One file of a unified diff: a hunk per function, each adding the function and lines of filler (about 15 tokens each)."""
    out = [f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}"]
    for number, name in enumerate(functions):
        out += [f"@@ -{number * 100 + 1},1 +{number * 100 + 1},{lines + 1} @@", f"+def {name}(value):"]
        out += [f"+    total_{line} = value + {line}  # filler for the size" for line in range(lines)]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    unittest.main()
