# syntax=docker/dockerfile:1
# WeStudy 的 Linux 镜像。一般用旁边的 compose.yaml：
#   docker compose -f packaging/docker/compose.yaml up -d --build
# 单独构建（在仓库根目录）：
#   docker build -f packaging/docker/Dockerfile -t westudy .

# ---- 第一步：构建网页 ----
FROM node:24-trixie-slim AS web
WORKDIR /src/web
RUN npm install --global pnpm@11.22.0
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

# ---- 第二步：主程序 ----
FROM python:3.12-slim-trixie

# FFmpeg 用系统里的；libgomp1 是本地模型的运行环境（PyTorch、llama.cpp）要用的
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv

# 目录结构和仓库一样：程序按相对位置找 prompts/、subjects/、runtimes/ 和 web/dist
WORKDIR /app/server
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY server/westudy ./westudy
RUN uv sync --frozen --no-dev
COPY prompts /app/prompts
COPY subjects /app/subjects
COPY runtimes /app/runtimes
COPY --from=web /src/web/dist /app/web/dist

# WESTUDY_LAN=1：在容器里监听所有地址，谁能访问由 compose.yaml 里的端口映射决定
ENV PATH="/app/server/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    WESTUDY_DATA=/data \
    WESTUDY_LAN=1
VOLUME /data
EXPOSE 9378
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9378/api/health', timeout=3)"
CMD ["westudy", "serve"]
