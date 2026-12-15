FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATALENS_DATA_DIR=/app/data

WORKDIR /app
COPY backend/requirements.txt backend/requirements-lock.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt -c requirements-lock.txt && python -m pip check
COPY backend/app ./app
RUN mkdir -p /app/data && chown 10001:10001 /app/data
USER 10001:10001

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
