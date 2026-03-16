# RAG Complete System 🤖

A full-stack Retrieval-Augmented Generation (RAG) system that can ingest documents, websites, and **private Skool/Loom videos** (with login), transcribe them, and answer questions using OpenAI.

---

## 🐳 Docker Setup (Recommended)

Docker is the easiest way to run this — **no need to install ffmpeg, Chromium, or Playwright on your local machine**. Everything is pre-installed inside the container.

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
- An OpenAI API key

---

### Step 1 — Create your `.env` file

```bash
# Windows (PowerShell)
copy .env.example .env

# Mac / Linux
cp .env.example .env
```

Open `.env` and set your OpenAI API key:
```
OPENAI_API_KEY=sk-...your-key-here...
```

---

### Step 2 — Build the Docker image

```bash
# Build both backend and frontend images
docker compose build

# Or build only the backend
docker compose build backend
```

> ⏳ First build takes ~5-10 minutes (downloads Python, ffmpeg, Chromium, all pip packages).  
> Subsequent builds are fast due to Docker layer caching.

---

### Step 3 — Start the containers

```bash
# Start everything (foreground — see logs in terminal)
docker compose up

# Start in background (detached mode)
docker compose up -d

# Start only the backend (if you run frontend separately)
docker compose up backend
```

After startup:
- **Backend API**: http://localhost:5000
- **Frontend UI**: http://localhost:3000

---

### Step 4 — Stop the containers

```bash
# Stop containers (keeps data volumes)
docker compose down

# Stop AND remove all data volumes (fresh start)
docker compose down -v
```

---

## 📋 All Docker Commands Reference

| Command | What it does |
|---------|-------------|
| `docker compose build` | Build all images |
| `docker compose build backend` | Build only backend image |
| `docker compose up` | Start all containers (foreground) |
| `docker compose up -d` | Start all containers (background) |
| `docker compose up backend` | Start only backend |
| `docker compose down` | Stop & remove containers (keep data) |
| `docker compose down -v` | Stop & remove containers + volumes |
| `docker compose logs -f` | Tail logs from all containers |
| `docker compose logs -f backend` | Tail backend logs only |
| `docker compose ps` | Show running containers |
| `docker compose restart backend` | Restart backend container |
| `docker compose exec backend bash` | Open shell inside backend container |

---

## 🔄 Rebuilding After Code Changes

When you change Python code in `backend/`:

```bash
# Rebuild and restart backend only
docker compose up --build backend

# Or: rebuild all
docker compose up --build
```

---

## 📦 What's Inside the Docker Image

The backend Docker image (`backend/Dockerfile`) includes:

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.11 | Runtime |
| **ffmpeg** | system | Audio extraction (no more "ffmpeg not found"!) |
| **Chromium** | system | Headless browser for Selenium |
| **ChromeDriver** | system | Selenium WebDriver |
| Playwright | pip | Alternative browser automation |
| yt-dlp | pip | Video downloading |
| OpenAI Whisper | pip | Audio transcription |
| ChromaDB | pip | Vector database |
| LangChain | pip | Text chunking |
| sentence-transformers | pip | Embeddings |

---

## 🎬 Video Pipeline (How it works)

```
User submits Skool URL + credentials
        ↓
Stage 1: Selenium logs in → navigates to page → clicks play
        ↓
Stage 2: Extract video sources from DOM
        ↓
FAST PATH: Subtitle VTT track found? → fetch → plain text ✅
        ↓ (if no subtitles)
Stage 3: Download video/audio (yt-dlp + ffmpeg inside Docker)
        ↓
Stage 4: Whisper API → transcript text
        ↓
Stage 5: LangChain → text chunks
        ↓
Stage 6: ChromaDB → vector embeddings → RAG ready!
```

---

## 🏃 Running Without Docker (Local Development)

If you prefer to run locally:

### Backend
```bash
cd backend
pip install -r requirements.txt
# Set OPENAI_API_KEY in backend/.env
python app.py
```

### Frontend
```bash
cd frontend
npm install
npm start
```

> ⚠️ Without Docker, you need to install ffmpeg manually:
> - **Windows**: `winget install ffmpeg`
> - **Mac**: `brew install ffmpeg`
> - **Linux**: `sudo apt install ffmpeg`

---

## 🔑 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/upload` | Upload document (PDF, DOCX, MP4) or URL |
| POST | `/run-agent-pipeline` | Start async video pipeline (returns job_id) |
| GET | `/pipeline-status/<job_id>` | Poll pipeline status |
| POST | `/transcribe-skool-page` | Transcribe Skool video (sync) |
| POST | `/query` | Ask a question against the RAG store |

### Example: Run Agent Pipeline
```bash
curl -X POST http://localhost:5000/run-agent-pipeline \
  -H "Content-Type: application/json" \
  -d '{
    "page_url": "https://www.skool.com/your-community/classroom/...",
    "username": "you@example.com",
    "password": "yourpassword",
    "login_url": "https://www.skool.com/login"
  }'
```

### Example: Query
```bash
curl -X POST http://localhost:5000/query \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the main topic of the video?"}'
```

---

## 📁 Project Structure

```
rag-complete-system/
├── docker-compose.yml          ← Start everything with one command
├── .env.example                ← Copy to .env and add your API key
├── backend/
│   ├── Dockerfile              ← Backend image (ffmpeg + Chromium included)
│   ├── .dockerignore
│   ├── app.py                  ← Flask API
│   ├── agentic_pipeline.py     ← Full video → RAG pipeline
│   ├── video_extractor.py      ← HTML/URL video extractor
│   ├── document_processor.py   ← PDF/DOCX/video file processor
│   ├── rag_model.py            ← ChromaDB RAG model
│   ├── config.py               ← Configuration
│   └── requirements.txt
└── frontend/
    ├── Dockerfile              ← Frontend image (nginx)
    ├── .dockerignore
    └── src/
        └── components/
            ├── DocumentUpload.jsx
            └── RAGChat.jsx
```

---

## 🐛 Troubleshooting

### "Cannot connect to Docker daemon"
→ Make sure Docker Desktop is running.

### "Port 5000 already in use"
→ Stop the local backend first, or change the port in `docker-compose.yml`:
```yaml
ports:
  - "5001:5000"   # use port 5001 on your machine
```

### "OPENAI_API_KEY not set"
→ Make sure `.env` file exists in the project root with your key.

### Backend container keeps restarting
→ Check logs: `docker compose logs backend`

### ChromaDB data lost after restart
→ Data is stored in Docker named volumes (`chroma_data`). Use `docker compose down` (NOT `docker compose down -v`) to preserve data.
