FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY agent/api/requirements.txt agent/api/requirements.txt
RUN pip install -r agent/api/requirements.txt

COPY agent/api agent/api
COPY agent/worker agent/worker
COPY agent/web agent/web

RUN useradd --system --uid 10001 appuser
USER appuser

EXPOSE 8000
# The API runs this command; the worker app overrides it with:
#   python -m agent.worker.worker
CMD ["uvicorn", "agent.api.main:app", "--host", "0.0.0.0", "--port", "8000"]