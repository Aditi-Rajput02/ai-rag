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

from htmlextract import extract_html_and_css
# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def _get_ffmpeg_path():
    """Return path to ffmpeg binary (system or imageio-ffmpeg fallback)."""
    import shutil
    system = shutil.which("ffmpeg")
    if system:
        return system
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    return None


def _get_ffmpeg_dir():
    """
    Return the directory that contains ffmpeg (and ffprobe).
    yt-dlp's ffmpeg_location must point to the *directory*, not the binary.

    Priority:
      1. System ffmpeg on PATH  → its parent dir (ffprobe is usually alongside)
      2. imageio-ffmpeg bundled binary dir  (we also ensure ffprobe exists there
         by copying the ffmpeg binary — ffmpeg responds to ffprobe-style calls
         when invoked as ffprobe, which satisfies yt-dlp's probe check)
      3. None  (yt-dlp will error, but we handle that gracefully)
    """
    import shutil
    system = shutil.which("ffmpeg")
    if system:
        return os.path.dirname(system)
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        ffmpeg_dir = os.path.dirname(ffmpeg_exe)

        # yt-dlp also needs ffprobe in the same directory.
        # imageio-ffmpeg only ships ffmpeg, so we create an ffprobe copy.
        ffprobe_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
        ffprobe_path = os.path.join(ffmpeg_dir, ffprobe_name)

        if not os.path.exists(ffprobe_path):
            try:
                import shutil as _shutil
                _shutil.copy2(ffmpeg_exe, ffprobe_path)
                print(f"[ffmpeg] Created ffprobe copy at: {ffprobe_path}")
            except Exception as copy_err:
                print(f"[ffmpeg] Could not create ffprobe copy: {copy_err}")

        return ffmpeg_dir
    except Exception:
        pass
    return None


def _extract_audio_to_mp3(input_path, output_path, ffmpeg_path=None):
    """Extract audio from video/audio file and save as mp3. Returns output_path or error string."""
    # Resolve ffmpeg path if not provided
    if not ffmpeg_path:
        ffmpeg_path = _get_ffmpeg_path()

    if ffmpeg_path:
        try:
            result = subprocess.run(
                [ffmpeg_path, "-y", "-i", input_path,
                 "-vn", "-acodec", "libmp3lame", "-ar", "16000", "-ac", "1", "-q:a", "4",
                 output_path],
                capture_output=True, timeout=600
            )
            if result.returncode == 0 and os.path.exists(output_path):
                return output_path
            print("[ffmpeg] error:", result.stderr.decode(errors="ignore")[:300])
        except Exception as e:
            print(f"[ffmpeg] exception: {e}")

    try:
        from moviepy.editor import VideoFileClip, AudioFileClip
        try:
            clip = VideoFileClip(input_path)
            audio = clip.audio
        except Exception:
            clip = None
            audio = AudioFileClip(input_path)
        if audio is None:
            return "Error: No audio track found."
        audio.write_audiofile(output_path, fps=16000, nbytes=2, codec="libmp3lame", logger=None)
        if clip:
            clip.close()
        return output_path
    except ImportError:
        pass
    except Exception as e:
        print(f"[moviepy] failed: {e}")

    return "Error: Could not extract audio. Install ffmpeg or imageio-ffmpeg."


def _whisper_transcribe(audio_path):
    """Send an mp3 file to OpenAI Whisper and return transcript text."""
    try:
        from openai import OpenAI
        client = OpenAI()
    except ImportError:
        return "Error: openai package not installed."

    file_size_mb = os.path.getsize(audio_path) / (1024 * 1024)
    if file_size_mb > 24:
        return f"Error: Audio is {file_size_mb:.1f} MB, exceeds 25 MB Whisper limit."

    print(f"[Whisper] Sending {file_size_mb:.1f} MB to Whisper API...")
    with open(audio_path, "rb") as f:
        transcript = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            response_format="text",
        )
    return str(transcript)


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


# ---------------------------------------------------------
# Universal transcribe_video — filepath OR URL
# ---------------------------------------------------------

