FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app
COPY backend/requirements.lock /app/backend/requirements.lock
RUN pip install --no-cache-dir -r /app/backend/requirements.lock
COPY backend /app/backend
COPY index.html /app/index.html
COPY admin /app/admin
COPY css /app/css
COPY js /app/js
COPY assets /app/assets
RUN useradd --create-home --uid 10001 appuser && mkdir -p /var/lib/ccrc-media && chown -R appuser:appuser /app /var/lib/ccrc-media
USER appuser

EXPOSE 8000
CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && exec uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-172.30.0.4}\" --timeout-keep-alive 5 --timeout-graceful-shutdown 30"]