# syntax=docker/dockerfile:1

# ---- Dependencies -----------------------------------------------------------
# Installed with uv from the lockfile, in a separate stage so uv itself and its
# cache never reach the final image.
FROM python:3.13-slim AS dependencies

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /build
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache

# ---- Application ------------------------------------------------------------
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    DJANGO_SETTINGS_MODULE=core.settings.production \
    DATABASE_PATH=/data/db.sqlite3 \
    PORT=8000

COPY --from=dependencies /opt/venv /opt/venv

WORKDIR /app
COPY ziugod/ ./

# Static files are built into the image. The production settings refuse to
# load without these two values, so throwaway ones are given for this step only.
RUN SECRET_KEY=build-only ALLOWED_HOSTS=build-only python manage.py collectstatic --noinput

# SQLite lives on a volume so it survives container replacement.
RUN useradd --system --no-create-home app \
    && mkdir /data \
    && chown app /data
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

USER app
VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=20s \
    CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/healthz/' % os.environ['PORT'], timeout=2)"

ENTRYPOINT ["/entrypoint.sh"]
