"""
Quick test script to run the agentic pipeline directly and see the full error.
Run from the project root:
    python test_pipeline.py

Edit the variables below before running.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

# ── EDIT THESE ─────────────────────────────────────────────────────────────
PAGE_URL   = "https://www.skool.com/ai-automation-society/classroom/3d31807e?md=87dcf10a8b2e4e17be8aee82c2c2f11e"
USERNAME   = ""          # your Skool email
PASSWORD   = ""          # your Skool password
LOGIN_URL  = "https://www.skool.com/login"
CHUNK_SIZE = 1000
# ───────────────────────────────────────────────────────────────────────────

from agentic_pipeline import run_pipeline

print("=" * 60)
print("Running agentic pipeline test...")
print(f"URL: {PAGE_URL}")
print(f"Login: {USERNAME or '(no login)'}")
print("=" * 60)

result = run_pipeline(
    page_url=PAGE_URL,
    username=USERNAME,
    password=PASSWORD,
    login_url=LOGIN_URL,
    chunk_size=CHUNK_SIZE,
)

print("\n" + "=" * 60)
print("RESULT:")
print(f"  chunks  : {result.get('chunks', 0)}")
print(f"  sources : {result.get('sources', [])}")
print(f"  error   : {result.get('error')}")
print(f"  preview : {result.get('preview', '')[:300]}")
print("=" * 60)
