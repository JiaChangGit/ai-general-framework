#!/bin/sh
# Starts the guard with a Python that is new enough. Claude Code lets a call through when a hook cannot start, so until 2026-12-26 a
# computer without `python3` had this plugin and no guard. Without a Python every call is refused, and the message says what to do.
question=
if [ "$1" = --question ]; then question=yes; shift; fi  # a question to the model: without a Python it goes on, or nobody could ask for help
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
for python in python3 python "$HOME/ai-general-framework/.tools/python3" "$HOME"/ai-general-framework/.tools/python/cpython-3*/python.exe py; do
  if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then exec "$python" "$here/claude-guard-hook.py" "$@"; fi
done
[ -z "$question" ] || exit 0
echo "agf guard refused this call: it needs Python 3.11 or later and found none, so nothing can be checked. Install Python, or take the plugin out with: /plugin uninstall agf-guard" >&2
exit 2
