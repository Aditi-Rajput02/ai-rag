"""
agentic_pipeline.py
===================
Full Agentic AI Pipeline for Video Transcription -> RAG

Public API
----------
run_pipeline(page_url, username="", password="", login_url="")
    -> dict
"""
import os
import re
import json
import tempfile
import requests
from bs4 import BeautifulSoup

# Stage 1 & 2: page rendering + video URL extraction delegated to htmlextract.py
from htmlextract import extract_html_and_css
from document_processor import scrape_website
from video_extractor import transcribe_loom, transcribe_skool_video, transcribe_video
from transcript_subtitles_url import get_skool_transcript_audio
def _get_ffmpeg():
    """Return path to ffmpeg binary, or None if not available."""
    import shutil
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    return None


def _download_hls_without_ffmpeg(m3u8_url, output_dir, req_headers):
    """
    Download an HLS stream without ffmpeg by fetching .ts segments directly
    and concatenating them into a single binary file that Whisper can read.
    Returns path to the output file, or error string.
    """
    print("[Stage3/HLS] Downloading HLS segments without ffmpeg...")
    try:
        # Fetch the master playlist
        resp = requests.get(m3u8_url, headers=req_headers, timeout=30)
        if not resp.ok:
            return f"Error: Failed to fetch m3u8 manifest: HTTP {resp.status_code}"

        content = resp.text
        base_url = m3u8_url.rsplit("/", 1)[0] + "/"

        # If this is a master playlist (has BANDWIDTH), pick the lowest quality stream
        if "#EXT-X-STREAM-INF" in content:
            stream_urls = []
            lines = content.splitlines()
            for j, line in enumerate(lines):
                if line.startswith("#EXT-X-STREAM-INF"):
                    # Next non-empty line is the stream URL
                    for k in range(j + 1, len(lines)):
                        if lines[k].strip():
                            stream_url = lines[k].strip()
                            if not stream_url.startswith("http"):
                                stream_url = base_url + stream_url
                            stream_urls.append(stream_url)
                            break
            if stream_urls:
                # Use the first (usually lowest quality = smallest file)
                m3u8_url = stream_urls[0]
                base_url = m3u8_url.rsplit("/", 1)[0] + "/"
                resp = requests.get(m3u8_url, headers=req_headers, timeout=30)
                if not resp.ok:
                    return f"Error: Failed to fetch stream playlist: HTTP {resp.status_code}"
                content = resp.text

        # Parse segment URLs
        segment_urls = []
        for line in content.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                if line.startswith("http"):
                    segment_urls.append(line)
                else:
                    segment_urls.append(base_url + line)

        if not segment_urls:
            return "Error: No segments found in HLS playlist"

        print(f"[Stage3/HLS] Found {len(segment_urls)} segments. Downloading...")

        # Limit to first 200 segments (~30-40 min of audio) to stay under Whisper 25MB limit
        MAX_SEGMENTS = 200
        if len(segment_urls) > MAX_SEGMENTS:
            print(f"[Stage3/HLS] Limiting to first {MAX_SEGMENTS} segments to stay under 25MB Whisper limit")
            segment_urls = segment_urls[:MAX_SEGMENTS]

        # Download and concatenate segments
        # Use .mp3 extension — Whisper accepts mp3 and raw MPEG-TS audio is MPEG compatible.
        # .mp4 is rejected by Whisper when the container is raw TS (not a valid MP4 box structure).
        out_path = os.path.join(output_dir, "audio.mp3")
        total_bytes = 0
        with open(out_path, "wb") as out_f:
            for idx, seg_url in enumerate(segment_urls):
                try:
                    seg_resp = requests.get(seg_url, headers=req_headers, timeout=30)
                    if seg_resp.ok:
                        out_f.write(seg_resp.content)
                        total_bytes += len(seg_resp.content)
                        if idx % 20 == 0:
                            print(f"[Stage3/HLS] Progress: {idx+1}/{len(segment_urls)} segments ({total_bytes/1024/1024:.1f} MB)")
                        # Stop if approaching 24MB Whisper limit
                        if total_bytes > 24 * 1024 * 1024:
                            print(f"[Stage3/HLS] Reached 24MB limit at segment {idx+1}, stopping.")
                            break
                except Exception as seg_err:
                    print(f"[Stage3/HLS] Warning: segment {idx+1} failed: {seg_err}")
                    continue

        if total_bytes == 0:
            return "Error: No segment data downloaded"

        print(f"[Stage3/HLS] ✅ Downloaded {total_bytes/1024/1024:.1f} MB → {out_path}")
        return out_path

    except Exception as e:
        return f"Error: HLS download failed: {e}"


