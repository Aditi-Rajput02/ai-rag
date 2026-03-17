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


# ---------------------------------------------------------------------------
# Stage 1 – Playwright page renderer
# ---------------------------------------------------------------------------

def render_page_with_selenium(page_url, username="", password="", login_url=""):
    """
    Stage 1 (Selenium fallback): Render a JS-heavy page using Selenium + ChromeDriver.
    Returns: (page_source: str, intercepted_video_urls: list[str], cookies: dict)
    """
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
    import time

    intercepted_video_urls = []
    browser_cookies = {}  # will be populated after login

    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--window-size=1280,800")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    # Enable Chrome DevTools Protocol logging to capture network requests
    options.set_capability("goog:loggingPrefs", {"performance": "ALL"})

    # Use system ChromeDriver if available (Docker), else use webdriver-manager
    chrome_bin = os.environ.get("CHROME_BIN", "")
    chromedriver_path = os.environ.get("CHROMEDRIVER_PATH", "")

    if chrome_bin:
        options.binary_location = chrome_bin
        print(f"[Selenium] Using system Chromium: {chrome_bin}")

    if chromedriver_path and os.path.exists(chromedriver_path):
        service = Service(chromedriver_path)
        print(f"[Selenium] Using system ChromeDriver: {chromedriver_path}")
    else:
        service = Service(ChromeDriverManager().install())
        print("[Selenium] Using webdriver-manager ChromeDriver")

    driver = webdriver.Chrome(service=service, options=options)

    # Match actual video streams — exclude thumbnails, images, storyboards
    VIDEO_PATTERNS = re.compile(
        r"(stream\.mux\.com|\.m3u8|loom\.com/share|"
        r"vimeo\.com|youtube\.com/watch|youtu\.be|wistia\.com|bunny\.net)",
        re.IGNORECASE,
    )
    # Patterns to EXCLUDE (thumbnails, images, storyboards, VTT)
    EXCLUDE_PATTERNS = re.compile(
        r"(thumbnail|\.png|\.jpg|\.jpeg|\.gif|\.webp|storyboard|\.vtt|/poster)",
        re.IGNORECASE,
    )

    try:
        if username and password and login_url:
            print(f"[Selenium] Logging in at: {login_url}")
            driver.get(login_url)
            time.sleep(3)

            for selector in ['input[name="email"]', 'input[type="email"]', 'input[name="username"]']:
                try:
                    el = driver.find_element(By.CSS_SELECTOR, selector)
                    el.clear()
                    el.send_keys(username)
                    break
                except Exception:
                    continue

            for selector in ['input[name="password"]', 'input[type="password"]']:
                try:
                    el = driver.find_element(By.CSS_SELECTOR, selector)
                    el.clear()
                    el.send_keys(password)
                    break
                except Exception:
                    continue

            for selector in ['button[type="submit"]', 'input[type="submit"]']:
                try:
                    driver.find_element(By.CSS_SELECTOR, selector).click()
                    break
                except Exception:
                    continue

            time.sleep(5)
            print(f"[Selenium] After login URL: {driver.current_url}")

        print(f"[Selenium] Navigating to: {page_url}")
        driver.get(page_url)
        time.sleep(6)  # wait for JS to load video

        # Try clicking the play button to trigger video stream loading
        play_selectors = [
            "button.play-button", "button[aria-label='Play']", "button[title='Play']",
            ".vjs-big-play-button", ".play-btn", "[data-testid='play-button']",
            "video",  # clicking the video itself often starts playback
        ]
        for sel in play_selectors:
            try:
                el = driver.find_element(By.CSS_SELECTOR, sel)
                driver.execute_script("arguments[0].click();", el)
                print(f"[Selenium] Clicked play: {sel}")
                time.sleep(4)  # wait for stream URL to be requested
                break
            except Exception:
                continue

        # Extract video src from DOM
        try:
            video_src = driver.execute_script(
                "var v = document.querySelector('video'); return v ? v.src : '';"
            )
            if video_src and video_src.startswith("http") and not EXCLUDE_PATTERNS.search(video_src):
                intercepted_video_urls.append(video_src)
                print(f"[Selenium] ✅ Got video src: {video_src[:100]}")
            elif video_src:
                print(f"[Selenium] ⚠️  video.src is empty or excluded: {video_src[:80]}")
        except Exception:
            pass

        # Also check video.currentSrc (set after play starts)
        try:
            current_src = driver.execute_script(
                "var v = document.querySelector('video'); return v ? v.currentSrc : '';"
            )
            if current_src and current_src.startswith("http") and current_src not in intercepted_video_urls and not EXCLUDE_PATTERNS.search(current_src):
                intercepted_video_urls.append(current_src)
                print(f"[Selenium] ✅ Got video.currentSrc: {current_src[:100]}")
        except Exception:
            pass

        # Parse network logs for video URLs
        try:
            logs = driver.get_log("performance")
            for entry in logs:
                try:
                    msg = json.loads(entry["message"])
                    url = msg.get("message", {}).get("params", {}).get("request", {}).get("url", "")
                    if (url and VIDEO_PATTERNS.search(url)
                            and not EXCLUDE_PATTERNS.search(url)
                            and url not in intercepted_video_urls):
                        intercepted_video_urls.append(url)
                        print(f"[Selenium] 🎯 Network video: {url[:100]}")
                except Exception:
                    continue
        except Exception:
            pass

        # PRIMARY: Extract mux-video src directly via JS (Skool's custom element)
        try:
            mux_src = driver.execute_script("""
                var muxEl = document.querySelector('mux-video') || document.querySelector('mux-player');
                if (muxEl) {
                    var s = muxEl.getAttribute('src') || muxEl.src || '';
                    if (s && s.startsWith('http')) return s;
                }
                return '';
            """)
            if mux_src and mux_src.startswith("http") and not EXCLUDE_PATTERNS.search(mux_src):
                if mux_src not in intercepted_video_urls:
                    intercepted_video_urls.insert(0, mux_src)
                    print(f"[Selenium] ✅ Got mux-video src from DOM: {mux_src[:120]}")
        except Exception:
            pass

        # Also scan network logs for stream.video.skool.com and stream.mux.com
        try:
            logs = driver.get_log("performance")
            for entry in logs:
                try:
                    msg = json.loads(entry["message"])
                    url = msg.get("message", {}).get("params", {}).get("request", {}).get("url", "")
                    if not url:
                        continue
                    is_skool = "stream.video.skool.com" in url or "stream.mux.com" in url
                    is_sub = ".vtt" in url and ("skool.com" in url or "mux.com" in url) and "storyboard" not in url.lower()
                    if is_sub:
                        tag = f"__subtitle__{url}"
                        if tag not in intercepted_video_urls:
                            intercepted_video_urls.append(tag)
                            print(f"[Selenium] 📝 Subtitle VTT: {url[:100]}")
                    elif is_skool and not EXCLUDE_PATTERNS.search(url) and url not in intercepted_video_urls:
                        intercepted_video_urls.append(url)
                        print(f"[Selenium] 🎯 Skool/Mux stream: {url[:100]}")
                except Exception:
                    continue
        except Exception:
            pass

        # Extract subtitle/VTT track URLs from DOM for fallback
        try:
            tracks = driver.execute_script("""
                var tracks = document.querySelectorAll('track[kind="subtitles"], track[kind="captions"]');
                return Array.from(tracks).map(t => t.src).filter(s => s && s.startsWith('http'));
            """)
            for track_url in (tracks or []):
                if track_url not in intercepted_video_urls:
                    intercepted_video_urls.append(f"__subtitle__{track_url}")
                    print(f"[Selenium] 📝 Found subtitle track: {track_url[:80]}")
        except Exception:
            pass

        page_source = driver.page_source
    finally:
        driver.quit()

    print(f"[Selenium] ✅ Page rendered. Found {len(intercepted_video_urls)} video URL(s).")
    return page_source, intercepted_video_urls


