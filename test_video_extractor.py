"""Quick syntax/import test for video_extractor.py"""
import sys
sys.path.insert(0, 'backend')

try:
    from video_extractor import (
        transcribe_html_snippet,
        transcribe_loom,
        transcribe_skool_page_with_browser,
        extract_videos_from_html,
        extract_loom_urls_from_html,
        extract_skool_video_src,
        _parse_vtt,
    )
    print("✅ video_extractor imports OK")
except Exception as e:
    print(f"❌ Import error: {e}")
    sys.exit(1)

# Test 1: extract Loom URLs from the user's HTML snippet
html = '''
<video crossorigin="" playsinline="" preload="metadata" src="">
  <track kind="metadata" label="cuepoints" data-removeondestroy="">
  <track kind="chapters" label="chapters" data-removeondestroy="" src="">
  <track kind="subtitles" label="English CC" srclang="en" id="subtitles0" data-removeondestroy="">
  <track label="thumbnails" default="" kind="metadata" src="https://image.video.skool.com/I02KE3NF7osvoWlzclF02iqDdWd3ZoZODQes0036DHNpkU/storyboard.vtt?token=eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.test">
</video>
<iframe src="https://www.loom.com/embed/4f12b4e1d5234c88a6e4392a7379c382?autoplay=0&hide_owner=true" frameborder="0" allowfullscreen=""></iframe>
'''

loom_urls = extract_loom_urls_from_html(html)
print(f"✅ Loom URLs found: {loom_urls}")
assert len(loom_urls) == 1
assert "4f12b4e1d5234c88a6e4392a7379c382" in loom_urls[0]
print("✅ Loom URL extraction correct")

# Test 2: extract Skool video info
skool_info = extract_skool_video_src(html)
print(f"✅ Skool info: {skool_info}")
assert skool_info["mux_asset_id"] == "I02KE3NF7osvoWlzclF02iqDdWd3ZoZODQes0036DHNpkU"
print("✅ Mux asset ID extraction correct")

# Test 3: VTT parser
vtt_content = """WEBVTT

1
00:00:01.000 --> 00:00:04.000
Hello, welcome to this video.

2
00:00:05.000 --> 00:00:08.000
Today we will learn about RAG systems.
"""
text = _parse_vtt(vtt_content)
print(f"✅ VTT parsed: '{text}'")
assert "Hello" in text and "RAG systems" in text
print("✅ VTT parser correct")

# Test 4: extract_videos_from_html
videos = extract_videos_from_html(html)
print(f"✅ Videos found: {videos}")
loom_found = any(v["type"] == "loom" for v in videos)
skool_found = any(v["type"] == "skool" for v in videos)
assert loom_found, "Loom video not found"
assert skool_found, "Skool video not found"
print("✅ extract_videos_from_html correct")

print("\n🎉 All tests passed! video_extractor.py is working correctly.")
