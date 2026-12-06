# syntax=docker/dockerfile:1
# Same app as the Hugging Face Space. Switching the Space back to Docker only needs
# `sdk: docker` + `app_port: 7860` in README.md. Also used for local runs and Azure.

ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime

RUN useradd --create-home --uid 1000 app
WORKDIR /app

# Dependencies first (cached layer). requirements.txt is generated from pyproject.toml.
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

COPY --chown=app:app main.py ./
COPY --chown=app:app poise ./poise

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    POISE_PORT=7860 \
    GRADIO_ANALYTICS_ENABLED=False

USER app
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"POISE_PORT\"]}/health', timeout=4)"

CMD ["python", "main.py"]
