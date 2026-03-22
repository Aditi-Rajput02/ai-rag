"""
video_extractor.py
==================

Extract video data using extract_html_and_css()
and transcribe the video.

Public API
----------
transcribe_loom(loom_url) -> str
transcribe_skool_video(video_src) -> str
transcribe_skool_page_with_browser(page_url, login_url, username, password) -> str
"""
import os
import re
import tempfile
import subprocess
import requests

def _get_ffmpeg_path():
    """
    Return a usable ffmpeg executable path.
    Priority:
      1. System ffmpeg (already on PATH)
      2. imageio-ffmpeg bundled binary (pure Python, no install needed)
    Returns None if neither is available.
    """
    import shutil
    # 1. System ffmpeg
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        print(f"[ffmpeg] Using system ffmpeg: {system_ffmpeg}")
        return system_ffmpeg

    # 2. imageio-ffmpeg (installed via pip)
    try:
        import imageio_ffmpeg
        path = imageio_ffmpeg.get_ffmpeg_exe()
        print(f"[ffmpeg] Using imageio-ffmpeg: {path}")
        return path
    except ImportError:
        pass
    except Exception as e:
        print(f"[ffmpeg] imageio-ffmpeg error: {e}")

    print("[ffmpeg] No ffmpeg found. Install ffmpeg or run: pip install imageio-ffmpeg")
    return None


def transcribe_video(path):
    """
    Transcribe audio from a locally uploaded video file using OpenAI Whisper.

    Strategy:
      1. Send the raw video file directly to Whisper (works for mp4/mov/avi/mkv
         without any ffmpeg — Whisper API accepts these natively up to 25 MB).
      2. If the file is > 25 MB, try to extract audio with ffmpeg/imageio-ffmpeg
         first to reduce file size, then send to Whisper.

    This means ffmpeg is NOT required for most video uploads.
    """
    try:
        from openai import OpenAI
        client = OpenAI()
    except ImportError:
        return "Error: openai package is not installed."

    # Whisper-supported extensions (no conversion needed)
    WHISPER_SUPPORTED = {'.flac', '.m4a', '.mp3', '.mp4', '.mpeg', '.mpga',
                         '.oga', '.ogg', '.wav', '.webm', '.mov'}

    ext = os.path.splitext(path)[1].lower()
    file_size_mb = os.path.getsize(path) / (1024 * 1024)

    # ── Strategy 1: Send raw file directly to Whisper (no ffmpeg needed) ──────
    if ext in WHISPER_SUPPORTED and file_size_mb <= 24.5:
        print(f"[VideoTranscribe] Sending {file_size_mb:.1f} MB {ext} directly to Whisper API (no ffmpeg needed)...")
        try:
            with open(path, "rb") as f:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    response_format="text"
                )
            transcript_text = str(transcript)
            print(f"[VideoTranscribe] ✅ Transcript received ({len(transcript_text)} chars)")
            return transcript_text
        except Exception as e:
            return f"Error transcribing video with Whisper: {e}"

    # ── Strategy 2: File too large or unsupported ext — try ffmpeg to compress ─
    if file_size_mb > 24.5:
        print(f"[VideoTranscribe] File is {file_size_mb:.1f} MB (> 25 MB limit). Trying audio extraction to reduce size...")
        ffmpeg_path = _get_ffmpeg_path()
        if not ffmpeg_path:
            return (
                f"Error: Video file is {file_size_mb:.1f} MB which exceeds the 25 MB Whisper limit. "
                "Install ffmpeg to compress it, or upload a shorter video."
            )
        audio_path = path + ".mp3"
        result = _extract_audio(path, audio_path, ffmpeg_path)
        if result.startswith("Error"):
            return result
        try:
            audio_size_mb = os.path.getsize(audio_path) / (1024 * 1024)
            if audio_size_mb > 24.5:
                return (
                    f"Error: Extracted audio is {audio_size_mb:.1f} MB which still exceeds the 25 MB Whisper limit. "
                    "Try a shorter video."
                )
            print(f"[VideoTranscribe] Sending {audio_size_mb:.1f} MB mp3 to Whisper API...")
            with open(audio_path, "rb") as f:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    response_format="text"
                )
            return str(transcript)
        except Exception as e:
            return f"Error transcribing video with Whisper: {e}"
        finally:
            if os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except Exception:
                    pass

    # ── Strategy 3: Unsupported extension — rename to .mp4 and try Whisper ────
    print(f"[VideoTranscribe] Unsupported extension {ext}, renaming to .mp4 for Whisper...")
    mp4_path = path + ".mp4"
    try:
        import shutil
        shutil.copy2(path, mp4_path)
        with open(mp4_path, "rb") as f:
            transcript = client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                response_format="text"
            )
        return str(transcript)
    except Exception as e:
        return f"Error transcribing video with Whisper: {e}"
    finally:
        if os.path.exists(mp4_path):
            try:
                os.remove(mp4_path)
            except Exception:
                pass


def _parse_vtt(content):
    """Strip timing/header lines from WebVTT or SRT, return plain text."""
    lines = content.splitlines()
    text_lines = []
    for line in lines:
        line = line.strip()
        if (not line
                or line == "WEBVTT"
                or re.match(r"^\d+$", line)
                or re.match(r"[\d:,\. ]+ --> [\d:,\. ]+", line)
                or line.startswith("NOTE")
                or line.startswith("STYLE")):
            continue
        line = re.sub(r"<[^>]+>", "", line)
        if line:
            text_lines.append(line)
    return " ".join(text_lines)

def transcribe_loom(loom_url):
    # Normalise to share URL and extract ID
    m = re.search(r"loom\.com/(?:share|embed)/([a-f0-9]+)", loom_url)
    if not m:
        return f"Error: Could not parse Loom video ID from URL: {loom_url}"
    loom_id = m.group(1)
    share_url = f"https://www.loom.com/share/{loom_id}"

    # --- Strategy 1: Loom transcript API ---
    try:
        api_url = f"https://www.loom.com/api/campaigns/sessions/{loom_id}/transcripts/task"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0",
            "Accept": "application/json",
            "Referer": share_url,
        }
        resp = requests.get(api_url, headers=headers, timeout=10)
        if resp.ok:
            data = resp.json()
            # Loom transcript API returns sentences list
            sentences = data.get("sentences") or data.get("data", {}).get("sentences", [])
            if sentences:
                text = " ".join(s.get("raw_sentence", "") or s.get("sentence", "") for s in sentences)
                if text.strip():
                    return text.strip()
    except Exception as e:
        print(f"[Loom] API attempt failed: {e}")

    # --- Strategy 2: Loom oEmbed / page subtitle ---
    try:
        page_resp = requests.get(share_url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0"
        }, timeout=15)
        if page_resp.ok:
            # Look for VTT subtitle links in page
            vtt_matches = re.findall(r'(https?://[^\s"\'<>]+\.vtt[^\s"\'<>]*)', page_resp.text)
            for vtt_url in vtt_matches[:3]:
                try:
                    vtt_resp = requests.get(vtt_url, timeout=10)
                    if vtt_resp.ok and "WEBVTT" in vtt_resp.text[:20]:
                        text = _parse_vtt(vtt_resp.text)
                        if text.strip():
                            print(f"[Loom] ✅ Got subtitles from VTT ({len(text)} chars)")
                            return text.strip()
                except Exception:
                    continue
    except Exception as e:
        print(f"[Loom] Page subtitle attempt failed: {e}")
