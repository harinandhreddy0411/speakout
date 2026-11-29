FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Kolkata \
    SPEAKOUT_DATA_DIR=/tmp/speakout

RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-dejavu-core \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# Run as an ordinary user, not root.
RUN useradd --create-home --uid 10001 app

WORKDIR /workspace

COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=60 --retries 5 -r requirements.txt

# Only what the app needs at run time: no tests, no pytest in the image.
COPY app ./app
COPY static ./static

RUN mkdir -p /tmp/speakout && chown -R app:app /tmp/speakout /workspace
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.getenv('PORT', '8000'), timeout=4)"

# One worker on purpose: each visitor's private session lives in this process's memory.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
