FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir '.[test]'
COPY alembic.ini ./
COPY migrations/ ./migrations/
COPY tests/ ./tests/
CMD ["pytest"]
