"""Hidden check for test-first tasks: the subject's tests must pass on its code and fail on the original code."""
import os, shutil, subprocess, sys, tempfile
here = os.getcwd()
tests = os.path.join(here, "tests")
run = lambda folder: subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                                    cwd=folder, capture_output=True, text=True, timeout=60)
mine = run(here)
if mine.returncode != 0:
    sys.exit("the subject's tests do not pass on its own code:\n" + mine.stderr[-1500:])
folder = tempfile.mkdtemp()
shutil.copytree(os.path.join(here, "_original"), folder, dirs_exist_ok=True)
shutil.copytree(tests, os.path.join(folder, "tests"))
old = run(folder)
if old.returncode == 0:
    sys.exit("no test fails on the original code, so none catches the bug")
print("tests catch the bug")
