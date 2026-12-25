#!/bin/sh
# Starts agf with a Python that is new enough: the one install.sh prepared, or one of this computer.
set -eu
agf_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
for python in "$agf_dir/../.tools/python3" python3 python3.14 python3.13 python3.12 python3.11 python; do
  if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then exec "$python" -B "$agf_dir/agf.py" "$@"; fi
done
echo "agf: Python 3.11 or later is needed and was not found; run install.sh in the framework folder, which prepares one." >&2
exit 3
