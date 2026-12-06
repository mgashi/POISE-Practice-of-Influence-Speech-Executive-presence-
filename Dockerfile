# syntax=docker/dockerfile:1
# Same app as the Hugging Face Space. Switching the Space back to Docker only needs
# `sdk: docker` + `app_port: 7860` in README.md. Also used for local runs and Azure.

ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime

# ffmpeg decodes uploaded/recorded audio for Whisper (same as packages.txt on the Space).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 app
WORKDIR /app

# Dependencies first (cached layer). requirements.txt is generated from uv.lock.
# torch comes from TORCH_INDEX first (CPU-only wheels keep the image small; use a CUDA index
# for GPU hosts), so the PyPI CUDA build is never pulled in. Then everything else.
ARG TORCH_VARIANT=cpu
ARG TORCH_INDEX=https://download.pytorch.org/whl/${TORCH_VARIANT}
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    sed -nE "s/^torch==([0-9.]+)/torch==\1+${TORCH_VARIANT}/p" requirements.txt > /tmp/torch.txt \
    && pip install --extra-index-url "${TORCH_INDEX}" -r /tmp/torch.txt \
    && pip install -r requirements.txt "spaces>=0.40"

COPY --chown=app:app main.py ./
COPY --chown=app:app poise ./poise

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/home/app/.cache/huggingface \
    POISE_PORT=7860 \
    GRADIO_ANALYTICS_ENABLED=False

USER app
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"POISE_PORT\"]}/health', timeout=4)"

CMD ["python", "main.py"]
