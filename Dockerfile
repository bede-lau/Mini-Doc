FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY services/demo/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && useradd --no-create-home --uid 10001 demo

COPY packages /app/packages
COPY services/demo /app/services/demo

USER demo
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn services.demo.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --limit-concurrency 80 --timeout-keep-alive 5"]
