# ============================================================
# RAG Backend — Docker Image
# Includes: Python 3.11, ffmpeg, Chromium, Playwright, yt-dlp
# ============================================================

FROM python:3.11-slim

# ── System dependencies ──────────────────────────────────────
# ffmpeg        → audio extraction / conversion (no more "ffmpeg not found" errors)
# chromium      → headless browser for Selenium & Playwright
# chromedriver  → Selenium WebDriver
# fonts         → needed for headless Chrome rendering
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

# ── Environment variables ────────────────────────────────────
# Tell Selenium/webdriver-manager to use the system Chromium
ENV CHROME_BIN=/usr/bin/chromium
ENV CHROMEDRIVER_PATH=/usr/bin/chromedriver

# Tell Playwright to use the system Chromium (skip downloading its own)
ENV PLAYWRIGHT_BROWSERS_PATH=/usr/lib/chromium
ENV PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/chromium

# Prevent Python from writing .pyc files and enable unbuffered output
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# ── Working directory ────────────────────────────────────────
WORKDIR /app

# ── Install Python dependencies ──────────────────────────────
# Copy requirements first (Docker layer caching — only re-installs if requirements change)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Install Playwright and tell it to use system Chromium (no separate download)
RUN pip install --no-cache-dir playwright && \
    playwright install-deps chromium 2>/dev/null || true

# ── Copy application code ────────────────────────────────────
COPY . .

# Create directories for persistent data
RUN mkdir -p /app/chroma_db /app/documents

# ── Expose port ──────────────────────────────────────────────
EXPOSE 5000

# ── Health check ─────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:5000/query -X POST \
        -H "Content-Type: application/json" \
        -d '{"question":"ping"}' || exit 1

# ── Start the Flask app ──────────────────────────────────────
CMD ["python", "app.py"]