def _direct_download(url, output_dir, req_headers, filename="audio.bin"):
    """
    Download a direct URL (mp4, webm, ts, etc.) using requests in chunks.
    Returns path to file or error string.
    """
    out_path = os.path.join(output_dir, filename)
    try:
        resp = requests.get(url, headers=req_headers, stream=True, timeout=60)
        if not resp.ok:
            return f"Error: Direct download failed: HTTP {resp.status_code}"
        total = 0
        with open(out_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
                    total += len(chunk)
                    if total > 24 * 1024 * 1024:
                        print(f"[Stage3] Reached 24MB limit, stopping download.")
                        break
        if total == 0:
            return "Error: Direct download produced empty file"
        print(f"[Stage3] ✅ Direct download: {total/1024/1024:.1f} MB → {out_path}")
        return out_path
    except Exception as e:
        return f"Error: Direct download failed: {e}"


def download_audio(video_url, output_dir, cookies=None, headers=None):
    """
    Stage 3: Download audio from any video URL — no ffmpeg required.

    Strategy (in order):
      1. HLS (.m3u8) or Mux/Skool stream → _download_hls_without_ffmpeg (primary)
      2. Direct file (mp4/webm/ts) → _direct_download via requests
      3. YouTube/Vimeo/Loom → yt-dlp without postprocessors (raw m4a/webm)
         If yt-dlp fails → _download_hls_without_ffmpeg / _direct_download fallback

    Returns: path to audio file, or error string starting with "Error:"
    """
    req_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0",
        "Referer": "https://www.skool.com/",
        "Origin": "https://www.skool.com",
    }
    if headers:
        req_headers.update(headers)

    # ── Strategy 1: HLS (.m3u8) or Mux/Skool — always use _download_hls_without_ffmpeg ──
    is_hls = ".m3u8" in video_url
    is_mux_or_skool = (
        "stream.mux.com" in video_url
        or "stream.video.skool.com" in video_url
        or "video.skool.com" in video_url
    )

    if is_hls or is_mux_or_skool:
        print(f"[Stage3] HLS/Mux stream — downloading with _download_hls_without_ffmpeg")
        result = _download_hls_without_ffmpeg(video_url, output_dir, req_headers)
        if not result.startswith("Error"):
            return result
        print(f"[Stage3] HLS download failed ({result[:80]}), trying direct download...")
        # Fallback to direct binary download
        direct = _direct_download(video_url, output_dir, req_headers, "audio.mp4")
        if not direct.startswith("Error"):
            return direct
        return result  # return original HLS error

    # ── Strategy 2: Direct file URL (mp4/webm/ts) ─────────────────────────
    is_direct_file = (
        video_url.endswith(".mp4")
        or video_url.endswith(".ts")
        or video_url.endswith(".webm")
        or video_url.endswith(".m4a")
    )
    if is_direct_file:
        print(f"[Stage3] Direct file URL — downloading with requests")
        return _direct_download(video_url, output_dir, req_headers, "audio.mp4")

    # ── Strategy 3: yt-dlp (YouTube, Vimeo, Loom, generic) ───────────────
    try:
        import yt_dlp
    except ImportError:
        print("[Stage3] yt-dlp not installed, trying direct download...")
        return _direct_download(video_url, output_dir, req_headers)

    out_template = os.path.join(output_dir, "audio.%(ext)s")

    # Try to get ffmpeg from imageio-ffmpeg (bundled Python package) or system PATH
    ffmpeg_bin = _get_ffmpeg()
    ffmpeg_dir = os.path.dirname(ffmpeg_bin) if ffmpeg_bin else None

    ydl_opts = {
        "outtmpl": out_template,
        "quiet": True,
        "no_warnings": True,
        "http_headers": req_headers,
        # Disable postprocessors — we send raw audio to Whisper
        "postprocessors": [],
        "prefer_ffmpeg": False,
        # Do not attempt to fix/remux the container (avoids ffprobe requirement)
        "fixup": "never",
        # Pick a single audio-only stream that needs NO merging/conversion.
        # Whisper accepts m4a, webm, ogg, mp4 natively.
        "format": (
            "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio[ext=ogg]"
            "/bestaudio[ext=mp4]/worstaudio[ext=m4a]/worstaudio[ext=webm]"
            "/worstaudio[ext=ogg]/worstaudio[ext=mp4]/worstaudio"
        ),
    }

    # If ffmpeg is available (imageio-ffmpeg or system), tell yt-dlp where it is
    # so it can use it for postprocessing if needed (e.g. extracting audio from mp4)
    if ffmpeg_dir:
        ydl_opts["ffmpeg_location"] = ffmpeg_dir
        print(f"[Stage3] Using ffmpeg from: {ffmpeg_dir}")
    else:
        print("[Stage3] No ffmpeg found — yt-dlp will download audio-only format (no postprocessing)")

    if cookies and isinstance(cookies, dict):
        cookie_file = os.path.join(output_dir, "cookies.txt")
        with open(cookie_file, "w") as f:
            f.write("# Netscape HTTP Cookie File\n")
            for name, value in cookies.items():
                f.write(f".skool.com\tTRUE\t/\tFALSE\t0\t{name}\t{value}\n")
        ydl_opts["cookiefile"] = cookie_file

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])
    except Exception as e:
        err = str(e)
        print(f"[Stage3] yt-dlp failed: {err[:120]}")

        # If the error is about ffmpeg postprocessing, retry yt-dlp with
        # a stricter format selector that guarantees no postprocessing needed
        if "ffprobe" in err or "ffmpeg" in err or "Postprocessing" in err:
            print("[Stage3] ffmpeg error from yt-dlp — retrying with strict audio-only format (no postprocessing)...")
            ydl_opts_retry = dict(ydl_opts)
            # Force the absolute worst/smallest audio stream — guaranteed single-file, no merge
            ydl_opts_retry["format"] = "worstaudio/worst"
            ydl_opts_retry["fixup"] = "never"
            try:
                with yt_dlp.YoutubeDL(ydl_opts_retry) as ydl2:
                    ydl2.download([video_url])
                # Check if retry produced a file
                retry_files = [f for f in os.listdir(output_dir)
                               if f.startswith("audio.") and not f.endswith(".txt") and not f.endswith(".ytdl")]
                if retry_files:
                    chosen = next((f for f in retry_files if f.endswith((".m4a", ".webm", ".mp4", ".ogg", ".mp3"))), retry_files[0])
                    chosen_path = os.path.join(output_dir, chosen)
                    if os.path.getsize(chosen_path) > 1000:
                        print(f"[Stage3] ✅ yt-dlp retry succeeded: {chosen}")
                        return chosen_path
            except Exception as e2:
                print(f"[Stage3] yt-dlp retry also failed: {str(e2)[:120]}")

        # Fallback: try HLS segment download (works for m3u8 streams)
        hls_result = _download_hls_without_ffmpeg(video_url, output_dir, req_headers)
        if not hls_result.startswith("Error"):
            return hls_result

        return f"Error: yt-dlp download failed: {e}"

    # Find the output file
    files = [f for f in os.listdir(output_dir)
             if f.startswith("audio.") and not f.endswith(".txt") and not f.endswith(".ytdl")]
    if not files:
        return "Error: yt-dlp produced no output file."

    # Prefer known Whisper-compatible formats
    for preferred_ext in (".m4a", ".webm", ".mp4", ".ogg", ".mp3"):
        match = next((f for f in files if f.endswith(preferred_ext)), None)
        if match:
            chosen_path = os.path.join(output_dir, match)
            if os.path.getsize(chosen_path) > 1000:
                return chosen_path

    # Return first file that has actual content
    for f in files:
        fpath = os.path.join(output_dir, f)
        if os.path.getsize(fpath) > 1000:
            return fpath

    return "Error: yt-dlp produced only empty files."


