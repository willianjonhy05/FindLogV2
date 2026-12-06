# ==============================================================================
# Stage 1: Builder (compilação de dependências Python / PostgreSQL / Pillow)
# ==============================================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    zlib1g-dev \
    libjpeg62-turbo-dev \
    libwebp-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /wheels -r requirements.txt

# ==============================================================================
# Stage 2: Runtime enxuto com usuário não-root, estáticos coletados e Gunicorn
# ==============================================================================
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GUNICORN_WORKERS=3 \
    GUNICORN_THREADS=2

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libjpeg62-turbo \
    libwebp7 \
    zlib1g \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /wheels /wheels
COPY requirements.txt .
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt \
    && rm -rf /wheels

# Cria grupo e usuário não-root dedicados
RUN addgroup --system --gid 10001 findlog \
    && adduser --system --uid 10001 --ingroup findlog --home /home/findlog findlog

COPY --chown=findlog:findlog . .

RUN mkdir -p /app/staticfiles /app/media \
    && chown -R findlog:findlog /app/staticfiles /app/media

# Coleta dos arquivos estáticos durante o build (usando chave temporária apenas no build)
RUN SECRET_KEY="build-only-collectstatic-placeholder" \
    DEBUG="False" \
    python manage.py collectstatic --noinput

USER findlog

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/login/ > /dev/null || exit 1

CMD ["sh", "-c", "exec gunicorn setup.wsgi:application --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS:-3} --threads ${GUNICORN_THREADS:-2} --timeout 60 --access-logfile - --error-logfile -"]