def transcribe_video(source, cookies=None, extra_headers=None):
    """
    Transcribe audio from a **local file path** OR a **remote URL**.

    Accepts:
      - Local file path  : /tmp/video.mp4, C:\\videos\\clip.mov, etc.
      - Remote URL       : https://…/video.mp4, https://…/stream.m3u8,
                           https://www.loom.com/share/<id>, etc.

    Strategy for local files:
      1. Send raw file directly to Whisper (≤ 25 MB, supported extension)
      2. Extract audio with ffmpeg/imageio-ffmpeg first (> 25 MB or unsupported ext)

    Strategy for remote URLs:
      1. Loom URL          → transcribe_loom()  (API → VTT → yt-dlp+Whisper)
      2. HLS (.m3u8) URL   → yt-dlp with ffmpeg_location set from _get_ffmpeg_dir()
      3. Direct mp4/webm   → requests download → Whisper
      4. Generic URL       → yt-dlp with ffmpeg_location fallback

    Returns transcript text (str) or an error string starting with "Error:".
    """
    if not source:
        return "Error: No source provided (filepath or URL required)."

    # ── Determine if source is a local file or a URL ──────────────────────────
    is_url = source.startswith("http://") or source.startswith("https://")

    if not is_url:
        # ── LOCAL FILE PATH ───────────────────────────────────────────────────
        return _transcribe_local_file(source)
    else:
        # ── REMOTE URL ────────────────────────────────────────────────────────
        return _transcribe_url(source, cookies=cookies, extra_headers=extra_headers)


# ── Helpers for transcribe_video ─────────────────────────────────────────────

_WHISPER_SUPPORTED_EXTS = {
    ".flac", ".m4a", ".mp3", ".mp4", ".mpeg", ".mpga",
    ".oga", ".ogg", ".wav", ".webm", ".mov",
}


def _transcribe_local_file(filepath):
    """
    Transcribe a local video/audio file via OpenAI Whisper.

    Strategy:
      1. File ≤ 25 MB and supported extension → send directly to Whisper.
      2. File > 25 MB → extract audio with ffmpeg/imageio-ffmpeg, then Whisper.
      3. Unsupported extension → rename to .mp4 and try Whisper.
    """
    try:
        from openai import OpenAI
        client = OpenAI()
    except ImportError:
        return "Error: openai package is not installed."

    if not os.path.exists(filepath):
        return f"Error: File not found: {filepath}"

    ext = os.path.splitext(filepath)[1].lower()
    file_size_mb = os.path.getsize(filepath) / (1024 * 1024)

    # Strategy 1: send raw file directly (no ffmpeg needed)
    if ext in _WHISPER_SUPPORTED_EXTS and file_size_mb <= 24.5:
        print(f"[transcribe_video] Sending {file_size_mb:.1f} MB {ext} directly to Whisper…")
        try:
            with open(filepath, "rb") as f:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1", file=f, response_format="text"
                )
            text = str(transcript).strip()
            print(f"[transcribe_video] ✅ {len(text)} chars transcribed.")
            return text
        except Exception as e:
            return f"Error transcribing file with Whisper: {e}"

    # Strategy 2: file too large — extract audio first
    if file_size_mb > 24.5:
        print(f"[transcribe_video] File is {file_size_mb:.1f} MB (> 25 MB). Extracting audio…")
        ffmpeg_path = _get_ffmpeg_path()
        if not ffmpeg_path:
            return (
                f"Error: File is {file_size_mb:.1f} MB (exceeds 25 MB Whisper limit). "
                "Install ffmpeg or imageio-ffmpeg to compress it first."
            )
        audio_path = filepath + ".extracted.mp3"
        result = _extract_audio_to_mp3(filepath, audio_path, ffmpeg_path)
        if result.startswith("Error"):
            return result
        try:
            audio_size_mb = os.path.getsize(audio_path) / (1024 * 1024)
            if audio_size_mb > 24.5:
                return (
                    f"Error: Extracted audio is {audio_size_mb:.1f} MB — still exceeds 25 MB Whisper limit. "
                    "Try a shorter video."
                )
            print(f"[transcribe_video] Sending {audio_size_mb:.1f} MB mp3 to Whisper…")
            with open(audio_path, "rb") as f:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1", file=f, response_format="text"
                )
            return str(transcript).strip()
        except Exception as e:
            return f"Error transcribing extracted audio with Whisper: {e}"
        finally:
            try:
                os.remove(audio_path)
            except Exception:
                pass

    # Strategy 3: unsupported extension — rename to .mp4 and try Whisper
    print(f"[transcribe_video] Unsupported extension {ext}, renaming to .mp4 for Whisper…")
    mp4_path = filepath + ".whisper.mp4"
    try:
        import shutil as _shutil
        _shutil.copy2(filepath, mp4_path)
        with open(mp4_path, "rb") as f:
            transcript = client.audio.transcriptions.create(
                model="whisper-1", file=f, response_format="text"
            )
        return str(transcript).strip()
    except Exception as e:
        return f"Error transcribing video with Whisper: {e}"
    finally:
        try:
            os.remove(mp4_path)
        except Exception:
            pass


