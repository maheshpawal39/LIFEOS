FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 80

# Same pattern as SVGI ERP: bind $PORT (Vercel container traffic routes to
# port 80 by default). server:app strips the /api prefix that Vercel's
# rewrite adds, because FastAPI routes live at /auth, /tasks, ...
CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT:-80} --workers ${WEB_CONCURRENCY:-2}"]
