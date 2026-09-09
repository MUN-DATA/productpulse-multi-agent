FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /workspace

COPY pyproject.toml ./
COPY app ./app
COPY scripts ./scripts
COPY tests ./tests
COPY evaluation ./evaluation

RUN pip install --upgrade pip && pip install -e '.[dev]' \
    && useradd --create-home --uid 10001 productpulse \
    && chown -R productpulse:productpulse /workspace

COPY --chown=productpulse:productpulse artifacts ./artifacts

USER productpulse

EXPOSE 8000

CMD ["sh", "-c", "python scripts/setup_checkpoint.py && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
