from flask import Flask, request, jsonify
from flask_cors import CORS
from rag_model import RAGModel
from document_processor import (
    scrape_website,
    extract_text_from_docx,
    extract_text_from_pdf,
    transcribe_video,
)
from video_extractor import transcribe_skool_page_with_browser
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
# Upload endpoint
# ─────────────────────────────────────────────
@app.route('/upload', methods=['POST'])
def upload():

    doc_id = f"doc_{len(rag.collection.get()['ids'])}"
    text = None

    if 'file' in request.files:
        f = request.files['file']
        filename = secure_filename(f.filename)
        # Use tempfile for cross-platform compatibility (works on Windows too)
        filepath = os.path.join(tempfile.gettempdir(), filename)
        f.save(filepath)
        if filename.lower().endswith('.docx'):
            text = extract_text_from_docx(filepath)
        elif filename.lower().endswith('.pdf'):
            text = extract_text_from_pdf(filepath)
        elif filename.lower().endswith(('.mp4', '.mov', '.avi', '.mkv')):
            text = transcribe_video(filepath)
        else:
            return jsonify({"error": "Unsupported file type"}), 400

        url = request.form.get('url')
        if url:
            extra = scrape_website(url)
            if not extra.startswith("Error"):
                text += "\n" + extra

    else:
        data = request.json
        if not data or 'url' not in data:
            return jsonify({"error": "URL required"}), 400
        url = data['url']
        text = scrape_website(url)
        if text.startswith("Error"):
            return jsonify({"error": text}), 400

    rag.add_document(text, doc_id)

    is_video = 'file' in request.files and secure_filename(request.files['file'].filename).lower().endswith(
        ('.mp4', '.mov', '.avi', '.mkv', '.webm', '.m4a')
    )
    response_data = {"status": "success", "doc_id": doc_id}

    if text:
        response_data["extracted_text"] = text
        response_data["total_chars"] = len(text)

    if is_video and text:
        response_data["transcript"] = text
        response_data["total_chars"] = len(text)
    return jsonify(response_data)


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


# ─────────────────────────────────────────────
# Skool Video Transcription
# ─────────────────────────────────────────────
@app.route('/transcribe-skool-page', methods=['POST'])
def transcribe_skool_page():

    data = request.json
    if not data:
        return jsonify({"error": "JSON body required"}), 400

    required = ["page_url", "username", "password"]
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    transcript = transcribe_skool_page_with_browser(
        page_url=data["page_url"],
        login_url=data.get("login_url", "https://www.skool.com/login"),
        username=data["username"],
        password=data["password"],
    )

    if transcript.startswith("Error"):
        return jsonify({"error": transcript}), 400

    doc_id = f"doc_{len(rag.collection.get()['ids'])}"
    rag.add_document(transcript, doc_id)
    return jsonify({
        "status": "success",
        "doc_id": doc_id,
        "preview": transcript[:500],
        "total_chars": len(transcript),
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
                username=data.get("username", ""),
                password=data.get("password", ""),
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
# Extract HTML
# ─────────────────────────────────────────────
@app.route('/extract-html', methods=['POST'])
def extract_html():
    """
    Render a page with Playwright, extract its full HTML and all CSS
    (both external stylesheets and inline <style> blocks).

    Runs asynchronously — returns a job_id immediately.
    Poll /extract-html-status/<job_id> for results.

    Expected JSON body:
    {
        "page_url"  : "https://example.com/page",   (required)
        "username"  : "you@example.com",             (optional)
        "password"  : "your_password",               (optional)
        "login_url" : "https://example.com/login"    (optional)
    }
    """
    data = request.json

    if not data or 'page_url' not in data:
        return jsonify({"error": "page_url required"}), 400

    job_id = str(uuid.uuid4())

    with _jobs_lock:
        _jobs[job_id] = {"status": "running", "result": None, "type": "html_extract"}

    def _run():
        try:

            result = extract_html_and_css(
                page_url=data["page_url"],
                username=data.get("username", ""),
                password=data.get("password", ""),
                login_url=data.get("login_url", ""),
            )
            with _jobs_lock:
                # Only treat as error if there's an error message AND no HTML was returned
                has_error = bool(result.get("error")) and not result.get("html")
                if has_error:
                    _jobs[job_id] = {"status": "error", "result": result, "type": "html_extract"}
                else:
                    _jobs[job_id] = {"status": "done", "result": result, "type": "html_extract"}
        except Exception as e:
            with _jobs_lock:
                _jobs[job_id] = {
                    "status": "error",
                    "result": {"error": str(e), "html": "", "inline_css_count": 0, "html_size_kb": 0,
                               "video_src": None, "storyboard_vtt": None, "video_urls": [], "mux_video": None},
                    "type": "html_extract",
                }

    threading.Thread(target=_run, daemon=True).start()

    return jsonify({
        "status": "started",
        "job_id": job_id,
        "message": f"Extraction started. Poll /extract-html-status/{job_id} for results.",
    })


# ─────────────────────────────────────────────
# Extract HTML Status
# ─────────────────────────────────────────────
@app.route('/extract-html-status/<job_id>')
def extract_html_status(job_id):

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