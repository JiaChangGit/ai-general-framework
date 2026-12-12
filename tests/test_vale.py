"""The framework's own Vale rules flag stock machine phrasing and leave plain prose alone (Phase 6)."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "jdkato/vale@sha256:6cc1dc7b094ff1d93cee6af6a7ae7e46edf5a81fa4eb775e01e05bda0f2260a9"


def image_present():
    docker = shutil.which("docker")
    return bool(docker) and subprocess.run([docker, "image", "inspect", IMAGE], capture_output=True, timeout=60).returncode == 0


@unittest.skipUnless(os.name == "posix" and image_present(), "the pinned Vale image is not here")
class ValeTests(unittest.TestCase):
    def run_vale(self, text):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "sample.md").write_text(text, encoding="utf-8")
            os.chmod(temp, 0o755)
            result = subprocess.run(["docker", "run", "--rm", "--network", "none", "--read-only", "--user", f"{os.getuid()}:{os.getgid()}",
                                     "-v", f"{temp}:/docs:ro", "-v", f"{ROOT / 'templates' / 'vale'}:/vale:ro", "-w", "/docs", IMAGE,
                                     "--config=/vale/.vale.ini", "--output=line", "sample.md"], capture_output=True, text=True, timeout=120)
            return [line for line in result.stdout.splitlines() if line.strip()]

    def test_stock_phrases_are_flagged_and_plain_prose_is_not(self):
        flagged = self.run_vale("In today's fast-paced world this is not just a tool, but a partner. In conclusion, we delve into it.\n")
        self.assertGreaterEqual(len(flagged), 4, flagged)
        self.assertEqual(self.run_vale("The checker reads each file and exits with 1 when a line is too long.\n"), [])


if __name__ == "__main__":
    unittest.main()
