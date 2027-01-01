FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 PATH="/srv/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
# Build with --build-arg BROWSER=true to also read pages that need JavaScript. Adds about 1 GB.
ARG BROWSER=false
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
RUN if [ "$BROWSER" = true ]; then playwright install --with-deps --only-shell chromium; fi
COPY . .
RUN useradd --system app
USER app
EXPOSE 8000
# Behind a reverse proxy, set FORWARDED_ALLOW_IPS so login limits see the real client address.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
