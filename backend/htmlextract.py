import re
import json
from bs4 import BeautifulSoup

# ── Patterns for video URL detection ─────────────────────────────────────────
_VIDEO_PATTERNS = [
    (re.compile(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*'), 'hls'),
    (re.compile(r'https?://(?:www\.)?loom\.com/(?:share|embed)/[a-zA-Z0-9]+[^\s"\'<>]*'), 'loom'),
    (re.compile(r'https?://(?:www\.)?youtube\.com/watch\?[^\s"\'<>]*v=[a-zA-Z0-9_-]+[^\s"\'<>]*'), 'youtube'),
    (re.compile(r'https?://youtu\.be/[a-zA-Z0-9_-]+[^\s"\'<>]*'), 'youtube'),
    (re.compile(r'https?://(?:www\.)?vimeo\.com/\d+[^\s"\'<>]*'), 'vimeo'),
    (re.compile(r'https?://[^\s"\'<>]+\.wistia\.(?:com|net)/[^\s"\'<>]+'), 'wistia'),
    (re.compile(r'https?://[^\s"\'<>]+\.b-cdn\.net/[^\s"\'<>]+'), 'bunny'),
    (re.compile(r'https?://[^\s"\'<>]+\.(?:mp4|webm|m4a|mov|avi)[^\s"\'<>]*'), 'mp4'),
]
_VTT_PATTERN = re.compile(r'https?://[^\s"\'<>]+\.vtt[^\s"\'<>]*')


def _extract_mux_from_next_data(html: str) -> dict | None:
    """
    Parse __NEXT_DATA__ JSON embedded in the page and extract Mux video info.
    Returns a dict with HLS URL, thumbnail URL, storyboard VTT URL, and raw
    video metadata — or None if no Mux video is found.
    """
    soup = BeautifulSoup(html, "html.parser")
    script_tag = soup.find("script", {"id": "__NEXT_DATA__"})
    if not script_tag:
        return None

    try:
        next_data = json.loads(script_tag.string or "")
    except (json.JSONDecodeError, TypeError):
        return None

    # Recursively search for a dict that has both "playbackId" and "playbackToken"
    def _find_video(obj):
        if isinstance(obj, dict):
            if "playbackId" in obj and "playbackToken" in obj:
                return obj
            for v in obj.values():
                result = _find_video(v)
                if result:
                    return result
        elif isinstance(obj, list):
            for item in obj:
                result = _find_video(item)
                if result:
                    return result
        return None

    video = _find_video(next_data)
    if not video:
        return None

    playback_id    = video.get("playbackId", "")
    playback_token = video.get("playbackToken", "")
    thumbnail_token = video.get("thumbnailToken", "")
    storyboard_token = video.get("storyboardToken", "")

    if not playback_id:
        return None

    # Build Mux signed URLs
    hls_url = (
        f"https://stream.video.skool.com/{playback_id}.m3u8"
        + (f"?token={playback_token}" if playback_token else "")
    )
    thumbnail_url = (
        f"https://image.mux.com/{playback_id}/thumbnail.jpg"
        + (f"?token={thumbnail_token}" if thumbnail_token else "")
    )
    storyboard_url = (
        f"https://image.video.skool.com/{playback_id}/storyboard.vtt"
        + (f"?token={storyboard_token}" if storyboard_token else "")
    )

    return {
        "playback_id":      playback_id,
        "hls_url":          hls_url,
        "thumbnail_url":    thumbnail_url,
        "storyboard_url":   storyboard_url,
        "playback_token":   playback_token,
        "thumbnail_token":  thumbnail_token,
        "storyboard_token": storyboard_token,
        "duration_ms":      video.get("duration"),
        "aspect_ratio":     video.get("aspectRatio"),
        "status":           video.get("status"),
        "video_id":         video.get("id"),
    }


def _extract_video_urls_from_html(html: str) -> list:
    """Scan rendered HTML for video URLs of all known types."""
    found = {}  # url -> type (dedup)

    soup = BeautifulSoup(html, "html.parser")

    # 1. <video src>, <source src>
    for tag in soup.find_all(['video', 'source']):
        src = tag.get('src') or tag.get('data-src') or ''
        if src.startswith('http'):
            for pat, vtype in _VIDEO_PATTERNS:
                if pat.search(src):
                    found[src] = vtype
                    break

    # 2. <iframe src> — Loom / YouTube / Vimeo embeds
    for tag in soup.find_all('iframe'):
        src = tag.get('src') or tag.get('data-src') or ''
        if src.startswith('http'):
            for pat, vtype in _VIDEO_PATTERNS:
                if pat.search(src):
                    found[src] = vtype
                    break

    # 3. <mux-video src>
    for tag in soup.find_all('mux-video'):
        src = tag.get('src') or ''
        if src.startswith('http'):
            found[src] = 'hls'

    # 4. Raw HTML text scan (catches JS-injected URLs)
    for pat, vtype in _VIDEO_PATTERNS:
        for m in pat.finditer(html):
            url = m.group(0).rstrip('",\'\\')
            if url not in found:
                found[url] = vtype

    # 5. <track> elements — storyboard / subtitle VTT
    for tag in soup.find_all('track'):
        src = tag.get('src') or ''
        if src.startswith('http'):
            label = (tag.get('label') or '').lower()
            kind  = (tag.get('kind')  or '').lower()
            if 'thumbnail' in label or 'storyboard' in label:
                found[src] = 'storyboard'
            elif kind in ('subtitles', 'captions'):
                found[src] = 'subtitle'
            elif src.endswith('.vtt') or '.vtt?' in src:
                found[src] = 'subtitle'

    # 6. Raw HTML text scan for VTT URLs (catches JS-injected ones)
    for m in _VTT_PATTERN.finditer(html):
        url = m.group(0).rstrip('",\'\\')
        if url not in found:
            found[url] = 'subtitle'

    return [{"url": url, "type": vtype} for url, vtype in found.items()]


def extract_html_and_css(
    page_url: str,
    username: str = "",
    password: str = "",
    login_url: str = "",
) -> dict:

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return _error_result(
            "Playwright is not installed. Run: pip install playwright && playwright install chromium"
        )

    html = ""
    video_src = None
    storyboard_vtt = None

    PAGE_TIMEOUT_MS = 60_000
    WAIT_AFTER_LOAD_MS = 2_000

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/122.0.0.0 Safari/537.36"
                )
            )

            page = context.new_page()
            page.set_default_navigation_timeout(PAGE_TIMEOUT_MS)
            page.set_default_timeout(PAGE_TIMEOUT_MS)

            # ── Optional login ─────────────────────────────
            if login_url and username and password:
                print(f"[HTMLExtract] Logging in at {login_url}")

                page.goto(login_url, wait_until="domcontentloaded")
                page.wait_for_timeout(WAIT_AFTER_LOAD_MS)

                for selector in [
                    'input[type="email"]',
                    'input[name="email"]',
                    'input[name="username"]',
                    'input[type="text"]',
                ]:
                    try:
                        page.fill(selector, username)
                        break
                    except:
                        pass

                for selector in [
                    'input[type="password"]',
                    'input[name="password"]',
                ]:
                    try:
                        page.fill(selector, password)
                        break
                    except:
                        pass

                page.keyboard.press("Enter")
                page.wait_for_timeout(3000)

            # ── Navigate ───────────────────────────────────
            print(f"[HTMLExtract] Navigating to {page_url}")
            page.goto(page_url, wait_until="domcontentloaded")

            page.wait_for_timeout(WAIT_AFTER_LOAD_MS)

            # wait for mux video if exists
            try:
                page.wait_for_selector("mux-video", timeout=5000)
            except:
                pass

            # ── Extract video + storyboard ─────────────────
            data = page.evaluate(
                """
                () => {
                    const mux = document.querySelector("mux-video");
                    if (!mux) return {video:null, storyboard:null};

                    const video = mux.getAttribute("src");

                    let storyboard = null;

                    // 1. Check direct <track> children of <mux-video> (Skool puts it here)
                    const directTrack = mux.querySelector('track[label="thumbnails"], track[kind="metadata"]');
                    if (directTrack) {
                        storyboard = directTrack.src || directTrack.getAttribute("src");
                    }

                    // 2. Fallback: check shadow root
                    if (!storyboard && mux.shadowRoot) {
                        const shadowTrack = mux.shadowRoot.querySelector('track[label="thumbnails"], track[kind="metadata"]');
                        if (shadowTrack) storyboard = shadowTrack.src;
                    }

                    // 3. Fallback: any track with .vtt in src
                    if (!storyboard) {
                        const allTracks = document.querySelectorAll('track[src*=".vtt"]');
                        for (const t of allTracks) {
                            storyboard = t.src || t.getAttribute("src");
                            break;
                        }
                    }

                    return {video, storyboard};
                }
                """
            )

            video_src = data.get("video")
            storyboard_vtt = data.get("storyboard")

            html = page.content()

            browser.close()

        print(f"[HTMLExtract] Got {len(html)} bytes of HTML")

    except Exception as e:
        return _error_result(f"Failed to render page: {str(e)}")

    soup = BeautifulSoup(html, "html.parser")

    inline_css_count = sum(
        1 for tag in soup.find_all("style") if tag.get_text().strip()
    )

    # Extract all video URLs from the rendered HTML
    video_urls = _extract_video_urls_from_html(html)

    # If mux-video src was found via JS evaluation, ensure it's in the list
    if video_src and not any(v["url"] == video_src for v in video_urls):
        video_urls.insert(0, {"url": video_src, "type": "hls"})

    # ── Extract Mux video from __NEXT_DATA__ ──────────────────────────────────
    mux_video = _extract_mux_from_next_data(html)

    # If Mux HLS URL found via __NEXT_DATA__, add it to video_urls too
    if mux_video:
        hls = mux_video["hls_url"]
        if not any(v["url"] == hls for v in video_urls):
            video_urls.insert(0, {"url": hls, "type": "mux-hls"})
        # Prefer __NEXT_DATA__ storyboard over DOM-scraped one
        if not storyboard_vtt and mux_video.get("storyboard_url"):
            storyboard_vtt = mux_video["storyboard_url"]
        print(f"[HTMLExtract] Mux video found — playbackId={mux_video['playback_id']}")

    print(f"[HTMLExtract] Done — {inline_css_count} inline <style> blocks, {len(video_urls)} video URLs found")

    return {
        "html": html,
        "inline_css_count": inline_css_count,
        "html_size_kb": round(len(html) / 1024, 1),
        "video_src": video_src,
        "storyboard_vtt": storyboard_vtt,
        "video_urls": video_urls,
        "mux_video": mux_video,
        "error": None,
    }


def _error_result(msg: str):
    return {
        "html": "",
        "inline_css_count": 0,
        "html_size_kb": 0,
        "video_src": None,
        "storyboard_vtt": None,
        "video_urls": [],
        "mux_video": None,
        "error": msg,
    }
