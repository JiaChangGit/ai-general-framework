#!/bin/sh
# run.sh WORKDIR COMMAND... : a command in the voice container, without network; it can write to WORKDIR only.
# AGF_VOICE_MODELS names the folder with VoxCPM2/ and whisper/ (docs/packs/natural.md says where they come from).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=$(cd "$1" && pwd); shift
libraries=/usr/local/lib/python3.12/site-packages/nvidia
if [ -e /dev/dxg ]; then  # the graphics card as WSL shows it
    set -- --device /dev/dxg -v /usr/lib/wsl:/usr/lib/wsl:ro -e "LD_LIBRARY_PATH=/usr/lib/wsl/lib:$libraries/cublas/lib:$libraries/cudnn/lib" agf-voice:1 "$@"
elif command -v nvidia-ctk >/dev/null 2>&1; then
    set -- --gpus all -e "LD_LIBRARY_PATH=$libraries/cublas/lib:$libraries/cudnn/lib" agf-voice:1 "$@"
else
    set -- agf-voice:1 "$@"
fi
exec docker run --rm --pull never --network none --read-only --tmpfs /tmp --tmpfs /home/agf --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" -e HOME=/home/agf -e NUMBA_CACHE_DIR=/tmp -e HF_HUB_OFFLINE=1 \
    -v "${AGF_VOICE_MODELS:?the folder with VoxCPM2 and whisper}:/models:ro" -v "$here:/tools:ro" -v "$work:/work" "$@"