# ---------------------------------------------------------------------------
# Stage 4 – Whisper transcription
# ---------------------------------------------------------------------------

# Whisper-supported extensions
_WHISPER_SUPPORTED = {".flac", ".m4a", ".mp3", ".mp4", ".mpeg", ".mpga", ".oga", ".ogg", ".wav", ".webm"}

def transcribe_audio_whisper(audio_path):
    """
    Stage 4: Transcribe audio using OpenAI Whisper API.
    Handles files up to 25 MB. Returns transcript text or error string.
    Automatically renames unsupported extensions (e.g. .ts, .bin) to .mp4.
    """
    try:
        from openai import OpenAI
        client = OpenAI()
    except ImportError:
        return "Error: openai package not installed."

    # Ensure the file has a Whisper-supported extension
    ext = os.path.splitext(audio_path)[1].lower()
    if ext not in _WHISPER_SUPPORTED:
        new_path = audio_path.rsplit(".", 1)[0] + ".mp4"
        try:
            import shutil
            shutil.copy2(audio_path, new_path)
            audio_path = new_path
            print(f"[Stage4/Whisper] Renamed {ext} → .mp4 for Whisper compatibility")
        except Exception as e:
            return f"Error: Could not rename audio file for Whisper: {e}"

    file_size_mb = os.path.getsize(audio_path) / (1024 * 1024)
    if file_size_mb < 0.001:
        return f"Error: Audio file is empty (0 bytes) — download likely failed or produced an HTML error page."
    if file_size_mb > 24.5:
        return f"Error: Audio file is {file_size_mb:.1f} MB — exceeds Whisper 25 MB limit. Split the video first."

    print(f"[Stage4/Whisper] Sending {file_size_mb:.1f} MB {ext} to Whisper API...")
    filename = os.path.basename(audio_path)

    # Map extension to MIME type for the multipart upload
    _MIME_MAP = {
        ".mp3":  "audio/mpeg",
        ".mp4":  "video/mp4",
        ".m4a":  "audio/mp4",
        ".wav":  "audio/wav",
        ".webm": "audio/webm",
        ".ogg":  "audio/ogg",
        ".oga":  "audio/ogg",
        ".flac": "audio/flac",
        ".mpeg": "audio/mpeg",
        ".mpga": "audio/mpeg",
    }
    mime_type = _MIME_MAP.get(ext, "audio/mpeg")

    with open(audio_path, "rb") as f:
        # Pass as (filename, fileobj, mime_type) tuple so the OpenAI client sets the
        # correct Content-Disposition filename and MIME type for the multipart upload
        transcript = client.audio.transcriptions.create(
            model="whisper-1",
            file=(filename, f, mime_type),
            response_format="text",
        )
    text = str(transcript).strip()
    print(f"[Stage4/Whisper] ✅ Transcribed {len(text)} characters.")
    return text


