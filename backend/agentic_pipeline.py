import os
import re
import json
import tempfile
import requests
from bs4 import BeautifulSoup

# Stage 1 & 2: page rendering + video URL extraction delegated to htmlextract.py
from htmlextract import extract_html_and_css
from video_extractor import transcribe_loom,transcribe_video , _get_ffmpeg_path
from transcript_subtitles_url import get_skool_transcript_audio

# Stage 5 – LangChain chunking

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

# Stage 6 – Vector DB storage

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

# Full pipeline orchestrator

def run_pipeline(page_url,username="",password="",login_url="https://www.skool.com/login",chunk_size=1000,chunk_overlap=200,collection_name="documents",):
    print("\n==============================")
    print("🤖 AGENTIC RAG PIPELINE START")
    print("==============================")

    all_text_parts = []
    errors = []

    # Stage 1: Extract HTML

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

    # Mux HLS (Skool videos)
    print("Mux video info:", mux_video)

    if mux_video and isinstance(mux_video, dict):
        video_id = mux_video.get("video_id")
        hls_url = mux_video.get("hls_url") or mux_video.get("m3u8_url")

        # Strategy 1: Extract subtitles directly from the HLS subtitle track (no Whisper needed)
        if hls_url:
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

     # Loom
    for src in video_sources:
        if src["type"] == "loom":

            text = transcribe_loom(src["url"])

            if text and not text.startswith("Error"):
                print("✅ Loom transcript found")
                all_text_parts.append(text)

    # ─────────────────────────────────────
    # Stage 5: fallback
    # ─────────────────────────────────────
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