# Vividora render sidecar (Revideo default, Remotion optional). Built from the repo root so the bundled fonts
# in server/fonts can be copied in:   docker compose --profile render up -d --build
FROM node:22-bookworm-slim

# ffmpeg: final audio mix + Revideo's encoder; chromium: the headless browser both engines draw in
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg chromium fontconfig fonts-noto-core fonts-noto-color-emoji ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

ENV PUPPETEER_SKIP_DOWNLOAD=1 \
    PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium \
    CHROME_PATH=/usr/bin/chromium \
    NODE_ENV=production \
    FONTS_DIR=/app/fonts

WORKDIR /app
COPY render-service/package.json ./
# WITH_REMOTION=1 also installs Remotion (licence: free for individuals / up to 3-person companies;
# 4+ people need a Company License — docs/render-engines.md). Default: Revideo only.
ARG WITH_REMOTION=0
RUN if [ "$WITH_REMOTION" = "1" ]; then npm install --no-audit --no-fund --include=optional; \
    else npm install --no-audit --no-fund --omit=optional; fi \
    && npm cache clean --force

COPY render-service/ ./
COPY server/fonts/ ./fonts/
# model3d (3D product explainer): the same three.js build the web app uses, for the headless player page
COPY web/dist/assets/three.module.min.js web/dist/assets/gltf-loader.js web/dist/assets/bgu.js ./model3d/vendor/
RUN mkdir -p /usr/local/share/fonts/vividora && cp fonts/*.ttf fonts/*.otf /usr/local/share/fonts/vividora/ 2>/dev/null; fc-cache -f \
    && npm run -s check

EXPOSE 4100
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -fsS http://127.0.0.1:4100/health || exit 1
CMD ["node", "server.mjs"]
