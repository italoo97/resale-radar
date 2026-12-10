# Imagem única: docker compose local e Fly.io (Playwright Chromium).
# python:3.12-slim (Debian Trixie): não use `playwright install --with-deps`
# (pacotes ttf-* ubuntu inexistentes); deps manuais + install chromium.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Sao_Paulo \
    DB_PATH=/app/data/ofertas.db \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates \
      fonts-liberation \
      fonts-unifont \
      libasound2 \
      libatk-bridge2.0-0 \
      libatk1.0-0 \
      libatspi2.0-0 \
      libcairo2 \
      libcups2 \
      libdbus-1-3 \
      libdrm2 \
      libgbm1 \
      libglib2.0-0 \
      libnspr4 \
      libnss3 \
      libpango-1.0-0 \
      libx11-6 \
      libxcb1 \
      libxcomposite1 \
      libxdamage1 \
      libxext6 \
      libxfixes3 \
      libxkbcommon0 \
      libxrandr2 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && playwright install chromium

RUN useradd --create-home --uid 1000 app \
 && mkdir -p /ms-playwright /app/data \
 && chown -R app:app /app /ms-playwright

COPY --chown=app:app app ./app
COPY --chown=app:app portal ./portal
COPY --chown=app:app config ./config
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app alembic ./alembic
COPY --chown=app:app scripts/fly-start.sh /fly-start.sh
COPY scripts/fly-entrypoint.sh /fly-entrypoint.sh
RUN chmod +x /fly-start.sh /fly-entrypoint.sh

# Start as root so entrypoint can chown the Fly volume, then drop to uid 1000.
ENTRYPOINT ["/fly-entrypoint.sh"]

EXPOSE 8000

# compose sobrescreve o CMD; Fly usa /fly-start.sh via fly.toml [processes].
CMD ["python", "-m", "app.cli", "worker"]