# ---------------------------------------------------------------------------
# Stage 5 – LangChain chunking
# ---------------------------------------------------------------------------

def chunk_text_langchain(text, chunk_size=1000, chunk_overlap=200):
    """
    Stage 5: Split transcript text into overlapping chunks using LangChain.

    Uses RecursiveCharacterTextSplitter which splits on paragraphs → sentences
    → words, preserving semantic boundaries.

    Falls back to simple manual chunking if LangChain is not installed.
    Returns list of str chunks.
    """
    if not text or not text.strip():
        return []

    try:
        from langchain.text_splitter import RecursiveCharacterTextSplitter
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
        )
        chunks = splitter.split_text(text)
        print(f"[Stage5/LangChain] ✅ Split into {len(chunks)} chunks (size={chunk_size}, overlap={chunk_overlap})")
        return chunks
    except ImportError:
        pass

    # Fallback: simple sliding window chunking
    print("[Stage5] LangChain not installed, using simple chunking fallback.")
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - chunk_overlap
    print(f"[Stage5/Fallback] Split into {len(chunks)} chunks")
    return chunks


# ---------------------------------------------------------------------------
# Stage 6 – Vector DB storage
# ---------------------------------------------------------------------------

def store_chunks_in_vectordb(chunks, doc_prefix="video", collection_name="documents"):
    """
    Stage 6: Store text chunks in ChromaDB with sentence-transformer embeddings.

    Uses the SAME collection name ("documents") as RAGModel so that
    /query can find the stored chunks immediately after the pipeline runs.

    Each chunk gets a unique doc_id like "video_0", "video_1", etc.
    Returns list of doc_ids stored.
    """
    if not chunks:
        return []

    try:
        import chromadb
        from sentence_transformers import SentenceTransformer
    except ImportError as e:
        raise ImportError(f"Missing dependency: {e}. Run: pip install chromadb sentence-transformers")

    # Use persistent ChromaDB in the backend/chroma_db directory
    # IMPORTANT: must match the path used by RAGModel ("./chroma_db" relative to app.py)
    db_path = os.path.join(os.path.dirname(__file__), "chroma_db")
    client = chromadb.PersistentClient(path=db_path)
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    # Generate embeddings
    model = SentenceTransformer("all-MiniLM-L6-v2")
    embeddings = model.encode(chunks, show_progress_bar=False).tolist()

    # Generate unique IDs (avoid collisions with existing docs)
    existing = collection.get()["ids"]
    start_idx = len(existing)
    doc_ids = [f"{doc_prefix}_{start_idx + i}" for i in range(len(chunks))]

    collection.add(
        documents=chunks,
        embeddings=embeddings,
        ids=doc_ids,
    )
    print(f"[Stage6/VectorDB] ✅ Stored {len(doc_ids)} chunks in ChromaDB collection '{collection_name}'")
    return doc_ids


