import requests
from bs4 import BeautifulSoup
import os
import tempfile
import re


def _html_to_clean_text(html):
    """Convert raw HTML to clean plain text."""
    soup = BeautifulSoup(html, 'html.parser')
    for script in soup(["script", "style"]):
        script.extract()
    text = soup.get_text()
    lines = (line.strip() for line in text.splitlines())
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    return '\n'.join(chunk for chunk in chunks if chunk)


def scrape_website(url):
    """
    Scrape a public URL (no login required).

    Automatically handles:
    - Google Drive file links  → extracts transcript/text document
    - Google Docs links        → exports as plain text
    - YouTube / video URLs     → fetches captions or transcribes audio
    - Regular web pages        → extracts visible text from HTML
    """
    # ── Google Drive / Google Docs ─────────────────────────────────────────────
    is_gdrive = 'drive.google.com' in url or 'docs.google.com' in url
    if is_gdrive:
        print(f"[scrape_website] Detected Google Drive/Docs link: {url}")
        text = _fetch_gdrive_transcript(url)
        if text:
            print(f"[scrape_website] ✅ Got Drive/Docs content ({len(text)} chars)")
            return text
        # If it's a video on Drive, fall through to video transcription
        print("[scrape_website] No text doc found, trying as video...")
        result = download_and_transcribe_video_url(url)
        if not result.startswith("Error"):
            return result
        return f"Error: Could not extract content from Google Drive link. Make sure the file is publicly shared. Details: {result}"

    # ── YouTube / video URLs ───────────────────────────────────────────────────
    is_youtube = any(h in url for h in ['youtube.com', 'youtu.be'])
    is_video_ext = any(url.lower().endswith(ext) for ext in ['.mp4', '.mov', '.avi', '.mkv', '.m3u8'])
    if is_youtube or is_video_ext:
        print(f"[scrape_website] Detected video URL: {url}")
        result = download_and_transcribe_video_url(url)
        if not result.startswith("Error"):
            return result
        return result

    # ── Regular web page ───────────────────────────────────────────────────────
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            )
        }
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        return _html_to_clean_text(response.text)
    except Exception as e:
        return f"Error scraping {url}: {str(e)}"


# ─────────────────────────────────────────────────────────────────────────────
# FFMPEG / AUDIO HELPERS
# ─────────────────────────────────────────────────────────────────────────────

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


def _extract_audio(input_path, output_mp3_path, ffmpeg_path=None):
    """
    Extract audio from a video/audio file and save as mp3.
    Uses ffmpeg if available, otherwise falls back to moviepy.
    Returns output_mp3_path on success, or an error string starting with 'Error:'.
    """
    # ── Try ffmpeg ─────────────────────────────────────────────────────────────
    if ffmpeg_path:
        try:
            import subprocess
            result = subprocess.run(
                [
                    ffmpeg_path, "-y", "-i", input_path,
                    "-vn", "-acodec", "libmp3lame",
                    "-ar", "16000", "-ac", "1", "-q:a", "4",
                    output_mp3_path
                ],
                capture_output=True, timeout=600
            )
            if result.returncode == 0 and os.path.exists(output_mp3_path):
                print(f"[ffmpeg] Audio extracted to {output_mp3_path}")
                return output_mp3_path
            else:
                err = result.stderr.decode(errors='ignore')
                print(f"[ffmpeg] Failed: {err[:300]}")
        except Exception as e:
            print(f"[ffmpeg] Exception: {e}")

    # ── Try moviepy ────────────────────────────────────────────────────────────
    try:
        from moviepy.editor import VideoFileClip, AudioFileClip
        try:
            clip = VideoFileClip(input_path)
            audio = clip.audio
        except Exception:
            clip = None
            audio = AudioFileClip(input_path)

        if audio is None:
            return "Error: No audio track found in the file."

        audio.write_audiofile(
            output_mp3_path, fps=16000, nbytes=2,
            codec='libmp3lame', logger=None
        )
        if clip:
            clip.close()
        print(f"[moviepy] Audio extracted to {output_mp3_path}")
        return output_mp3_path

    except ImportError:
        pass
    except Exception as e:
        print(f"[moviepy] Failed: {e}")

    return (
        "Error: Could not extract audio. "
        "Install ffmpeg (https://ffmpeg.org) or run: pip install imageio-ffmpeg moviepy"
    )