def _transcribe_url(video_url, cookies=None, extra_headers=None):
    """
    Transcribe a remote video/audio URL.

    Routes:
      - Loom URLs          → transcribe_loom()
      - HLS (.m3u8) URLs   → yt-dlp with ffmpeg_location (imageio-ffmpeg fallback)
      - Direct file URLs   → requests download → Whisper
      - Generic URLs       → yt-dlp with ffmpeg_location fallback
    """
    # ── Loom ──────────────────────────────────────────────────────────────────
    if "loom.com" in video_url:
        print(f"[transcribe_video] Detected Loom URL, using transcribe_loom()…")
        return transcribe_loom(video_url)

    tmp_dir = tempfile.mkdtemp()
    try:
        req_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0",
            "Referer": "https://www.skool.com/",
            "Origin": "https://www.skool.com",
        }
        if extra_headers:
            req_headers.update(extra_headers)

        ffmpeg_path = _get_ffmpeg_path()
        ffmpeg_dir = _get_ffmpeg_dir()

        # ── HLS (.m3u8) stream ────────────────────────────────────────────────
        if ".m3u8" in video_url:
            try:
                import yt_dlp
            except ImportError:
                return "Error: yt-dlp not installed. Run: pip install yt-dlp"

            ydl_opts = {
                "format": "bestaudio/best",
                "outtmpl": os.path.join(tmp_dir, "audio.%(ext)s"),
                "quiet": True,
                "no_warnings": True,
                "http_headers": req_headers,
            }
            if ffmpeg_dir:
                ydl_opts["ffmpeg_location"] = ffmpeg_dir
                ydl_opts["postprocessors"] = [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "128",
                }]
                print(f"[transcribe_video] HLS — using ffmpeg from: {ffmpeg_dir}")
            else:
                print("[transcribe_video] WARNING: ffmpeg not found — HLS download may fail.")

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([video_url])

            files = os.listdir(tmp_dir)
            if not files:
                return "Error: yt-dlp produced no output for HLS stream."

            audio_file = next((f for f in files if f.endswith(".mp3")), None)
            if not audio_file:
                raw = os.path.join(tmp_dir, files[0])
                audio_path = os.path.join(tmp_dir, "audio.mp3")
                audio_path = _extract_audio_to_mp3(raw, audio_path, ffmpeg_path)
                if audio_path.startswith("Error"):
                    return audio_path
            else:
                audio_path = os.path.join(tmp_dir, audio_file)

            return _whisper_transcribe(audio_path)

        # ── Direct file URL (mp4, webm, m4a, etc.) ───────────────────────────
        is_direct = any(
            video_url.lower().endswith(ext)
            for ext in (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4a", ".mp3", ".wav", ".ts")
        )
        if is_direct:
            print(f"[transcribe_video] Direct file URL — downloading with requests…")
            ext = os.path.splitext(video_url.split("?")[0])[1].lower() or ".mp4"
            video_path = os.path.join(tmp_dir, f"video{ext}")
            with requests.get(video_url, headers=req_headers, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(video_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)

            file_size_mb = os.path.getsize(video_path) / (1024 * 1024)
            if file_size_mb > 24.5 or ext not in _WHISPER_SUPPORTED_EXTS:
                # Extract audio first
                audio_path = os.path.join(tmp_dir, "audio.mp3")
                audio_path = _extract_audio_to_mp3(video_path, audio_path, ffmpeg_path)
                if audio_path.startswith("Error"):
                    return audio_path
            else:
                audio_path = video_path

            return _whisper_transcribe(audio_path)

        # ── Generic URL (YouTube, Vimeo, etc.) via yt-dlp ────────────────────
        try:
            import yt_dlp
        except ImportError:
            return "Error: yt-dlp not installed. Run: pip install yt-dlp"

        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(tmp_dir, "audio.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
        }
        if ffmpeg_dir:
            ydl_opts["ffmpeg_location"] = ffmpeg_dir
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "128",
            }]
            print(f"[transcribe_video] Generic URL — using ffmpeg from: {ffmpeg_dir}")
        else:
            # No ffmpeg: pick a format Whisper accepts natively
            ydl_opts["format"] = (
                "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio[ext=ogg]/bestaudio"
            )
            print("[transcribe_video] No ffmpeg — downloading native audio format for Whisper.")

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])

        files = [f for f in os.listdir(tmp_dir)
                 if not f.endswith(".ytdl") and not f.endswith(".part")]
        if not files:
            return "Error: yt-dlp produced no output."

        audio_file = (
            next((f for f in files if f.endswith(".mp3")), None)
            or next((f for f in files if f.endswith(".m4a")), None)
            or next((f for f in files if f.endswith(".webm")), None)
            or files[0]
        )
        audio_path = os.path.join(tmp_dir, audio_file)

        # Rename to supported extension if needed
        ext = os.path.splitext(audio_path)[1].lower()
        if ext not in _WHISPER_SUPPORTED_EXTS:
            new_path = audio_path + ".mp4"
            import shutil as _shutil
            _shutil.copy2(audio_path, new_path)
            audio_path = new_path

        return _whisper_transcribe(audio_path)

    except Exception as e:
        return f"Error transcribing URL {video_url}: {e}"
    finally:
        for f in os.listdir(tmp_dir):
            try:
                os.remove(os.path.join(tmp_dir, f))
            except Exception:
                pass
        try:
            os.rmdir(tmp_dir)
        except Exception:
            pass


