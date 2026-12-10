FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Sao_Paulo \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 app \
 && mkdir -p /ms-playwright /app/data \
 && chown -R app:app /app /ms-playwright

COPY --chown=app:app app ./app
COPY --chown=app:app portal ./portal
COPY --chown=app:app config ./config
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app alembic ./alembic

USER app

CMD ["python", "-m", "app.cli", "worker"]
