FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser agents ./agents
COPY --chown=appuser:appuser api ./api
COPY --chown=appuser:appuser config ./config
COPY --chown=appuser:appuser db ./db
COPY --chown=appuser:appuser policy ./policy
COPY --chown=appuser:appuser providers ./providers
COPY --chown=appuser:appuser router ./router
COPY --chown=appuser:appuser settings.py .

USER appuser

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