def _download_gdrive_file(file_id, dest_dir):
    """
    Download a file from Google Drive by file ID.
    Handles the virus-scan warning page for large files.
    Returns the local file path on success, or an error string.
    """
    session = requests.Session()
    base_url = "https://drive.google.com/uc"

    # First request — may get a confirmation page for large files
    resp = session.get(base_url, params={"id": file_id, "export": "download"}, stream=True)

    # Check for virus-scan confirmation token
    token = None
    for key, value in resp.cookies.items():
        if key.startswith("download_warning"):
            token = value
            break

    # Also check in response content for newer Google Drive format
    if not token and resp.headers.get("Content-Type", "").startswith("text/html"):
        content = resp.text
        match = re.search(r'confirm=([0-9A-Za-z_\-]+)', content)
        if match:
            token = match.group(1)

    if token:
        resp = session.get(
            base_url,
            params={"id": file_id, "export": "download", "confirm": token},
            stream=True
        )

    # Determine file extension from Content-Disposition or Content-Type
    content_disp = resp.headers.get("Content-Disposition", "")
    ext_match = re.search(r'filename[^;=\n]*=.*?\.(\w+)', content_disp)
    ext = ext_match.group(1) if ext_match else "mp4"

    out_path = os.path.join(dest_dir, f"gdrive_video.{ext}")

    # Stream download
    total = 0
    with open(out_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1024 * 1024):  # 1 MB chunks
            if chunk:
                f.write(chunk)
                total += len(chunk)

    if total < 1000:
        return "Error: Google Drive download failed – file may be private or link expired."

    print(f"[GDrive] Downloaded {total / (1024*1024):.1f} MB to {out_path}")
    return out_path


def _fetch_youtube_transcript(video_url):
    """
    Fetch the existing captions/transcript from a YouTube video.
    Uses youtube-transcript-api — no audio download, no Whisper cost.
    Returns transcript text or None if not available.
    """
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        import urllib.parse as urlparse

        # Extract video ID from URL
        parsed = urlparse.urlparse(video_url)
        if parsed.hostname in ('youtu.be',):
            video_id = parsed.path.lstrip('/')
        else:
            qs = urlparse.parse_qs(parsed.query)
            video_id = qs.get('v', [None])[0]

        if not video_id:
            return None

        # Try to get transcript (auto-generated or manual captions)
        transcript_list = YouTubeTranscriptApi.get_transcript(
            video_id,
            languages=['en', 'en-US', 'en-GB', 'a.en']  # prefer English
        )
        # Combine all caption segments into plain text
        full_text = ' '.join(seg['text'] for seg in transcript_list)
        return full_text.strip()

    except Exception:
        return None  # No captions available


def _fetch_subtitle_from_page(page_html, base_url=""):
    """
    Look for subtitle/caption files (.vtt, .srt) linked in the page HTML.
    Returns transcript text or None.
    """
    try:
        soup = BeautifulSoup(page_html, 'html.parser')
        # print("[VideoExtract] Looking for subtitle files in page HTML...",soup)
        # Check <track> tags (standard HTML5 subtitle tracks)
        for track in soup.find_all('track'):
            kind = track.get('kind', '').lower()
            src = track.get('src', '')
            if kind in ('subtitles', 'captions', '') and src:
                # Make absolute URL
                if src.startswith('//'):
                    src = 'https:' + src
                elif src.startswith('/'):
                    from urllib.parse import urlparse
                    parsed = urlparse(base_url)
                    src = f"{parsed.scheme}://{parsed.netloc}{src}"

                # Download the subtitle file
                resp = requests.get(src, timeout=10)
                if resp.ok:
                    print(f"[VideoExtract] Found subtitle file: {src}", _parse_subtitle_text(resp.text))
                    return _parse_subtitle_text(resp.text)

        # Check for .vtt or .srt URLs in the page source
        vtt_matches = re.findall(r'https?://[^\s"\'<>]+\.vtt[^\s"\'<>]*', page_html)
        srt_matches = re.findall(r'https?://[^\s"\'<>]+\.srt[^\s"\'<>]*', page_html)
        for sub_url in (vtt_matches + srt_matches)[:3]:
            try:
                resp = requests.get(sub_url, timeout=10)
                if resp.ok:
                    return _parse_subtitle_text(resp.text)
            except Exception:
                continue

    except Exception:
        pass
    return None


def _parse_subtitle_text(content):
    """Strip timing lines from .vtt or .srt content, return plain text."""
    lines = content.splitlines()
    text_lines = []
    for line in lines:
        line = line.strip()
        # Skip WebVTT header, timing lines, sequence numbers, empty lines
        if (not line
                or line == 'WEBVTT'
                or re.match(r'^\d+$', line)
                or re.match(r'[\d:,\. ]+ --> [\d:,\. ]+', line)
                or line.startswith('NOTE')
                or line.startswith('STYLE')):
            continue
        # Strip HTML tags from captions
        line = re.sub(r'<[^>]+>', '', line)
        if line:
            text_lines.append(line)
    return ' '.join(text_lines)


def _fetch_gdrive_transcript(url):
    """
    Handle Google Drive links that contain transcript documents.

    Supports:
    - Google Drive file view links (drive.google.com/file/d/ID/view)
    - Google Docs links (docs.google.com/document/d/ID)
    - Direct download links

    Returns transcript text or None if not a transcript document.
    """
    # ── Google Docs (docs.google.com/document/...) ────────────────────────────
    gdoc_match = re.search(r'docs\.google\.com/document/d/([a-zA-Z0-9_-]+)', url)
    if gdoc_match:
        doc_id = gdoc_match.group(1)
        export_url = f"https://docs.google.com/document/d/{doc_id}/export?format=txt"
        try:
            resp = requests.get(export_url, timeout=15)
            if resp.ok and len(resp.text) > 50:
                print(f"[GDrive] ✅ Got Google Doc text ({len(resp.text)} chars)")
                return resp.text
        except Exception as e:
            print(f"[GDrive] Google Doc export failed: {e}")
        return None

    # ── Google Drive file view (drive.google.com/file/d/ID/view) ─────────────
    gdrive_match = re.search(r'drive\.google\.com/file/d/([a-zA-Z0-9_-]+)', url)
    if not gdrive_match:
        return None

    file_id = gdrive_match.group(1)

    # Try to download the file directly
    session = requests.Session()
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0"}

    # First, get the file metadata page to determine file type
    view_url = f"https://drive.google.com/file/d/{file_id}/view"
    try:
        page_resp = session.get(view_url, headers=headers, timeout=10)
        page_html = page_resp.text

        # Check if it's a Google Doc/Slides/Sheets (embedded in Drive)
        if 'docs.google.com/document' in page_html:
            # It's a Google Doc embedded in Drive
            doc_match = re.search(r'docs\.google\.com/document/d/([a-zA-Z0-9_-]+)', page_html)
            if doc_match:
                doc_id = doc_match.group(1)
                export_url = f"https://docs.google.com/document/d/{doc_id}/export?format=txt"
                resp = session.get(export_url, timeout=15)
                if resp.ok and len(resp.text) > 50:
                    return resp.text

        # Check if page contains transcript text directly
        subtitle_text = _fetch_subtitle_from_page(page_html, url)
        if subtitle_text:
            return subtitle_text

    except Exception as e:
        print(f"[GDrive] Page fetch failed: {e}")

    # Try direct download as text/docx/pdf
    download_url = f"https://drive.google.com/uc?id={file_id}&export=download"
    try:
        resp = session.get(download_url, headers=headers, timeout=15, stream=True)

        content_type = resp.headers.get("Content-Type", "")
        content_disp = resp.headers.get("Content-Disposition", "")

        # If it's a text file, read directly
        if "text/plain" in content_type or content_disp.endswith('.txt"'):
            text = resp.text
            if len(text) > 50:
                print(f"[GDrive] ✅ Got text file ({len(text)} chars)")
                return text

        # If it's a Word document, save and extract
        if ("application/vnd.openxmlformats" in content_type or
                ".docx" in content_disp):
            tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    tmp.write(chunk)
            tmp.close()
            text = extract_text_from_docx(tmp.name)
            os.unlink(tmp.name)
            if text and len(text) > 50:
                print(f"[GDrive] ✅ Got DOCX text ({len(text)} chars)")
                return text

        # If it's a PDF, save and extract
        if "application/pdf" in content_type or ".pdf" in content_disp:
            tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    tmp.write(chunk)
            tmp.close()
            text = extract_text_from_pdf(tmp.name)
            os.unlink(tmp.name)
            if text and len(text) > 50:
                print(f"[GDrive] ✅ Got PDF text ({len(text)} chars)")
                return text

    except Exception as e:
        print(f"[GDrive] Direct download failed: {e}")

    return None  # Not a transcript document — caller should try video download


def download_and_transcribe_video_url(video_url):
    """
    Get the transcript/text content of a video URL.

    Strategy (fastest → slowest, cheapest → most expensive):
    0. Google Drive transcript docs – read text directly (instant, free)
    1. YouTube captions  – instant, free, no audio download
    2. Subtitle files    – look for .vtt/.srt in page HTML
    3. Whisper fallback  – download audio + transcribe (only if above fail)

    Returns transcript text, or an error string starting with 'Error:'.
    """
    # ── Strategy 0: Google Drive transcript document ───────────────────────────
    is_gdrive = 'drive.google.com' in video_url or 'docs.google.com' in video_url
    if is_gdrive:
        print(f"[VideoExtract] Checking Google Drive for transcript: {video_url}")
        gdrive_text = _fetch_gdrive_transcript(video_url)
        if gdrive_text:
            print(f"[VideoExtract] ✅ Got Google Drive transcript ({len(gdrive_text)} chars)")
            return gdrive_text
        print("[VideoExtract] No transcript doc found in Drive, trying video download...")

    # ── Strategy 1: YouTube built-in captions ─────────────────────────────────
    is_youtube = any(h in video_url for h in ['youtube.com', 'youtu.be'])
    if is_youtube:
        print(f"[VideoExtract] Trying YouTube captions for: {video_url}")
        transcript = _fetch_youtube_transcript(video_url)
        if transcript:
            print(f"[VideoExtract] ✅ Got YouTube captions ({len(transcript)} chars)")
            return transcript
        print("[VideoExtract] No YouTube captions found, trying audio fallback...")

    # ── Strategy 2: Look for subtitle files in the page ───────────────────────
    if not is_gdrive:  # Skip for GDrive (already checked above)
        try:
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0"}
            page_resp = requests.get(video_url, headers=headers, timeout=10)
            if page_resp.ok:
                subtitle_text = _fetch_subtitle_from_page(page_resp.text, video_url)
                if subtitle_text:
                    print(f"[VideoExtract] ✅ Got subtitles from page ({len(subtitle_text)} chars)")
                    return subtitle_text
        except Exception:
            pass

    # ── Strategy 3: Download audio + Whisper transcription ────────────────────
    print(f"[VideoExtract] Falling back to audio download + Whisper for: {video_url}")

    try:
        from openai import OpenAI
        client = OpenAI()
    except ImportError:
        return "Error: openai package is not installed."

    tmp_dir = tempfile.mkdtemp()

    try:
        # ── Get ffmpeg path (use imageio-ffmpeg if system ffmpeg not found) ────
        ffmpeg_path = _get_ffmpeg_path()

        # ── Handle Google Drive links specially ───────────────────────────────
        gdrive_match = re.search(
            r'drive\.google\.com/file/d/([a-zA-Z0-9_-]+)', video_url
        )
        if gdrive_match:
            file_id = gdrive_match.group(1)
            video_path = _download_gdrive_file(file_id, tmp_dir)
            if video_path.startswith("Error"):
                return video_path
            # Extract audio from the downloaded file using ffmpeg/moviepy
            audio_path = os.path.join(tmp_dir, "audio.mp3")
            audio_path = _extract_audio(video_path, audio_path, ffmpeg_path)
            if audio_path.startswith("Error"):
                return audio_path
        else:
            # ── Use yt-dlp for YouTube, Vimeo, and other platforms ────────────
            try:
                import yt_dlp
            except ImportError:
                return "Error: yt-dlp is not installed. Run: pip install yt-dlp"

            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'outtmpl': os.path.join(tmp_dir, 'audio.%(ext)s'),
                # No postprocessors by default — avoids ffmpeg/ffprobe requirement
                'postprocessors': [],
                'prefer_ffmpeg': False,
            }

            if ffmpeg_path:
                # ffmpeg available: convert to mp3 for smallest Whisper upload
                ydl_opts['format'] = 'bestaudio/best'
                ydl_opts['postprocessors'] = [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '128',
                }]
                if ffmpeg_path != 'ffmpeg':
                    ydl_opts['ffmpeg_location'] = os.path.dirname(ffmpeg_path)
            else:
                # No ffmpeg: download a format Whisper accepts natively
                # m4a and webm audio-only tracks work directly with Whisper API
                ydl_opts['format'] = (
                    'bestaudio[ext=m4a]/bestaudio[ext=webm]'
                    '/bestaudio[ext=ogg]/bestaudio'
                )

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([video_url])

            # Find downloaded file
            files = [f for f in os.listdir(tmp_dir)
                     if not f.endswith('.ytdl') and not f.endswith('.part')]
            if not files:
                return "Error: Download failed – no file produced."

            # Prefer mp3 (if ffmpeg converted), then m4a, then anything else
            audio_file = (
                next((f for f in files if f.endswith('.mp3')), None)
                or next((f for f in files if f.endswith('.m4a')), None)
                or next((f for f in files if f.endswith('.webm')), None)
                or files[0]
            )
            audio_path = os.path.join(tmp_dir, audio_file)

            # If file is not a Whisper-supported extension, rename to .mp4
            WHISPER_EXTS = {'.flac', '.m4a', '.mp3', '.mp4', '.mpeg',
                            '.mpga', '.oga', '.ogg', '.wav', '.webm'}
            ext = os.path.splitext(audio_path)[1].lower()
            if ext not in WHISPER_EXTS:
                new_path = audio_path + '.mp4'
                import shutil as _shutil
                _shutil.copy2(audio_path, new_path)
                audio_path = new_path

        # ── Send to Whisper ───────────────────────────────────────────────────
        file_size_mb = os.path.getsize(audio_path) / (1024 * 1024)
        if file_size_mb > 24:
            return (
                f"Error: Audio file is {file_size_mb:.1f} MB which exceeds the "
                "25 MB Whisper API limit. Try a shorter video."
            )

        print(f"[VideoExtract] Sending {file_size_mb:.1f} MB to Whisper...")
        with open(audio_path, 'rb') as f:
            transcript = client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                response_format="text"
            )
        return str(transcript)

    except Exception as e:
        return f"Error transcribing video {video_url}: {str(e)}"
    finally:
        for fname in os.listdir(tmp_dir):
            try:
                os.remove(os.path.join(tmp_dir, fname))
            except Exception:
                pass
        try:
            os.rmdir(tmp_dir)
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# DOCUMENT HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def extract_text_from_docx(path):
    """Return the extracted text from a .docx file."""
    try:
        from docx import Document
        doc = Document(path)
        return '\n'.join(p.text for p in doc.paragraphs)
    except ImportError:
        raise RuntimeError("python-docx is required to process .docx files")
    except Exception as e:
        return f"Error reading docx: {e}"


def extract_text_from_pdf(path):
    """Return the extracted text from a PDF file."""
    try:
        import pdfplumber
        text = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                text.append(page.extract_text() or "")
        return '\n'.join(text)
    except ImportError:
        raise RuntimeError("pdfplumber is required to process PDF files")
    except Exception as e:
        return f"Error reading pdf: {e}"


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