# ---------------------------------------------------------
# Loom Transcription
# ---------------------------------------------------------

def transcribe_loom(loom_url):
    """
    Stage 2+3 for Loom videos.

    Strategy (fastest first):
      1. Fetch Loom transcript via Loom's public API (free, instant)
      2. Fetch subtitles from the Loom embed page
      3. Download audio via yt-dlp + Whisper fallback

    loom_url: https://www.loom.com/share/<id>  OR  /embed/<id>
    Returns transcript text or error string.
    """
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
                    print(f"[Loom] ✅ Got transcript via API ({len(text)} chars)")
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

    # --- Strategy 3: yt-dlp + Whisper ---
    print(f"[Loom] Falling back to yt-dlp + Whisper for {share_url}")
    try:
        import yt_dlp
    except ImportError:
        return "Error: yt-dlp not installed. Run: pip install yt-dlp"

    tmp_dir = tempfile.mkdtemp()
    try:
        ffmpeg_path = _get_ffmpeg_path()
        ffmpeg_dir = _get_ffmpeg_dir()

        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(tmp_dir, "audio.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
        }

        # Always tell yt-dlp where ffmpeg lives (required for HLS and post-processing)
        if ffmpeg_dir:
            ydl_opts["ffmpeg_location"] = ffmpeg_dir
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "128",
            }]
            print(f"[Loom] Using ffmpeg from: {ffmpeg_dir}")
        else:
            print("[Loom] WARNING: ffmpeg not found — yt-dlp may fail for HLS streams. "
                  "Install ffmpeg or run: pip install imageio-ffmpeg")

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([share_url])

        files = os.listdir(tmp_dir)
        if not files:
            return "Error: yt-dlp produced no output for Loom video."

        audio_file = next((f for f in files if f.endswith(".mp3")), None)
        if not audio_file:
            raw = os.path.join(tmp_dir, files[0])
            audio_path = os.path.join(tmp_dir, "audio.mp3")
            audio_path = _extract_audio_to_mp3(raw, audio_path, ffmpeg_path)
            if audio_path.startswith("Error"):
                return audio_path
        else:
            audio_path = os.path.join(tmp_dir, audio_file)

        return _whisper_transcribe(audio_path)

    except Exception as e:
        return f"Error transcribing Loom video {share_url}: {e}"
    finally:
        for f in os.listdir(tmp_dir):
            try:
                os.remove(os.path.join(tmp_dir, f))
            except Exception:
                pass
        try:
            os.rmdir(tmp_dir)
        except Exception:
            pass


