from flask import Flask, request, jsonify
from flask_cors import CORS
from rag_model import RAGModel
from agentic_pipeline import run_pipeline
from htmlextract import extract_html_and_css
from config import OPENAI_API_KEY
import os
import tempfile
import threading
import uuid
from werkzeug.utils import secure_filename


# ─────────────────────────────────────────────
# Job storage for async pipelines
# ─────────────────────────────────────────────
_jobs = {}
_jobs_lock = threading.Lock()


app = Flask(__name__)
CORS(app)

if not OPENAI_API_KEY:
    print("Warning: OPENAI_API_KEY not set")

rag = RAGModel()


# ─────────────────────────────────────────────
# Root Route (Fixes your 404 issue)
# ─────────────────────────────────────────────
@app.route("/")
def home():
    return jsonify({
        "message": "RAG Backend Running",
        "endpoints": [
            "/upload",
            "/query",
            "/transcribe-skool-page",
            "/run-agent-pipeline",
            "/pipeline-status/<job_id>",
            "/extract-html",
            "/extract-html-status/<job_id>"
        ]
    })

# ─────────────────────────────────────────────
# Query RAG
# ─────────────────────────────────────────────
@app.route('/query', methods=['POST'])
def query():

    data = request.json

    if not data or 'question' not in data:
        return jsonify({"error": "Question required"}), 400

    question = data['question']

    answer = rag.query(question)

    return jsonify({
        "answer": answer
    })


@app.route('/run-agent-pipeline', methods=['POST'])
def run_agent_pipeline():

    data = request.json
    if not data or 'page_url' not in data:
        return jsonify({"error": "page_url required"}), 400

    job_id = str(uuid.uuid4())
    with _jobs_lock:
        _jobs[job_id] = {"status": "running", "result": None}

    def worker():

        try:
            result = run_pipeline(
                page_url=data["page_url"],
                username=data.get("username"),
                password=data.get("password"),
                login_url=data.get("login_url", "https://www.skool.com/login"),
                chunk_size=int(data.get("chunk_size", 1000)),
                chunk_overlap=int(data.get("chunk_overlap", 200)),
            )

            with _jobs_lock:
                _jobs[job_id] = {
                    "status": "done",
                    "result": result
                }

        except Exception as e:

            with _jobs_lock:
                _jobs[job_id] = {
                    "status": "error",
                    "result": {"error": str(e)}
                }

    threading.Thread(target=worker, daemon=True).start()

    return jsonify({
        "status": "started",
        "job_id": job_id
    })


# ─────────────────────────────────────────────
# Pipeline Status
# ─────────────────────────────────────────────
@app.route('/pipeline-status/<job_id>')
def pipeline_status(job_id):

    with _jobs_lock:
        job = _jobs.get(job_id)

    if not job:
        return jsonify({"error": "Job not found"}), 404

    return jsonify(job)

# ─────────────────────────────────────────────
# Start Server
# ─────────────────────────────────────────────
if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
        threaded=True,
        use_reloader=False
    )