def render_page_with_playwright(page_url, username="", password="", login_url=""):
    """
    Stage 1: Use Playwright to render a JS-heavy page.
    Falls back to Selenium if Playwright browser is not installed.
    Returns: (page_source: str, intercepted_video_urls: list[str])
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except ImportError:
        print("[Stage1] Playwright not installed, falling back to Selenium...")
        return render_page_with_selenium(page_url, username, password, login_url)

    intercepted_video_urls = []

    # Capture ALL common video CDN / streaming URLs — broad pattern
    VIDEO_PATTERNS = re.compile(
        r"(stream\.video\.skool\.com|stream\.mux\.com|video\.skool\.com|image\.video\.skool\.com"
        r"|\.m3u8"
        r"|loom\.com/share|loom\.com/embed"
        r"|youtube\.com/watch|youtu\.be/"
        r"|player\.vimeo\.com|vimeo\.com/\d"
        r"|wistia\.com|fast\.wistia"
        r"|bunny\.net"
        r"|\.mp4|\.webm|\.m4a"
        r")",
        re.IGNORECASE,
    )
    # Exclude thumbnails, images, storyboards, VTT, analytics
    EXCLUDE_PATTERNS = re.compile(
        r"(thumbnail|\.png|\.jpg|\.jpeg|\.gif|\.webp|storyboard|/poster|\.vtt"
        r"|analytics|tracking|beacon|pixel|gtm|ga\.js|fbevents)",
        re.IGNORECASE,
    )

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-blink-features=AutomationControlled",
                ],
            )
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/122.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800},
            )

            def on_request(request):
                url = request.url
                # Skip blob: URLs — they are in-browser MediaSource objects, not downloadable
                if url.startswith("blob:"):
                    return
                if VIDEO_PATTERNS.search(url) and not EXCLUDE_PATTERNS.search(url):
                    if url not in intercepted_video_urls:
                        intercepted_video_urls.append(url)
                        print(f"[Playwright] 🎯 Intercepted request: {url[:120]}")

            def on_response(response):
                url = response.url
                # Skip blob: URLs
                if url.startswith("blob:"):
                    return
                if VIDEO_PATTERNS.search(url) and not EXCLUDE_PATTERNS.search(url):
                    if url not in intercepted_video_urls:
                        intercepted_video_urls.append(url)
                        print(f"[Playwright] 🎯 Intercepted response: {url[:120]}")

            page = context.new_page()
            page.on("request", on_request)
            page.on("response", on_response)

            if username and password and login_url:
                print(f"[Playwright] Logging in at: {login_url}")
                page.goto(login_url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(2000)

                # Fill email
                for selector in ['input[name="email"]', 'input[type="email"]',
                                  'input[name="username"]', 'input[name="user"]']:
                    try:
                        page.wait_for_selector(selector, timeout=5000)
                        page.fill(selector, username, timeout=3000)
                        print(f"[Playwright] Filled email with selector: {selector}")
                        break
                    except Exception:
                        continue

                # Fill password
                for selector in ['input[name="password"]', 'input[type="password"]']:
                    try:
                        page.wait_for_selector(selector, timeout=5000)
                        page.fill(selector, password, timeout=3000)
                        print(f"[Playwright] Filled password with selector: {selector}")
                        break
                    except Exception:
                        continue

                # Submit
                for selector in ['button[type="submit"]', 'input[type="submit"]',
                                  'button:has-text("Sign in")', 'button:has-text("Log in")',
                                  'button:has-text("Login")', 'button:has-text("Continue")']:
                    try:
                        page.click(selector, timeout=3000)
                        print(f"[Playwright] Clicked submit: {selector}")
                        break
                    except Exception:
                        continue

                # Wait for redirect away from login page
                try:
                    page.wait_for_url(lambda u: "login" not in u, timeout=20000)
                except PWTimeout:
                    pass
                page.wait_for_timeout(3000)  # extra wait for session cookies to settle
                print(f"[Playwright] After login URL: {page.url}")

                # Print cookies for debug
                try:
                    _cookies = context.cookies()
                    print(f"[Playwright] Session cookies after login: {[c['name'] for c in _cookies]}")
                except Exception:
                    pass

            print(f"[Playwright] Navigating to: {page_url}")
            # Skool pages are React SPA — never reach networkidle
            # Use domcontentloaded + wait for JS hydration
            try:
                page.goto(page_url, wait_until="domcontentloaded", timeout=45000)
            except Exception as _nav_err:
                print(f"[Playwright] Navigation warning (continuing): {_nav_err}")

            # Wait for React to hydrate — try multiple content selectors
            _content_selectors = [
                "h1", "h2", "h3",
                "[class*='title']", "[class*='Title']",
                "[class*='lesson']", "[class*='Lesson']",
                "[class*='content']", "[class*='Content']",
                "main", "article",
                "mux-video", "mux-player", "video",
            ]
            _hydrated = False
            for _sel in _content_selectors:
                try:
                    page.wait_for_selector(_sel, timeout=8000)
                    _txt = page.inner_text(_sel) if _sel not in ("mux-video", "mux-player", "video") else ""
                    print(f"[Playwright] ✅ Content selector '{_sel}' found: {_txt[:80]!r}")
                    _hydrated = True
                    break
                except PWTimeout:
                    continue

            if not _hydrated:
                print("[Playwright] ⚠️  No content selector matched — waiting 10s for JS hydration...")
                page.wait_for_timeout(10000)
            else:
                # Extra wait for remaining JS (mux-player, video URLs, etc.)
                page.wait_for_timeout(5000)

            # Print page title for debug
            try:
                _title = page.title()
                print(f"[Playwright] Page title: {_title!r}")
            except Exception:
                pass

            # Print visible text from body for debug
            try:
                _body_text = page.inner_text("body")
                print(f"[Playwright] Body text preview (first 500 chars):\n{_body_text[:500]}")
            except Exception:
                pass

            # Try clicking play button to trigger HLS stream loading
            play_selectors = [
                "button.play-button", "button[aria-label='Play']", "button[title='Play']",
                ".vjs-big-play-button", ".play-btn", "[data-testid='play-button']",
                "video",
            ]
            for sel in play_selectors:
                try:
                    el = page.query_selector(sel)
                    if el:
                        el.click()
                        print(f"[Playwright] Clicked play: {sel}")
                        break
                except Exception:
                    continue

            # Wait for HLS stream requests to fire after play click
            page.wait_for_timeout(6000)

            # ── PRIMARY: Extract src from <mux-video> element (Skool's custom element) ──
            # The mux-video element has src="https://stream.video.skool.com/....m3u8?token=..."
            # This is the REAL HLS URL — not a blob: URL
            try:
                mux_src = page.evaluate("""
                    () => {
                        // Try <mux-video> element first (Skool's custom web component)
                        const muxEl = document.querySelector('mux-video');
                        if (muxEl) {
                            const s = muxEl.getAttribute('src') || muxEl.src || '';
                            if (s && s.startsWith('http')) return s;
                        }
                        // Also try mux-player
                        const muxPlayer = document.querySelector('mux-player');
                        if (muxPlayer) {
                            const s = muxPlayer.getAttribute('src') || muxPlayer.src || '';
                            if (s && s.startsWith('http')) return s;
                        }
                        return '';
                    }
                """)
                if mux_src and mux_src.startswith("http") and not EXCLUDE_PATTERNS.search(mux_src):
                    if mux_src not in intercepted_video_urls:
                        intercepted_video_urls.insert(0, mux_src)
                        print(f"[Playwright] ✅ Got mux-video src from DOM: {mux_src[:120]}")
            except Exception as e:
                print(f"[Playwright] mux-video DOM extraction failed: {e}")

            # ── SECONDARY: Extract subtitle track src from <mux-video> shadow DOM ──
            try:
                subtitle_src = page.evaluate("""
                    () => {
                        // Look for English CC subtitle track inside mux-video shadow DOM
                        const muxEl = document.querySelector('mux-video');
                        if (muxEl && muxEl.shadowRoot) {
                            const tracks = muxEl.shadowRoot.querySelectorAll('track[kind="subtitles"], track[kind="captions"]');
                            for (const t of tracks) {
                                if (t.src && t.src.startsWith('http')) return '__subtitle__' + t.src;
                            }
                        }
                        // Also check regular video element tracks
                        const tracks = document.querySelectorAll('track[kind="subtitles"], track[kind="captions"]');
                        for (const t of tracks) {
                            if (t.src && t.src.startsWith('http')) return '__subtitle__' + t.src;
                        }
                        return '';
                    }
                """)
                if subtitle_src and subtitle_src.startswith("__subtitle__"):
                    real_sub = subtitle_src[len("__subtitle__"):]
                    if real_sub not in intercepted_video_urls:
                        intercepted_video_urls.append(f"__subtitle__{real_sub}")
                        print(f"[Playwright] 📝 Found subtitle track in shadow DOM: {real_sub[:100]}")
            except Exception as e:
                print(f"[Playwright] Subtitle shadow DOM extraction failed: {e}")

            # ── TERTIARY: Check video.currentSrc (set after play starts) ──
            try:
                current_src = page.evaluate(
                    "() => { const v = document.querySelector('video'); return v ? v.currentSrc : ''; }"
                )
                if current_src:
                    print(f"[Playwright] video.currentSrc = {current_src[:100]}")
                    # blob: URLs are NOT downloadable — skip them
                    if current_src.startswith("http") and not EXCLUDE_PATTERNS.search(current_src):
                        if current_src not in intercepted_video_urls:
                            intercepted_video_urls.insert(0, current_src)
                            print(f"[Playwright] ✅ Got real video.currentSrc: {current_src[:100]}")
                    elif current_src.startswith("blob:"):
                        print(f"[Playwright] ⚠️  video.currentSrc is blob: — real HLS URL should be in mux-video src or network intercepts.")
            except Exception:
                pass

            # ── QUATERNARY: Scan page HTML for .m3u8 URLs in script tags ──
            try:
                page_html = page.content()
                for m in re.finditer(r'(https?://[^\s"\'\\<>]+\.m3u8[^\s"\'\\<>]*)', page_html):
                    url = m.group(1).rstrip("\"'\\")
                    if url not in intercepted_video_urls and not EXCLUDE_PATTERNS.search(url):
                        intercepted_video_urls.append(url)
                        print(f"[Playwright] 🎯 Found .m3u8 in page HTML: {url[:100]}")
                # Also scan for stream.video.skool.com URLs (may not have .m3u8 in the regex match)
                for m in re.finditer(r'(https?://stream\.video\.skool\.com/[^\s"\'\\<>]+)', page_html):
                    url = m.group(1).rstrip("\"'\\")
                    if url not in intercepted_video_urls and not EXCLUDE_PATTERNS.search(url):
                        intercepted_video_urls.insert(0, url)
                        print(f"[Playwright] 🎯 Found stream.video.skool.com in HTML: {url[:100]}")
            except Exception:
                pass

            page_source = page.content()
            browser.close()

        print(f"[Playwright] ✅ Page rendered. Intercepted {len(intercepted_video_urls)} video URL(s).")
        return page_source, intercepted_video_urls

    except Exception as pw_err:
        # Playwright binary not installed or other launch error — fall back to Selenium
        err_str = str(pw_err)
        if "Executable doesn't exist" in err_str or "BrowserType.launch" in err_str:
            print(f"[Stage1] Playwright browser not installed, falling back to Selenium... ({err_str[:80]})")
            return render_page_with_selenium(page_url, username, password, login_url)
        raise


# ---------------------------------------------------------------------------
# Stage 2 – Video URL extractor from rendered DOM
# ---------------------------------------------------------------------------

def extract_video_urls_from_dom(page_source, intercepted_urls=None):
    """
    Stage 2: Extract video URLs from intercepted network requests + rendered DOM.

    Accepted sources (in priority order):
      1. Subtitle VTT files (free, instant — no Whisper cost)
      2. Skool / Mux HLS streams (.m3u8)
      3. Loom share/embed URLs
      4. YouTube / youtu.be URLs
      5. Vimeo URLs
      6. Wistia / Bunny.net / generic video CDN URLs
      7. Direct .mp4 / .webm / .m4a URLs

    Returns list of dicts:
      [{"type": "subtitle"|"hls"|"loom"|"youtube"|"vimeo"|"mp4"|"generic",
        "url": str, "priority": int}]
    """
    results = []
    seen = set()
    intercepted_urls = intercepted_urls or []

    def add(type_, url, priority=5):
        url = url.strip().rstrip("\"'\\")
        if url and url not in seen and url.startswith("http"):
            seen.add(url)
            results.append({"type": type_, "url": url, "priority": priority})
            return True
        return False

    EXCLUDE = re.compile(
        r"(thumbnail|\.png|\.jpg|\.jpeg|\.gif|\.webp|storyboard|/poster)",
        re.IGNORECASE,
    )

    print(f"[Stage2] Processing {len(intercepted_urls)} intercepted URL(s)...")

    # ── 1. Process intercepted network URLs ──────────────────────────────
    for url in intercepted_urls:
        # Subtitle VTT URLs tagged with __subtitle__ prefix
        if url.startswith("__subtitle__"):
            real_url = url[len("__subtitle__"):]
            if real_url not in seen:
                seen.add(real_url)
                results.append({"type": "subtitle", "url": real_url, "priority": 0})
                print(f"[Stage2] 📝 Subtitle VTT: {real_url[:80]}")
            continue

        if EXCLUDE.search(url):
            continue

        # Skool / Mux HLS streams
        if ("stream.video.skool.com" in url or "stream.mux.com" in url
                or "video.skool.com" in url or "image.video.skool.com" in url):
            add("hls", url, priority=1)
            continue

        # Generic HLS
        if ".m3u8" in url:
            add("hls", url, priority=1)
            continue

        # Loom
        if "loom.com" in url:
            m = re.search(r"loom\.com/(?:share|embed)/([a-f0-9-]+)", url)
            if m:
                add("loom", f"https://www.loom.com/share/{m.group(1)}", priority=2)
            continue

        # YouTube
        if "youtube.com/watch" in url or "youtu.be/" in url:
            add("youtube", url, priority=3)
            continue

        # Vimeo
        if "vimeo.com" in url and re.search(r"vimeo\.com/\d+", url):
            add("vimeo", url, priority=3)
            continue

        # Wistia / Bunny.net / other known video CDNs
        if ("wistia.com" in url or "bunny.net" in url or "fast.wistia" in url
                or "cdn.embedly.com" in url):
            add("generic", url, priority=4)
            continue

        # Direct video files
        if re.search(r"\.(mp4|webm|m4a|mov|avi|mkv)(\?|$)", url, re.IGNORECASE):
            add("mp4", url, priority=4)
            continue

    # ── 2. Parse rendered DOM for iframes and video elements ─────────────
    soup = BeautifulSoup(page_source, "html.parser")

    # Loom iframes
    for iframe in soup.find_all("iframe"):
        src = iframe.get("src", "")
        if not src:
            continue
        m = re.search(r"loom\.com/embed/([a-f0-9-]+)", src)
        if m:
            add("loom", f"https://www.loom.com/share/{m.group(1)}", priority=2)
            continue
        # YouTube iframes
        yt = re.search(r"youtube\.com/embed/([a-zA-Z0-9_-]+)", src)
        if yt:
            add("youtube", f"https://www.youtube.com/watch?v={yt.group(1)}", priority=3)
            continue
        # Vimeo iframes
        vi = re.search(r"player\.vimeo\.com/video/(\d+)", src)
        if vi:
            add("vimeo", f"https://vimeo.com/{vi.group(1)}", priority=3)
            continue

    # <video src="..."> elements
    for video_el in soup.find_all("video"):
        src = video_el.get("src", "")
        if src and src.startswith("http") and not EXCLUDE.search(src):
            if ".m3u8" in src:
                add("hls", src, priority=1)
            else:
                add("mp4", src, priority=4)
        for source_el in video_el.find_all("source"):
            src = source_el.get("src", "")
            if src and src.startswith("http") and not EXCLUDE.search(src):
                if ".m3u8" in src:
                    add("hls", src, priority=1)
                else:
                    add("mp4", src, priority=4)

    # mux-video / mux-player custom elements
    for mux_el in soup.find_all(["mux-video", "mux-player"]):
        src = mux_el.get("src", "")
        if src and src.startswith("http"):
            add("hls", src, priority=1)

    # ── 3. Scan raw HTML text for video URLs ─────────────────────────────
    # HLS .m3u8 URLs
    for m in re.finditer(r'(https?://[^\s"\'<>\\]+\.m3u8[^\s"\'<>\\]*)', page_source, re.IGNORECASE):
        url = m.group(1).rstrip("\"'\\")
        if not EXCLUDE.search(url):
            add("hls", url, priority=1)

    # stream.video.skool.com URLs (may not have .m3u8 extension)
    for m in re.finditer(r'(https?://stream\.video\.skool\.com/[^\s"\'<>\\]+)', page_source, re.IGNORECASE):
        url = m.group(1).rstrip("\"'\\")
        if not EXCLUDE.search(url):
            add("hls", url, priority=1)

    # Loom share/embed links in HTML
    for m in re.finditer(r'loom\.com/(?:share|embed)/([a-f0-9-]+)', page_source, re.IGNORECASE):
        add("loom", f"https://www.loom.com/share/{m.group(1)}", priority=2)

    # YouTube links in HTML
    for m in re.finditer(r'(https?://(?:www\.)?youtube\.com/watch\?[^\s"\'<>\\]+)', page_source, re.IGNORECASE):
        add("youtube", m.group(1).rstrip("\"'\\"), priority=3)
    for m in re.finditer(r'(https?://youtu\.be/[a-zA-Z0-9_-]+)', page_source, re.IGNORECASE):
        add("youtube", m.group(1).rstrip("\"'\\"), priority=3)

    # Vimeo links in HTML
    for m in re.finditer(r'(https?://(?:www\.)?vimeo\.com/\d+[^\s"\'<>\\]*)', page_source, re.IGNORECASE):
        add("vimeo", m.group(1).rstrip("\"'\\"), priority=3)

    # Direct mp4/webm/m4a URLs in HTML
    for m in re.finditer(r'(https?://[^\s"\'<>\\]+\.(?:mp4|webm|m4a|mov)[^\s"\'<>\\]*)', page_source, re.IGNORECASE):
        url = m.group(1).rstrip("\"'\\")
        if not EXCLUDE.search(url):
            add("mp4", url, priority=4)

    # VTT subtitle URLs in HTML
    for m in re.finditer(r'(https?://[^\s"\'<>\\]+\.vtt[^\s"\'<>\\]*)', page_source, re.IGNORECASE):
        url = m.group(1).rstrip("\"'\\")
        if "storyboard" not in url.lower():
            if url not in seen:
                seen.add(url)
                results.append({"type": "subtitle", "url": url, "priority": 0})

    results.sort(key=lambda x: x["priority"])
    print(f"[Stage2] Found {len(results)} source(s): {[(r['type'], r['url'][:60]) for r in results]}")
    return results


# ---------------------------------------------------------------------------
# Stage 3 – Video / audio downloader
# ---------------------------------------------------------------------------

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
        # Use .mp4 extension — Whisper accepts mp4 and .ts content is MPEG compatible
        out_path = os.path.join(output_dir, "audio.mp4")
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
    Stage 3: Download audio from any video URL — works WITHOUT ffmpeg.

    Strategy (in order):
      1. HLS (.m3u8) → direct segment download via requests (no ffmpeg needed)
      2. Direct video URL (mux/mp4/stream) → requests direct download
      3. YouTube/Vimeo/Loom → yt-dlp WITHOUT postprocessors (raw m4a/webm)
         If yt-dlp still needs ffmpeg → direct download fallback

    Returns: path to audio file, or error string starting with "Error:"
    """
    ffmpeg_path = _get_ffmpeg()

    req_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0",
        "Referer": "https://www.skool.com/",
        "Origin": "https://www.skool.com",
    }
    if headers:
        req_headers.update(headers)

    # ── Strategy 1: HLS (.m3u8) — always use direct segment download ──────
    if ".m3u8" in video_url:
        if ffmpeg_path:
            # yt-dlp + ffmpeg for HLS (best quality)
            pass  # fall through to yt-dlp below
        else:
            print("[Stage3] HLS stream — using direct segment download (no ffmpeg)")
            return _download_hls_without_ffmpeg(video_url, output_dir, req_headers)

    # ── Strategy 2: Mux / direct stream URL — use requests directly ───────
    # Mux URLs look like: https://stream.mux.com/xxx/... 
    # Mux serves HLS: the base URL redirects to an .m3u8 manifest
    # So we treat ALL mux/skool video URLs as potential HLS streams
    is_mux_or_direct = (
        "stream.mux.com" in video_url
        or "stream.video.skool.com" in video_url
        or "video.skool.com" in video_url
        or "image.video.skool.com" in video_url
    )
    is_direct_file = (
        (video_url.endswith(".mp4") and "?" in video_url)
        or video_url.endswith(".ts")
        or (video_url.endswith(".webm") and "?" in video_url)
    )

    if (is_mux_or_direct or is_direct_file) and not ffmpeg_path:
        print(f"[Stage3] Mux/direct stream URL — trying HLS download first: {video_url[:80]}")
        # Mux streams are HLS — try fetching as m3u8 first
        if is_mux_or_direct:
            # Mux base URL → append /high.m3u8 or try as-is
            # Try the URL directly as an m3u8 manifest
            hls_result = _download_hls_without_ffmpeg(video_url, output_dir, req_headers)
            if not hls_result.startswith("Error"):
                return hls_result
            print(f"[Stage3] HLS attempt failed ({hls_result[:60]}), trying direct download...")
        
        # Fallback: direct binary download
        result = _direct_download(video_url, output_dir, req_headers, "audio.mp4")
        if not result.startswith("Error"):
            return result
        print(f"[Stage3] Direct download also failed: {result[:80]}")
        return result

    # ── Strategy 3: yt-dlp (YouTube, Vimeo, Loom, or with ffmpeg) ─────────
    try:
        import yt_dlp
    except ImportError:
        # Last resort: try direct download
        print("[Stage3] yt-dlp not installed, trying direct download...")
        return _direct_download(video_url, output_dir, req_headers)

    out_template = os.path.join(output_dir, "audio.%(ext)s")

    ydl_opts = {
        "outtmpl": out_template,
        "quiet": True,
        "no_warnings": True,
        "http_headers": req_headers,
        # CRITICAL: disable ALL postprocessors when no ffmpeg
        "postprocessors": [],
    }

    if ffmpeg_path:
        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "128",
        }]
        if ffmpeg_path != "ffmpeg":
            ydl_opts["ffmpeg_location"] = os.path.dirname(ffmpeg_path)
    else:
        # No ffmpeg: pick formats that don't need merging/conversion
        # m4a and webm audio-only tracks don't need ffmpeg
        ydl_opts["format"] = (
            "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio[ext=ogg]"
            "/worstaudio[ext=m4a]/worstaudio[ext=webm]/worstaudio"
        )
        # Explicitly tell yt-dlp: no ffmpeg available
        ydl_opts["prefer_ffmpeg"] = False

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
        # Fallback: try direct download for any URL
        if "ffmpeg" in err.lower() or "ffprobe" in err.lower():
            print("[Stage3] ffmpeg error from yt-dlp — trying direct download fallback")
            result = _direct_download(video_url, output_dir, req_headers)
            if not result.startswith("Error"):
                return result
            # Try HLS if URL contains m3u8
            if ".m3u8" in video_url:
                return _download_hls_without_ffmpeg(video_url, output_dir, req_headers)
        return f"Error: yt-dlp download failed: {e}"

    # Find the output file
    files = [f for f in os.listdir(output_dir)
             if f.startswith("audio.") and not f.endswith(".txt") and not f.endswith(".ytdl")]
    if not files:
        return "Error: yt-dlp produced no output file."

    mp3_file = next((f for f in files if f.endswith(".mp3")), None)
    if mp3_file:
        return os.path.join(output_dir, mp3_file)

    # Return raw file (m4a/webm/ogg) — Whisper API accepts these natively
    return os.path.join(output_dir, files[0])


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
    if file_size_mb > 24.5:
        return f"Error: Audio file is {file_size_mb:.1f} MB — exceeds Whisper 25 MB limit. Split the video first."

    print(f"[Stage4/Whisper] Sending {file_size_mb:.1f} MB {os.path.splitext(audio_path)[1]} to Whisper API...")
    with open(audio_path, "rb") as f:
        transcript = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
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
    """
    Fetch and parse a VTT subtitle file.
    Optionally saves the raw .vtt file to save_dir/subtitles/.
    Returns plain text or None.
    """
    try:
        resp = requests.get(subtitle_url, timeout=15)
        if not resp.ok or len(resp.text) < 30:
            return None

        raw_vtt = resp.text

        # Save raw VTT file to disk if save_dir provided
        if save_dir:
            try:
                sub_dir = os.path.join(save_dir, "subtitles")
                os.makedirs(sub_dir, exist_ok=True)
                import hashlib, time as _time
                fname = f"subtitle_{hashlib.md5(subtitle_url.encode()).hexdigest()[:8]}_{int(_time.time())}.vtt"
                vtt_path = os.path.join(sub_dir, fname)
                with open(vtt_path, "w", encoding="utf-8") as _f:
                    _f.write(raw_vtt)
                print(f"[Subtitle] 💾 Saved raw VTT to: {vtt_path}")
            except Exception as _save_err:
                print(f"[Subtitle] Warning: could not save VTT file: {_save_err}")

        lines = raw_vtt.splitlines()
        text_lines = []
        for line in lines:
            line = line.strip()
            if (not line or line == "WEBVTT"
                    or re.match(r"^\d+$", line)
                    or re.match(r"[\d:,\. ]+ --> [\d:,\. ]+", line)
                    or line.startswith("NOTE") or line.startswith("STYLE")):
                continue
            line = re.sub(r"<[^>]+>", "", line)
            if line:
                text_lines.append(line)
        text = " ".join(text_lines).strip()
        return text if text else None
    except Exception:
        return None


