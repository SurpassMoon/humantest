# Verify that Playwright can launch the bundled Chromium. Exits non-zero if not.

from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    browser.close()

print("chromium ok")
