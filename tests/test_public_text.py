"""What anyone can read on GitHub says nothing about the person who publishes it.

Names of projects that are not public cannot be listed here, because this file is public too; the program that builds the
public copy looks for those."""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HERE = "tests/test_public_text.py"
EVERYWHERE = {
    "a folder of the publisher's computer": re.compile(r"/home/user\b|-home-user-|/mnt/c/Users/user\b|C:\\+Users\\+user\b"),
    "an address": re.compile(r"[A-Za-z0-9._%+-]+@(?:gmail|outlook|hotmail|yahoo|icloud|proton)\.[a-z]+"),
    "a link to a conversation": re.compile(r"claude\.ai/(?:chat|code|artifact)/[A-Za-z0-9-]{8,}|chatgpt\.com/c/\w+"),
    "a decision with its owner and day": re.compile(r"使用者 ?20\d\d-\d\d|20\d\d-\d\d-\d\d ?使用者|[Tt]he user's (?:rule|decision) (?:of|on|\()"),
}
# In these files "the user" is the person who publishes AGF, not anyone who uses it: say what was done and why instead.
OWNER = re.compile(r"使用者(?:的)?(?:決定|核准|同意|選擇|選了|選的|要的)")
RECORDS = re.compile(r"(?:CHANGELOG\.md|studies/.*\.md)$")
WRITTEN_BY_MODELS = re.compile(r"outputs|/streams/|/drafts/")  # trials with made-up users


def problems(name: str, text: str) -> list[str]:
    found = [f"{name}: {what}: {match[0]}" for what, rule in EVERYWHERE.items() for match in rule.finditer(text)]
    if RECORDS.match(name) and not WRITTEN_BY_MODELS.search(name):
        found += [f"{name}: {match[0]}" for match in OWNER.finditer(text)]
    return found


class PublicTextTests(unittest.TestCase):
    def test_no_file_tells_about_the_publisher(self):
        listed = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        if listed.returncode:
            self.skipTest("not a Git checkout")
        found, read = [], 0
        for name in listed.stdout.splitlines():
            path = ROOT / name
            if name == HERE or not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            read += 1
            found += problems(name, text)
        self.assertGreater(read, 300)
        self.assertEqual(found, [])

    def test_it_sees_each_kind(self):
        for text in ("cd /home/user/src", "C:\\Users\\user\\x", "someone@gmail.com", "claude.ai/chat/0123456789", "使用者 2026-12-01 說", "(the user's rule of 2026-12-06)"):
            self.assertTrue(problems("docs/a.md", text), text)
        self.assertTrue(problems("CHANGELOG.md", "| 使用者選的 |"))
        self.assertEqual(problems("docs/a.md", "等使用者決定；/home/me/x；me@example.com"), [])


if __name__ == "__main__":
    unittest.main()
