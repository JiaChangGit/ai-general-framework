#!/bin/sh
# Prepare a new computer and install the framework into a project, in one line:
#   git clone https://github.com/JiaChangGit/ai-general-framework ~/ai-general-framework && sh ~/ai-general-framework/install.sh my-project
#
# Only git is needed. When this computer has no Python 3.11 or later, one is fetched for the framework alone, into .tools/ of
# this folder: uv (one fixed release, compared with the SHA-256 below before it runs) brings Python 3.13, which uv checks itself.
# No sudo, no PATH, no shell settings; delete .tools/ and it is gone.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
uv_version=0.14.0

case "${1:-}" in
  ""|-*) ;;
  *) [ -d "$1" ] || { echo "找不到資料夾：$1。它要已經存在；先建立它，或檢查有沒有打錯。沒有下載或改任何東西。" "No such folder: $1. It has to exist; nothing was downloaded or changed." >&2; exit 2; } ;;
esac

if ! sh "$here/scripts/agf.sh" --version >/dev/null 2>&1; then
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) build=x86_64-unknown-linux-musl sum=faea6f7a44be208b108a0356a889cad02491e558920276c8622cf8c9d2caca08 ;;
    Linux-aarch64) build=aarch64-unknown-linux-musl sum=b2e6fd5c9810c7a510850c23d53b673c46c38cbdf88c20c20a4e2f2fcc6c699c ;;
    Darwin-arm64) build=aarch64-apple-darwin sum=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1 ;;
    Darwin-x86_64) build=x86_64-apple-darwin sum=07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45 ;;
    *) echo "這台電腦（$(uname -s) $(uname -m)）沒有準備好的 Python；請先自己裝 Python 3.11 以上，再執行一次。" "Nothing is prepared for this kind of computer; install Python 3.11 or later and run this again." >&2; exit 3 ;;
  esac
  echo "這台電腦沒有 Python 3.11 以上。下載 uv $uv_version 和 Python 3.13 到 $here/.tools，只給 AGF 用，不改系統。" "(No Python 3.11 or later here: fetching one for AGF alone; the system is not changed.)"
  tools="$here/.tools"
  mkdir -p "$tools"
  file="$tools/uv.tar.gz"
  url="https://github.com/astral-sh/uv/releases/download/$uv_version/uv-$build.tar.gz"
  offline() {
    rm -f "$file"
    echo "下載不了：連不上 github.com。公司的網路可能擋住它。可以換個網路再執行一次，或自己裝 Python 3.11 以上，AGF 就不用下載任何東西。專案還沒有改。" "Could not download from github.com. Try another network, or install Python 3.11 or later yourself. The project was not changed." >&2
    exit 3
  }
  if command -v curl >/dev/null; then curl -fsSL --retry 3 --retry-delay 2 -o "$file" "$url" || offline
  elif command -v wget >/dev/null; then wget -q -t 3 -O "$file" "$url" || offline
  else echo "需要 curl 或 wget 才能下載；請先裝其中一個，再執行一次。" "curl or wget is needed; install one and run this again." >&2; exit 3; fi
  if command -v sha256sum >/dev/null; then found=$(sha256sum "$file"); else found=$(shasum -a 256 "$file"); fi
  if [ "${found%% *}" != "$sum" ]; then
    rm -f "$file"
    echo "下載的 uv 和記錄的 SHA-256 不同，沒有執行它，已經刪掉。" "The download did not match its recorded SHA-256; it was deleted and never run." >&2
    exit 1
  fi
  tar -xzf "$file" -C "$tools" --strip-components=1
  rm -f "$file"
  export UV_PYTHON_INSTALL_DIR="$tools/python" UV_CACHE_DIR="$tools/cache"
  # Without this uv asks releases.astral.sh first; GitHub is then the only computer contacted (docs/details/network.md).
  export UV_PYTHON_INSTALL_MIRROR=https://github.com/astral-sh/python-build-standalone/releases/download
  "$tools/uv" python install --quiet --no-config --no-bin 3.13 || offline
  ln -sf "$("$tools/uv" python find --no-config --managed-python 3.13)" "$tools/python3"
fi
exec sh "$here/scripts/agf.sh" install "$@"