def transcribe_skool_video(video_src, cookies=None, extra_headers=None):
    """
    Stage 2+3 for Skool/Mux videos.

    Skool's <video src=""> is empty in static HTML because the real URL is
    injected by JavaScript after authentication. This function handles:

    Case A: video_src is a real URL (m3u8 or mp4) — download directly with
            authenticated cookies/headers, then Whisper-transcribe.
    Case B: video_src is None/empty — we cannot download without the browser
            session. Caller should use transcribe_skool_page_with_browser().

    Returns transcript text or error string.
    """
    if not video_src or not video_src.startswith("http"):
        return (
            "Error: Skool video src is empty. "
            "The real video URL is loaded by JavaScript after login. "
            "Use the 'Login-Protected URL' tab with your Skool credentials, "
            "or paste the Skool page URL into the Skool Video tab."
        )

    tmp_dir = tempfile.mkdtemp()
    try:
        ffmpeg_path = _get_ffmpeg_path()
        req_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0",
            "Referer": "https://www.skool.com/",
            "Origin": "https://www.skool.com",
        }
        if extra_headers:
            req_headers.update(extra_headers)

        # Build cookie jar
        cookie_jar = None
        if cookies:
            import http.cookiejar
            cookie_jar = requests.cookies.RequestsCookieJar()
            if isinstance(cookies, dict):
                for k, v in cookies.items():
                    cookie_jar.set(k, v)

        # --- m3u8 HLS stream: use yt-dlp ---
        if ".m3u8" in video_src:
            try:
                import yt_dlp
            except ImportError:
                return "Error: yt-dlp not installed. Run: pip install yt-dlp"

            ffmpeg_dir = _get_ffmpeg_dir()

            ydl_opts = {
                "format": "bestaudio/best",
                "outtmpl": os.path.join(tmp_dir, "audio.%(ext)s"),
                "quiet": True,
                "no_warnings": True,
                "http_headers": req_headers,
            }

            # HLS (.m3u8) streams REQUIRE ffmpeg to mux segments — always set location
            if ffmpeg_dir:
                ydl_opts["ffmpeg_location"] = ffmpeg_dir
                ydl_opts["postprocessors"] = [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "128",
                }]
                print(f"[Skool] Using ffmpeg from: {ffmpeg_dir}")
            else:
                print("[Skool] WARNING: ffmpeg not found — HLS stream download will likely fail. "
                      "Install ffmpeg or run: pip install imageio-ffmpeg")

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([video_src])

            files = os.listdir(tmp_dir)
            if not files:
                return "Error: yt-dlp produced no output for Skool/Mux video."

            audio_file = next((f for f in files if f.endswith(".mp3")), None)
            if not audio_file:
                raw = os.path.join(tmp_dir, files[0])
                audio_path = os.path.join(tmp_dir, "audio.mp3")
                audio_path = _extract_audio_to_mp3(raw, audio_path, ffmpeg_path)
                if audio_path.startswith("Error"):
                    return audio_path
            else:
                audio_path = os.path.join(tmp_dir, audio_file)

        else:
            # --- Direct mp4: stream download with auth headers ---
            video_path = os.path.join(tmp_dir, "video.mp4")
            with requests.get(
                video_src, headers=req_headers, cookies=cookie_jar,
                stream=True, timeout=120
            ) as r:
                r.raise_for_status()
                with open(video_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)

            audio_path = os.path.join(tmp_dir, "audio.mp3")
            audio_path = _extract_audio_to_mp3(video_path, audio_path, ffmpeg_path)
            if audio_path.startswith("Error"):
                return audio_path

        return _whisper_transcribe(audio_path)

    except Exception as e:
        return f"Error transcribing Skool video: {e}"
    finally:
        for f in os.listdir(tmp_dir):
            try:
                os.remove(os.path.join(tmp_dir, f))
            except Exception:
                pass
        try:
            os.rmdir(tmp_dir)
        except Exception:
            pass


