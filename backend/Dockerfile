# ============================================================
# Optimized RAG Backend Docker Image
# ============================================================

FROM python:3.11-slim

WORKDIR /app

# ── System dependencies ─────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    chromium \
    chromium-driver \
    fonts-liberation \
    fonts-noto \
    libnss3 \
    libatk-bridge2.0-0 \
    libgtk-3-0 \
    libxss1 \
    libasound2 \
    libgbm1 \
    wget \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# ── Environment variables ───────────────────────────────────
ENV CHROME_BIN=/usr/bin/chromium
ENV CHROMEDRIVER_PATH=/usr/bin/chromedriver
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# ── Install faster Python installer (uv) ────────────────────
RUN pip install --no-cache-dir uv

# ── Install Python dependencies with caching ────────────────
COPY requirements.txt .

RUN uv pip install --system -r requirements.txt

# ── Install Playwright (without downloading another chromium)
RUN pip install playwright

# Tell Playwright to use system chromium
ENV PLAYWRIGHT_BROWSERS_PATH=0

# ── Copy project ────────────────────────────────────────────
COPY . .

# Create persistent directories
RUN mkdir -p /app/chroma_db /app/documents

# ── Port ────────────────────────────────────────────────────
EXPOSE 5000

# ── Health check ────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
 CMD curl -f http://localhost:5000/query -X POST \
 -H "Content-Type: application/json" \
 -d '{"question":"ping"}' || exit 1

# ── Start app ───────────────────────────────────────────────
CMD ["python", "app.py"]