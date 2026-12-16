FROM python:3.13-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8000

COPY pyproject.toml README.md ./
COPY data ./data
COPY src ./src

RUN pip install --no-cache-dir fastapi uvicorn pydantic httpx scikit-learn numpy

EXPOSE 8000

CMD ["sh", "-c", "uvicorn est01.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
