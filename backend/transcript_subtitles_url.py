import requests
import re

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://www.skool.com/",
    "Origin": "https://www.skool.com",
}


def fetch(url):
    r = requests.get(url, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return r.text


def parse_vtt(vtt_text):
    cues = []
    lines = vtt_text.splitlines()
    i = 0

    while i < len(lines):
        line = lines[i].strip()

        if "-->" in line:
            start, end = line.split("-->")
            start = start.strip()
            end = end.strip().split()[0]

            i += 1
            text_parts = []

            while i < len(lines) and lines[i].strip():
                text_parts.append(lines[i].strip())
                i += 1

            text = " ".join(text_parts)

            if text:
                cues.append((start, end, text))
        else:
            i += 1

    return cues


def extract_subtitle_playlist(master_text):
    for line in master_text.splitlines():
        if "TYPE=SUBTITLES" in line:
            m = re.search(r'URI="([^"]+)"', line)
            if m:
                return m.group(1)

    return None


def extract_vtt_urls(sub_playlist):
    urls = []
    for line in sub_playlist.splitlines():
        line = line.strip()
        if line.startswith("http") and ".vtt" in line:
            urls.append(line)

    return urls


def build_transcript(cues):
    transcript = []
    prev = ""

    for _, _, text in cues:
        if text != prev:
            transcript.append(text)
            prev = text

    return "\n".join(transcript)


def get_skool_transcript_audio(hls_url, save_files=False):
    """
    Extract transcript from a Skool/Mux video using HLS playlist.

    Args:
        hls_url (str): HLS m3u8 URL from mux_video
        save_files (bool): optionally save transcript and vtt

    Returns:
        str: transcript
    """

    print("Fetching master playlist...")
    master = fetch(hls_url)

    subtitle_playlist_url = extract_subtitle_playlist(master)

    if not subtitle_playlist_url:
        return "Error: No subtitle track found"

    print("Fetching subtitle playlist...")
    subtitle_playlist = fetch(subtitle_playlist_url)

    vtt_urls = extract_vtt_urls(subtitle_playlist)

    print(f"Found {len(vtt_urls)} subtitle chunks")

    all_cues = []
    seen = set()

    for url in vtt_urls:
        vtt_text = fetch(url)
        cues = parse_vtt(vtt_text)

        for cue in cues:
            key = cue[0] + cue[2]

            if key not in seen:
                seen.add(key)
                all_cues.append(cue)

    # sort by timestamp
    all_cues.sort(key=lambda x: x[0])

    transcript = build_transcript(all_cues)

    if save_files:

        with open("transcript.txt", "w", encoding="utf-8") as f:
            f.write(transcript)

        with open("subtitles.vtt", "w", encoding="utf-8") as f:
            f.write("WEBVTT\n\n")

            for i, (s, e, t) in enumerate(all_cues, 1):
                f.write(f"{i}\n{s} --> {e}\n{t}\n\n")

    return transcript