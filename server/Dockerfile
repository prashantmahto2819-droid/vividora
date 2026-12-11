FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fontconfig rclone curl ca-certificates libfribidi0 fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*
# DeepFilterNet (MIT/Apache-2.0) — studio-grade noise removal for the voice track
RUN curl -fsSL -o /usr/local/bin/deep-filter \
      https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/deep-filter-0.5.6-x86_64-unknown-linux-musl \
    && chmod +x /usr/local/bin/deep-filter && deep-filter --version

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# yt-dlp: YouTube → Shorts/Reels converter needs it to download source videos
RUN pip install --no-cache-dir yt-dlp
# ElevenLabs + Google Cloud TTS SDKs for cloud voice generation
RUN pip install --no-cache-dir elevenlabs google-cloud-texttospeech
# 3D Studio renders three.js scenes in headless Chromium (software GL) — playwright brings the browser + its libs
RUN pip install --no-cache-dir playwright==1.56.0 && playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*
ENV CHARS3D_PAGE_URL=http://api:8000/assets/3d.html

COPY vividora ./vividora
COPY presets ./presets
COPY fonts ./fonts
COPY starter ./starter
# make the Devanagari font visible to libass
RUN mkdir -p /usr/local/share/fonts/vividora && cp fonts/*.ttf /usr/local/share/fonts/vividora/ && fc-cache -f

ENV PYTHONUNBUFFERED=1 PRESETS_DIR=/app/presets WEB_DIST=/app/web-dist
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "vividora.app:app", "--host", "0.0.0.0", "--port", "8000"]

# Optional: WhisperX forced alignment (exact word times). Off unless the image is built with WITH_WHISPERX=1 (.env) —
# it brings CPU PyTorch (~2 GB). Kept last so a normal build never pays for it. See docs/whisperx.md
ARG WITH_WHISPERX=0
RUN if [ "$WITH_WHISPERX" = "1" ]; then \
      pip install --no-cache-dir torch torchaudio --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir whisperx \
      && python -c "import whisperx, faster_whisper; print('whisperx ok')"; \
    fi

# Optional: OpenCLIP (multilingual) — matches supporting clips to spoken lines by looking at them, on this server.
# WITH_OPENCLIP=1 in .env; shares PyTorch with WhisperX. See docs/openclip.md
ARG WITH_OPENCLIP=0
RUN if [ "$WITH_OPENCLIP" = "1" ]; then \
      pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir open_clip_torch sentencepiece \
      && python -c "import open_clip; print('open_clip ok')"; \
    fi
# Optional: Demucs voice isolation on this server (आवाज़ और music अलग). WITH_STEMS=1 in .env; shares PyTorch. See docs/stems.md
ARG WITH_STEMS=0
RUN if [ "$WITH_STEMS" = "1" ]; then \
      pip install --no-cache-dir torch torchaudio --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir demucs soundfile \
      && python -c "import demucs; print('demucs ok')"; \
    fi
