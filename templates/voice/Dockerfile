# speak.py and listen.py: VoxCPM (Apache-2.0), faster-whisper (MIT), pypinyin (MIT), OpenCC (Apache-2.0). Build: docker build -t agf-voice:1 templates/voice
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 ffmpeg && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -U "pip>=26" && pip install --no-cache-dir --uploaded-prior-to 2026-12-10T00:00:00Z torch==2.8.0 torchaudio==2.8.0 "transformers>=4.36.2,<5" einops inflect addict wetext huggingface-hub pydantic tqdm simplejson sortedcontainers soundfile librosa safetensors argbind numpy faster-whisper
RUN pip install --no-cache-dir --no-deps voxcpm==2.0.3 && pip freeze > /requirements.lock
RUN pip install --no-cache-dir --uploaded-prior-to 2026-12-10T00:00:00Z pypinyin==0.55.0 opencc==1.4.2 && useradd -m agf
USER agf
WORKDIR /work