def _fetch_loom_transcript(loom_url):
    """Try Loom transcript API. Returns text or None."""
    m = re.search(r"loom\.com/(?:share|embed)/([a-f0-9]+)", loom_url)
    if not m:
        return None
    loom_id = m.group(1)
    try:
        api_url = f"https://www.loom.com/api/campaigns/sessions/{loom_id}/transcripts/task"
        resp = requests.get(api_url, headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
        }, timeout=10)
        if resp.ok:
            data = resp.json()
            sentences = data.get("sentences") or data.get("data", {}).get("sentences", [])
            if sentences:
                text = " ".join(s.get("raw_sentence", "") or s.get("sentence", "") for s in sentences)
                return text.strip() or None
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Full pipeline orchestrator
# ---------------------------------------------------------------------------

def run_pipeline(page_url, username="", password="", login_url="https://www.skool.com/login",
                 chunk_size=1000, chunk_overlap=200, collection_name="documents"):
    """
    Run the complete agentic pipeline end-to-end:
      Stage 1: Playwright renders the page + intercepts video URLs
      Stage 2: Extract all video sources from DOM
      Stage 3: Download audio (yt-dlp)
      Stage 4: Whisper transcription
      Stage 5: LangChain chunking
      Stage 6: ChromaDB storage

    Returns dict: {
        "chunks": int,
        "preview": str,
        "doc_ids": list[str],
        "sources": list[dict],
        "error": str | None
    }
    """
    print(f"\n{'='*60}")
    print(f"🤖 AGENTIC PIPELINE STARTING")
    print(f"   URL: {page_url}")
    print(f"{'='*60}\n")

    all_doc_ids = []
    all_chunks = []
    all_text_parts = []
    errors = []

    # ── Stage 1: Playwright ────────────────────────────────────────────────
    try:
        page_source, intercepted_urls = render_page_with_playwright(
            page_url, username=username, password=password, login_url=login_url
        )
    except ImportError as e:
        return {"chunks": 0, "preview": "", "doc_ids": [], "sources": [], "page_html": "", "error": str(e)}
    except Exception as e:
        return {"chunks": 0, "preview": "", "doc_ids": [], "sources": [], "page_html": "", "error": f"Stage 1 (Playwright) failed: {e}"}

    # ── Print full page HTML to backend logs ──────────────────────────────
    print(f"\n{'─'*60}")
    print(f"📄 PAGE HTML ({len(page_source)} chars) — {page_url}")
    print(f"{'─'*60}")
    _CHUNK = 4000
    for _ci in range(0, min(len(page_source), 60000), _CHUNK):
        print(page_source[_ci:_ci + _CHUNK])
    if len(page_source) > 60000:
        print(f"... [truncated — full HTML is {len(page_source)} chars, showing first 60000]")
    print(f"{'─'*60}\n")

    # ── Extract page metadata from __NEXT_DATA__ JSON ─────────────────────
    page_metadata_text = ""
    try:
        next_data_match = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page_source, re.DOTALL)
        if next_data_match:
            next_data = json.loads(next_data_match.group(1))
            settings = next_data.get("props", {}).get("pageProps", {}).get("settings", {})
            page_title = settings.get("pageTitle", "")
            page_desc = settings.get("pageMeta", {}).get("description", "")
            # Also extract selected module title
            course_data = next_data.get("props", {}).get("pageProps", {}).get("course", {})
            selected_module_id = next_data.get("props", {}).get("pageProps", {}).get("selectedModule", "")
            module_title = ""
            if course_data and selected_module_id:
                for section in course_data.get("children", []):
                    for child in section.get("children", []):
                        if child.get("course", {}).get("id") == selected_module_id:
                            module_title = child.get("course", {}).get("metadata", {}).get("title", "")
                            break
            parts = []
            if page_title:
                parts.append(f"Page Title: {page_title}")
            if module_title:
                parts.append(f"Lesson Title: {module_title}")
            if page_desc:
                parts.append(f"Description: {page_desc}")
            if parts:
                page_metadata_text = "\n".join(parts)
                print(f"[Pipeline] 📋 Extracted page metadata:\n{page_metadata_text}")
    except Exception as _meta_err:
        print(f"[Pipeline] Warning: could not extract __NEXT_DATA__ metadata: {_meta_err}")

    # ── Stage 2: Extract video URLs ────────────────────────────────────────
    video_sources = extract_video_urls_from_dom(page_source, intercepted_urls)

    if not video_sources:
        return {
            "chunks": 0, "preview": "", "doc_ids": [], "sources": [],
            "page_html": page_source,
            "error": "No video sources found on the page after rendering."
        }

    # ── Print URL summary ─────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"🔗 ALL EXTRACTED URLs SUMMARY")
    hls_urls   = [s for s in video_sources if s["type"] == "hls"]
    sub_urls   = [s for s in video_sources if s["type"] == "subtitle"]
    loom_urls  = [s for s in video_sources if s["type"] == "loom"]
    print(f"  HLS video streams  : {len(hls_urls)}")
    for s in hls_urls:
        print(f"    🎬 [HLS]      {s['url']}")
    print(f"  Subtitle VTT files : {len(sub_urls)}")
    for s in sub_urls:
        print(f"    📝 [SUBTITLE] {s['url']}")
    print(f"  Loom videos        : {len(loom_urls)}")
    for s in loom_urls:
        print(f"    🎥 [LOOM]     {s['url']}")
    print(f"{'='*60}\n")

    # ── FAST PATH: Try subtitles FIRST (free, instant, no Whisper cost) ───
    docs_dir = os.path.join(os.path.dirname(__file__), "documents")
    os.makedirs(docs_dir, exist_ok=True)
    subtitle_sources = [s for s in video_sources if s["type"] == "subtitle"]
    for sub_source in subtitle_sources:
        sub_text = _fetch_subtitle_text(sub_source["url"], save_dir=docs_dir)
        if sub_text:
            print(f"[Pipeline] ✅ FAST PATH: Got subtitle text ({len(sub_text)} chars) — skipping video download!")
            all_text_parts.append(f"[Subtitles — English CC]\n{sub_text}")
            break

    # Also scan raw page source for VTT URLs (subtitles may be in JS, not DOM)
    if not all_text_parts:
        print("[Pipeline] Scanning page source for VTT subtitle URLs...")
        vtt_urls = re.findall(
            r'(https?://[^\s"\'<>]+\.vtt[^\s"\'<>]*)', page_source, re.IGNORECASE
        )
        for vtt_url in vtt_urls[:5]:
            sub_text = _fetch_subtitle_text(vtt_url)
            if sub_text:
                print(f"[Pipeline] ✅ Found VTT in page source ({len(sub_text)} chars): {vtt_url[:60]}")
                all_text_parts.append(f"[Subtitles — VTT]\n{sub_text}")
                break

    # If subtitles found, skip video download entirely
    if all_text_parts:
        print("[Pipeline] Subtitles found — skipping video download and Whisper transcription.")
        if page_metadata_text:
            all_text_parts.insert(0, f"[Page Metadata]\n{page_metadata_text}")
        full_text = "\n\n".join(all_text_parts)
        all_chunks = chunk_text_langchain(full_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        all_doc_ids = store_chunks_in_vectordb(all_chunks, collection_name=collection_name)
        print(f"\n{'='*60}")
        print(f"🎉 PIPELINE COMPLETE (via subtitles): {len(all_chunks)} chunks stored in RAG")
        print(f"{'='*60}\n")
        return {
            "chunks": len(all_chunks),
            "preview": full_text[:500],
            "full_text": full_text,
            "doc_ids": all_doc_ids,
            "sources": video_sources,
            "page_html": page_source,
            "error": None,
        }

    # ── Process each video source (subtitle fast path failed) ─────────────
    tmp_dir = tempfile.mkdtemp()
    video_download_succeeded = False
    try:
        for i, source in enumerate(video_sources):
            src_type = source["type"]
            src_url = source["url"]
            print(f"\n[Pipeline] Processing source {i+1}/{len(video_sources)}: [{src_type}] {src_url[:80]}")

            transcript = None

            # Fast path: subtitle VTT (no download, no Whisper cost)
            if src_type == "subtitle":
                transcript = _fetch_subtitle_text(src_url)
                if transcript:
                    print(f"[Pipeline] ✅ Got subtitle text ({len(transcript)} chars) — free, instant!")
                    all_text_parts.append(f"[Subtitles]\n{transcript}")
                    video_download_succeeded = True  # subtitles count as success

            # Loom: try API first, then yt-dlp fallback
            elif src_type == "loom":
                transcript = _fetch_loom_transcript(src_url)
                if transcript:
                    print(f"[Pipeline] ✅ Got Loom transcript via API ({len(transcript)} chars)")
                    all_text_parts.append(f"[Loom Transcript]\n{transcript}")
                    video_download_succeeded = True
                else:
                    # Fall through to yt-dlp download
                    src_type = "download"

            # HLS / MP4 / Mux / YouTube / Vimeo / generic: download + Whisper
            if src_type in ("hls", "mp4", "mux", "youtube", "vimeo", "generic", "download"):
                # Stage 3: Download
                src_tmp = os.path.join(tmp_dir, f"src_{i}")
                os.makedirs(src_tmp, exist_ok=True)
                audio_path = download_audio(src_url, src_tmp)
                if isinstance(audio_path, str) and audio_path.startswith("Error"):
                    errors.append(f"[{src_type}] Download failed: {audio_path}")
                    continue

                # Stage 4: Whisper
                transcript = transcribe_audio_whisper(audio_path)
                if transcript.startswith("Error"):
                    errors.append(f"[{src_type}] Whisper failed: {transcript}")
                    continue

                all_text_parts.append(f"[{src_type.upper()} Transcript]\n{transcript}")
                print(f"[Pipeline] ✅ Transcribed {len(transcript)} chars via Whisper")
                video_download_succeeded = True

        # ── Subtitle fallback: if all video downloads failed, try subtitles ──
        if not video_download_succeeded and not all_text_parts:
            print("\n[Pipeline] ⚠️  All video downloads failed. Trying subtitle/caption fallback...")
            for source in subtitle_sources:
                sub_text = _fetch_subtitle_text(source["url"])
                if sub_text:
                    print(f"[Pipeline] ✅ Subtitle fallback succeeded ({len(sub_text)} chars)")
                    all_text_parts.append(f"[Subtitles — Fallback]\n{sub_text}")
                    break
            # Also try to extract any VTT URLs from the raw page source
            if not all_text_parts:
                print("[Pipeline] Scanning page source for VTT subtitle URLs...")
                vtt_urls = re.findall(
                    r'(https?://[^\s"\'<>]+\.vtt[^\s"\'<>]*)', page_source, re.IGNORECASE
                )
                for vtt_url in vtt_urls[:5]:
                    sub_text = _fetch_subtitle_text(vtt_url)
                    if sub_text:
                        print(f"[Pipeline] ✅ Found VTT in page source ({len(sub_text)} chars): {vtt_url[:60]}")
                        all_text_parts.append(f"[Subtitles — Page VTT]\n{sub_text}")
                        break

        if not all_text_parts:
            err_msg = "No transcripts could be extracted (video download failed, no subtitles found)."
            if errors:
                err_msg += "\nDownload errors:\n" + "\n".join(errors)
            return {"chunks": 0, "preview": "", "doc_ids": [], "sources": video_sources, "error": err_msg}

        # Prepend page metadata to transcript text
        if page_metadata_text:
            all_text_parts.insert(0, f"[Page Metadata]\n{page_metadata_text}")

        # ── Stage 5: LangChain chunking ────────────────────────────────────
        full_text = "\n\n".join(all_text_parts)
        all_chunks = chunk_text_langchain(full_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)

        # ── Stage 6: Vector DB storage ─────────────────────────────────────
        all_doc_ids = store_chunks_in_vectordb(all_chunks, collection_name=collection_name)

        print(f"\n{'='*60}")
        print(f"🎉 PIPELINE COMPLETE: {len(all_chunks)} chunks stored in RAG")
        print(f"{'='*60}\n")

        return {
            "chunks": len(all_chunks),
            "preview": full_text[:500],
            "full_text": full_text,
            "doc_ids": all_doc_ids,
            "sources": video_sources,
            "page_html": page_source,
            "error": "\n".join(errors) if errors else None,
        }

    finally:
        # Cleanup temp files
        import shutil as _shutil
        try:
            _shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass
