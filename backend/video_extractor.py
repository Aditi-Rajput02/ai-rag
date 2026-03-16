"""
video_extractor.py
==================
Extract video URLs from HTML and transcribe them.

Public API
----------
transcribe_loom(loom_url) -> str
transcribe_skool_video(video_src, cookies, headers) -> str
transcribe_skool_page_with_browser(page_url, login_url, username, password) -> str
"""
import os
import re
import tempfile
import requests
from bs4 import BeautifulSoup


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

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


def _extract_audio_to_mp3(input_path, output_path, ffmpeg_path=None):
    """Extract audio from video/audio file and save as mp3. Returns output_path or error string."""
    if ffmpeg_path:
        try:
            import subprocess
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


# ---------------------------------------------------------------------------
# Stage 1 – URL extraction
# ---------------------------------------------------------------------------

def extract_loom_urls_from_html(html):
    """
    Find all Loom video URLs in HTML.
    Handles both embed iframes and share links.
    Returns list of canonical loom share URLs like:
      https://www.loom.com/share/<id>
    """
    found = []
    soup = BeautifulSoup(html, "html.parser")

    # <iframe src="https://www.loom.com/embed/ID?...">
    for iframe in soup.find_all("iframe"):
        src = iframe.get("src", "")
        m = re.search(r"loom\.com/embed/([a-f0-9]+)", src)
        if m:
            found.append(f"https://www.loom.com/share/{m.group(1)}")

    # Any loom share/embed URL in raw HTML text
    for m in re.finditer(r"loom\.com/(?:share|embed)/([a-f0-9]+)", html):
        url = f"https://www.loom.com/share/{m.group(1)}"
        if url not in found:
            found.append(url)

    return found


def extract_skool_video_src(html, page_url="", cookies=None, headers=None):
    """
    Extract the real video src from a Skool page.

    Skool uses Mux and renders the <video src=""> dynamically via JS.
    Strategy:
      1. Parse <video src="..."> from HTML (works if JS already ran)
      2. Look for Mux stream URLs in raw HTML (m3u8 / mp4 patterns)
      3. Look for <track kind="subtitles"> and fetch the VTT file
         (the storyboard.vtt token URL in the HTML reveals the Mux asset ID)

    Returns dict: {
        "video_src": str or None,   # direct mp4/m3u8 URL
        "subtitle_url": str or None, # VTT subtitle URL if found
        "mux_asset_id": str or None, # Mux asset ID if detectable
    }
    """
    soup = BeautifulSoup(html, "html.parser")
    result = {"video_src": None, "subtitle_url": None, "mux_asset_id": None}

    # 1. <video src="...">
    video_tag = soup.find("video")
    if video_tag:
        src = video_tag.get("src", "").strip()
        if src and src.startswith("http"):
            result["video_src"] = src

        # <source src="..."> inside <video>
        source_tag = video_tag.find("source")
        if source_tag:
            src = source_tag.get("src", "").strip()
            if src and src.startswith("http"):
                result["video_src"] = src

        # <track kind="subtitles" src="...">
        for track in video_tag.find_all("track"):
            kind = track.get("kind", "").lower()
            src = track.get("src", "").strip()
            if kind in ("subtitles", "captions") and src.startswith("http"):
                result["subtitle_url"] = src

    # 2. Mux stream URLs in raw HTML
    mux_patterns = [
        r'(https?://stream\.mux\.com/[^\s"\'<>]+\.m3u8[^\s"\'<>]*)',
        r'(https?://stream\.mux\.com/[^\s"\'<>]+\.mp4[^\s"\'<>]*)',
        r'(https?://[^\s"\'<>]*mux\.com/[^\s"\'<>]+\.m3u8[^\s"\'<>]*)',
    ]
    for pat in mux_patterns:
        m = re.search(pat, html, re.IGNORECASE)
        if m and not result["video_src"]:
            result["video_src"] = m.group(1)

    # 3. Extract Mux asset ID from storyboard/thumbnail VTT token URL
    # Pattern: image.video.skool.com/<ASSET_ID>/storyboard.vtt
    mux_id_match = re.search(
        r'image\.video\.skool\.com/([A-Za-z0-9]+)/storyboard\.vtt', html
    )
    if mux_id_match:
        result["mux_asset_id"] = mux_id_match.group(1)

    # 4. Look for subtitle VTT in <track> tags anywhere in page
    if not result["subtitle_url"]:
        for track in soup.find_all("track"):
            kind = track.get("kind", "").lower()
            src = track.get("src", "").strip()
            if kind in ("subtitles", "captions") and src.startswith("http"):
                result["subtitle_url"] = src
                break

    return result


# ---------------------------------------------------------------------------
# Stage 2+3 – Download & Transcribe
# ---------------------------------------------------------------------------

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
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(tmp_dir, "audio.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
        }
        if ffmpeg_path:
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "128",
            }]
            if ffmpeg_path != "ffmpeg":
                ydl_opts["ffmpeg_location"] = os.path.dirname(ffmpeg_path)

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

            ydl_opts = {
                "format": "bestaudio/best",
                "outtmpl": os.path.join(tmp_dir, "audio.%(ext)s"),
                "quiet": True,
                "no_warnings": True,
                "http_headers": req_headers,
            }
            if ffmpeg_path:
                ydl_opts["postprocessors"] = [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "128",
                }]
                if ffmpeg_path != "ffmpeg":
                    ydl_opts["ffmpeg_location"] = os.path.dirname(ffmpeg_path)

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
    Use a real headless Chrome browser to:
      1. Log in to Skool with the provided credentials
      2. Navigate to the target page
      3. Wait for the <video src="..."> to be populated by JavaScript
      4. Intercept the real Mux stream URL from network requests
      5. Also grab any Loom iframes and subtitle tracks
      6. Transcribe all found videos

    This is the ONLY reliable way to get the Skool video stream URL
    because it is injected by JavaScript after authentication.

    Returns combined transcript text or error string.
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from webdriver_manager.chrome import ChromeDriverManager
    except ImportError:
        return (
            "Error: selenium or webdriver-manager not installed. "
            "Run: pip install selenium webdriver-manager"
        )

    driver = None
    try:
        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)
        options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )

        # Enable Chrome DevTools Protocol to capture network requests
        options.set_capability("goog:loggingPrefs", {"performance": "ALL"})

        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        wait = WebDriverWait(driver, 25)

        # --- Step 1: Login ---
        print(f"[SkoolBrowser] Opening login page: {login_url}")
        driver.get(login_url)
        import time
        time.sleep(2)

        # Fill email
        try:
            email_input = wait.until(EC.presence_of_element_located((By.NAME, "email")))
            email_input.clear()
            email_input.send_keys(username)
            time.sleep(0.4)
        except Exception:
            try:
                email_input = driver.find_element(By.CSS_SELECTOR, "input[type='email']")
                email_input.clear()
                email_input.send_keys(username)
            except Exception as e:
                return f"Error: Could not find email field on Skool login page: {e}"

        # Fill password
        try:
            pass_input = driver.find_element(By.NAME, "password")
            pass_input.clear()
            pass_input.send_keys(password)
            time.sleep(0.4)
        except Exception:
            try:
                pass_input = driver.find_element(By.CSS_SELECTOR, "input[type='password']")
                pass_input.clear()
                pass_input.send_keys(password)
            except Exception as e:
                return f"Error: Could not find password field on Skool login page: {e}"

        # Submit
        try:
            submit = driver.find_element(
                By.CSS_SELECTOR, "button[type='submit'], input[type='submit']"
            )
            submit.click()
        except Exception:
            from selenium.webdriver.common.keys import Keys
            pass_input.send_keys(Keys.RETURN)

        try:
            wait.until(EC.url_changes(login_url))
        except Exception:
            pass
        time.sleep(3)

        current = driver.current_url
        if "login" in current.lower() or "signin" in current.lower():
            body_text = driver.find_element(By.TAG_NAME, "body").text.lower()
            if any(w in body_text for w in ["invalid", "incorrect", "wrong", "error"]):
                return "Error: Skool login failed – check your email and password."
            return "Error: Still on login page after submit. May require 2FA or CAPTCHA."

        # --- Step 2: Navigate to target page ---
        print(f"[SkoolBrowser] Navigating to: {page_url}")
        driver.get(page_url)
        time.sleep(4)  # wait for JS to load video

        # --- Step 3: Try to get video src from DOM ---
        page_source = driver.page_source
        video_src = None
        try:
            video_el = driver.find_element(By.TAG_NAME, "video")
            video_src = driver.execute_script("return arguments[0].src;", video_el)
            if not video_src or not video_src.startswith("http"):
                video_src = None
                # Wait a bit more for JS to inject the src
                time.sleep(3)
                video_src = driver.execute_script("return arguments[0].src;", video_el)
                if not video_src or not video_src.startswith("http"):
                    video_src = None
        except Exception:
            pass

        # --- Step 4: Intercept Mux stream URL from network logs ---
        if not video_src:
            try:
                import json
                logs = driver.get_log("performance")
                for entry in logs:
                    msg = json.loads(entry["message"])["message"]
                    if msg.get("method") == "Network.requestWillBeSent":
                        url = msg.get("params", {}).get("request", {}).get("url", "")
                        if ("stream.mux.com" in url or "video.skool.com" in url) and (
                            ".m3u8" in url or ".mp4" in url
                        ):
                            video_src = url
                            print(f"[SkoolBrowser] ✅ Intercepted Mux URL from network: {video_src}")
                            break
            except Exception as e:
                print(f"[SkoolBrowser] Network log capture failed: {e}")

        # --- Step 5: Extract cookies for authenticated download ---
        selenium_cookies = driver.get_cookies()
        cookie_dict = {c["name"]: c["value"] for c in selenium_cookies}

        # --- Step 6: Transcribe all found videos ---
        parts = []
        errors = []

        # Subtitle tracks from page source
        soup = BeautifulSoup(page_source, "html.parser")
        for track in soup.find_all("track"):
            kind = track.get("kind", "").lower()
            src = track.get("src", "").strip()
            if kind in ("subtitles", "captions") and src.startswith("http"):
                try:
                    resp = requests.get(src, timeout=15)
                    if resp.ok and len(resp.text) > 50:
                        text = _parse_vtt(resp.text)
                        if text.strip():
                            print(f"[SkoolBrowser] ✅ Got subtitles from <track> ({len(text)} chars)")
                            parts.append(f"[Skool Video Subtitles]\n{text}")
                except Exception as e:
                    errors.append(f"Subtitle fetch: {e}")

        # Loom iframes
        for loom_url in extract_loom_urls_from_html(page_source):
            print(f"[SkoolBrowser] Transcribing Loom: {loom_url}")
            t = transcribe_loom(loom_url)
            if t.startswith("Error"):
                errors.append(f"Loom: {t}")
            else:
                parts.append(f"[Loom Video Transcript]\n{t}")

        # Skool/Mux video
        if video_src and not parts:
            print(f"[SkoolBrowser] Transcribing Skool video: {video_src}")
            t = transcribe_skool_video(video_src, cookies=cookie_dict)
            if t.startswith("Error"):
                errors.append(f"Skool video: {t}")
            else:
                parts.append(f"[Skool Video Transcript]\n{t}")
        elif not video_src and not parts:
            # Last resort: check page source for Mux asset ID
            skool_info = extract_skool_video_src(page_source, page_url)
            if skool_info["mux_asset_id"]:
                errors.append(
                    f"Found Mux asset ID {skool_info['mux_asset_id']} but could not get stream URL. "
                    "The video may require additional authentication or DRM."
                )
            else:
                errors.append("No video source found on the Skool page after login.")

        if parts:
            return "\n\n".join(parts)
        elif errors:
            return "Error (Skool browser scrape):\n" + "\n".join(errors)
        else:
            return "Error: No transcribable video content found on the Skool page."

    except Exception as e:
        return f"Error during Skool browser scrape: {e}"
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass
