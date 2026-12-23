# Optional browser integration.
# Install with: pip install playwright
# Then: playwright install chromium
# Only navigate to URLs supplied/reviewed by the user. Do not use this as a
# credential or payment automation system.

def open_page(url: str):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded")
        title = page.title()
        browser.close()
        return {"url": url, "title": title}
