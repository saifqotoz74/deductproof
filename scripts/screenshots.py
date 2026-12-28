import sys, time, urllib.request, json
from pathlib import Path
from playwright.sync_api import sync_playwright

PORT = sys.argv[1] if len(sys.argv) > 1 else "8012"
BASE = f"http://127.0.0.1:{PORT}"
OUT = Path("docs/screenshots"); OUT.mkdir(parents=True, exist_ok=True)
PAGES = [("overview", "/#/overview"), ("deductions", "/#/deductions"), ("claimants", "/#/claimants"), ("disputes", "/#/disputes")]

for _ in range(60):
    try:
        urllib.request.urlopen(BASE + "/api/overview", timeout=2); break
    except Exception: time.sleep(0.5)

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 980})
    for name, path in PAGES:
        pg.goto(BASE + path, wait_until="networkidle"); pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / f"{name}.png")); print("shot", name)
    b.close()