def transcribe_skool_page_with_browser(
    page_url,
    login_url="https://www.skool.com/login",
    username="",
    password="",
):
    """
    Extract video info from extract_html_and_css()
    then transcribe it.
    """

    try:

        result = extract_html_and_css(
            page_url,
            username=username,
            password=password,
            login_url=login_url
        )

    except Exception as e:
        return f"Stage1 extraction failed: {e}"

    html = result.get("html", "")
    video_src = result.get("video_src")
    storyboard_vtt = result.get("storyboard_vtt")
    video_urls = result.get("video_urls", [])
    mux_video = result.get("mux_video")

    transcripts = []

    # ── Priority 1: Mux HLS stream (most reliable for Skool) ──────────────────
    if mux_video and isinstance(mux_video, dict):
        hls_url = mux_video.get("hls_url")
        if hls_url and hls_url.startswith("http"):
            print(f"[video_extractor] Transcribing Mux HLS stream: {hls_url[:80]}…")
            text = transcribe_skool_video(hls_url)
            if not text.startswith("Error"):
                transcripts.append(text)
            else:
                print(f"[video_extractor] Mux HLS transcription failed: {text}")

    # ── Priority 2: Loom embeds found in video_urls ───────────────────────────
    for item in video_urls:
        url = item["url"] if isinstance(item, dict) else item
        item_type = item.get("type", "") if isinstance(item, dict) else ""

        if "loom.com" in url:
            print(f"[video_extractor] Transcribing Loom: {url[:80]}…")
            text = transcribe_loom(url)
            if not text.startswith("Error"):
                transcripts.append(text)
            else:
                print(f"[video_extractor] Loom transcription failed: {text}")

        elif item_type in ("hls", "mux-hls", "mp4") and not transcripts:
            # Only use generic HLS/MP4 if we haven't already got a transcript
            print(f"[video_extractor] Transcribing {item_type} stream: {url[:80]}…")
            text = transcribe_skool_video(url)
            if not text.startswith("Error"):
                transcripts.append(text)

    # ── Priority 3: Bare video_src from HTML (usually empty on Skool) ─────────
    if not transcripts and video_src and video_src.startswith("http"):
        print(f"[video_extractor] Transcribing video_src: {video_src[:80]}…")
        text = transcribe_skool_video(video_src)
        if not text.startswith("Error"):
            transcripts.append(text)

    # ── Priority 4: Subtitle/VTT (only real .vtt files, not storyboard images) ─
    if storyboard_vtt:
        is_image = any(ext in storyboard_vtt for ext in (".jpg", ".jpeg", ".png", ".webp", "storyboard.jpg"))
        is_storyboard_image = "image.mux.com" in storyboard_vtt
        is_real_vtt = storyboard_vtt.endswith(".vtt") or "storyboard.vtt" in storyboard_vtt

        if is_real_vtt and not is_image and not is_storyboard_image:
            try:
                r = requests.get(storyboard_vtt, timeout=10)
                if r.ok and "WEBVTT" in r.text[:30]:
                    parsed = _parse_vtt(r.text)
                    if parsed.strip():
                        print(f"[video_extractor] Got VTT subtitles ({len(parsed)} chars)")
                        transcripts.append(parsed)
            except Exception as e:
                print(f"[video_extractor] VTT fetch failed: {e}")

    if transcripts:
        return "\n\n".join(transcripts)

    return "Error: No transcribable video found on this page. The page may require login or the video URL could not be intercepted."