# ---------------------------------------------------------------------------
# Subtitle VTT fetcher (fast path — no audio download needed)
# ---------------------------------------------------------------------------

def _fetch_subtitle_text(subtitle_url, save_dir=None):

    print(f"[Subtitle] Fetching subtitle VTT from: {subtitle_url}")

    try:
        resp = requests.get(subtitle_url, timeout=15)
        if not resp.ok or len(resp.text) < 30:
            return None

        raw_vtt = resp.text

        # Save VTT file
        if save_dir:
            sub_dir = os.path.join(save_dir, "subtitles")
            os.makedirs(sub_dir, exist_ok=True)
            with open(os.path.join(sub_dir, "subtitle.vtt"), "w", encoding="utf-8") as f:
                f.write(raw_vtt)

        lines = raw_vtt.splitlines()
        text_lines = []

        for line in lines:
            line = line.strip()

            # Skip metadata
            if (not line or line == "WEBVTT"
                or re.match(r"^\d+$", line)
                or re.match(r"[\d:,\. ]+ --> [\d:,\. ]+", line)
                or line.startswith("NOTE") or line.startswith("STYLE")):
                continue

            # ❗ Skip storyboard image URLs
            if line.startswith("http") and ("storyboard" in line or ".jpg" in line or ".png" in line):
                continue

            # Remove HTML tags
            line = re.sub(r"<[^>]+>", "", line)

            if line:
                text_lines.append(line)

        text = " ".join(text_lines).strip()

        if not text:
            print("[Subtitle] ⚠️ No subtitle text found (likely storyboard VTT)")
            return None

        return text

    except Exception as e:
        print(f"[Subtitle] Error: {e}")
        return None
# ---------------------------------------------------------------------------
# Full pipeline orchestrator
# ---------------------------------------------------------------------------

