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
# Blender (GPL, free) for 🧊 Blender 3D — ray-traced 3D titles, logos and model showcases (docs/blender.md).
# WITH_BLENDER=0 in .env skips it (~1 GB). Runs on the CPU (Cycles / Eevee), no GPU needed.
ARG WITH_BLENDER=1
ARG BLENDER_VERSION=4.2.3
RUN if [ "$WITH_BLENDER" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends xz-utils libx11-6 libxi6 libxxf86vm1 libxfixes3 libxrender1 \
        libxkbcommon0 libsm6 libice6 libgl1 libegl1 libgomp1 \
      && rm -rf /var/lib/apt/lists/* \
      && curl -fsSL "https://download.blender.org/release/Blender${BLENDER_VERSION%.*}/blender-${BLENDER_VERSION}-linux-x64.tar.xz" \
         | tar -xJ -C /opt \
      && ln -s /opt/blender-${BLENDER_VERSION}-linux-x64/blender /usr/local/bin/blender \
      && blender --version | head -1; \
    fi

# Real-ESRGAN (BSD-3) + RIFE (MIT) ncnn-Vulkan builds for 🪄 AI Tools → video HD / smooth / slow-mo (docs/ai-tools.md).
# They need a Vulkan GPU; mesa's lavapipe gives a CPU Vulkan so photos still work here (videos use ffmpeg unless a GPU).
ARG WITH_ENHANCE=1
RUN if [ "$WITH_ENHANCE" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends unzip libvulkan1 mesa-vulkan-drivers libgomp1 \
      && rm -rf /var/lib/apt/lists/* \
      && curl -fsSL -o /tmp/esr.zip https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-ubuntu.zip \
      && mkdir -p /opt/realesrgan && unzip -q /tmp/esr.zip -d /opt/realesrgan && rm /tmp/esr.zip \
      && curl -fsSL -o /tmp/rife.zip https://github.com/nihui/rife-ncnn-vulkan/releases/download/20221029/rife-ncnn-vulkan-20221029-ubuntu.zip \
      && unzip -q /tmp/rife.zip -d /opt && rm /tmp/rife.zip && mv /opt/rife-ncnn-vulkan-20221029-ubuntu /opt/rife \
      && find /opt/rife -mindepth 1 -maxdepth 1 -type d ! -name rife-v4.6 -exec rm -rf {} + \
      && B=$(find /opt/realesrgan -name realesrgan-ncnn-vulkan -type f | head -1) && chmod +x "$B" /opt/rife/rife-ncnn-vulkan \
      && ln -sf "$B" /usr/local/bin/realesrgan-ncnn-vulkan && ln -sf /opt/rife/rife-ncnn-vulkan /usr/local/bin/rife-ncnn-vulkan; \
    fi

# Manim (MIT) for 📊 animated charts: needs Pango/Cairo to build manimpango; build tools are removed again
ARG WITH_MANIM=1
RUN if [ "$WITH_MANIM" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends build-essential pkg-config libcairo2-dev libpango1.0-dev \
      && pip install --no-cache-dir manim==0.22.1 \
      && apt-get purge -y build-essential pkg-config libcairo2-dev libpango1.0-dev && apt-get autoremove -y \
      && apt-get install -y --no-install-recommends libcairo2 libpango-1.0-0 libpangocairo-1.0-0 \
      && rm -rf /var/lib/apt/lists/* && python -c "import manim, manimpango"; \
    fi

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
# Optional: IndicTrans2 (AI4Bharat, MIT) — Hindi ↔ English translation on this CPU (dubbing, AI Tools → अनुवाद).
# WITH_INDICTRANS=1 in .env; shares PyTorch. Models (~1 GB) download once into the worker's /models volume.
ARG WITH_INDICTRANS=0
RUN if [ "$WITH_INDICTRANS" = "1" ]; then \
      pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir "transformers>=4.40,<5" sentencepiece sacremoses IndicTransToolkit \
      && python -c "import transformers, IndicTransToolkit; print('indictrans ok')"; \
    fi