def run_pipeline(page_url,username="",password="",login_url="https://www.skool.com/login",chunk_size=1000,chunk_overlap=200,collection_name="documents",):
    print("\n==============================")
    print("🤖 AGENTIC RAG PIPELINE START")
    print("==============================")

    all_text_parts = []
    errors = []

    # ─────────────────────────────────────
    # Stage 1: Extract HTML
    # ─────────────────────────────────────

    print("\n[Stage 1] Extracting page content...")

    try:
        result = extract_html_and_css(page_url, username=username, password=password, login_url=login_url,)
    except Exception as e:
        return {"error": f"HTML extraction failed: {e}"}

    if result.get("error"):
        return {"error": result["error"]}

    html = result["html"]
    video_urls = result.get("video_urls", [])
    mux_video = result.get("mux_video")
    video_src = result.get("video_src")

    print("HTML size:", len(html))

    # ─────────────────────────────────────
    # Stage 2: Build sources
    # ─────────────────────────────────────

    print("\n[Stage 2] Building video sources...")

    sources = []

    if video_src:
        sources.append(video_src)

    for v in video_urls:
        sources.append(v["url"])

    sources = list(dict.fromkeys(sources))

    print("Total sources:", len(sources))

    video_sources = [
        {
            "url": url,
            "type": (
                "subtitle"
                if ".vtt" in url
                else "hls"
                if ".m3u8" in url
                else "loom"
                if "loom.com" in url
                else "mp4"
            ),
        }
        for url in sources
    ]

    # ─────────────────────────────────────
    # Stage 3: Extract page metadata
    # ─────────────────────────────────────

    metadata_text = ""

    try:
        soup = BeautifulSoup(html, "html.parser")

        title = soup.title.get_text(strip=True) if soup.title else ""
        desc = soup.find("meta", attrs={"name": "description"})

        parts = []
        if title:
            parts.append(f"Title: {title}")

        if desc and desc.get("content"):
            parts.append(f"Description: {desc['content']}")

        metadata_text = "\n".join(parts)

    except Exception:
        pass

    # ─────────────────────────────────────
    # Stage 4: Fast transcription paths
    # ─────────────────────────────────────

    print("\n[Stage 4] Trying fast transcript paths...")

    # Loom
    for src in video_sources:
        if src["type"] == "loom":

            text = transcribe_loom(src["url"])

            if text and not text.startswith("Error"):
                print("✅ Loom transcript found")
                all_text_parts.append(text)

    # Mux HLS (Skool videos)
    print("Mux video info:", mux_video)

    if mux_video and isinstance(mux_video, dict):
        video_id = mux_video.get("video_id")
        token = mux_video.get("token")
        hls_url = mux_video.get("hls_url") or mux_video.get("m3u8_url")

        # Strategy 1: Extract subtitles directly from the HLS subtitle track (no Whisper needed)
        if hls_url:
            print(f"[Stage 4] Trying subtitle extraction for Mux video_id={video_id}...")
            try:
                text = get_skool_transcript_audio(hls_url=hls_url, save_files=False)
                if text and text.strip():
                    print(f"✅ Mux subtitle transcript extracted ({len(text)} chars)",text)
                    all_text_parts.append(text)
            except Exception as e:
                print(f"[Stage 4] Subtitle extraction failed: {e} — falling back to Whisper transcription")
                # Strategy 2: Whisper transcription via yt-dlp HLS download
                if hls_url:
                    print(f"[Stage 4] Trying Whisper transcription for HLS: {hls_url[:80]}...")
                    text = transcribe_video(hls_url)
                    if text and not text.startswith("Error"):
                        print(f"✅ Mux Whisper transcript extracted ({len(text)} chars)")
                        all_text_parts.append(text)
                    else:
                        print(f"[Stage 4] Whisper transcription failed: {text}")
        elif hls_url:
            # No video_id/token — go straight to Whisper
            print(f"[Stage 4] No video_id/token, trying Whisper for HLS: {hls_url[:80]}...")
            text = transcribe_video(hls_url)
            if text and not text.startswith("Error"):
                print(f"✅ Mux Whisper transcript extracted ({len(text)} chars)")
                all_text_parts.append(text)

    # Subtitle VTT
    for src in video_sources:
        if src["type"] == "subtitle":
            text = _fetch_subtitle_text(src["url"])
            if text:
                print(f"[Stage 4] Subtitle text found ({len(text)} chars)")
                all_text_parts.append(text)

    # ─────────────────────────────────────
    # Stage 5: Whisper fallback
    # ─────────────────────────────────────

    if not all_text_parts:

        print("\n[Stage 5] Running Whisper fallback...")

        tmp_dir = tempfile.mkdtemp()

        try:

            for src in video_sources:

                if src["type"] not in ("mp4", "hls"):
                    continue

                audio_path = download_audio(src["url"], tmp_dir)

                if str(audio_path).startswith("Error"):
                    errors.append(audio_path)
                    continue

                text = transcribe_audio_whisper(audio_path)

                if text.startswith("Error"):
                    errors.append(text)
                    continue

                print("✅ Whisper transcript extracted")

                all_text_parts.append(text)
                break

        finally:
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)

    if not all_text_parts:
        return {"error": "No transcript extracted"}

    # ─────────────────────────────────────
    # Stage 6: Chunking
    # ─────────────────────────────────────

    if metadata_text:
        all_text_parts.insert(0, metadata_text)

    full_text = "\n\n".join(all_text_parts)

    chunks = chunk_text_langchain(
        full_text,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    # ─────────────────────────────────────
    # Stage 7: Vector DB
    # ─────────────────────────────────────

    doc_ids = store_chunks_in_vectordb(
        chunks,
        collection_name=collection_name,
    )

    print("\n🎉 PIPELINE COMPLETE")
    print("Chunks:", len(chunks))

    return {
        "chunks": len(chunks),
        "preview": full_text[:500],
        "full_text": full_text,
        "doc_ids": doc_ids,
        "sources": video_sources,
        "error": "\n".join(errors) if errors else None,
    }