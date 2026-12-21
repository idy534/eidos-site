"""Capture the Eidos showcase fixture at 2x for the website hero."""
import os
import sys

from playwright.sync_api import sync_playwright

URL = "http://localhost:5183/test/showcase.html"
OUT = sys.argv[1]
WIDTH = int(os.environ.get("W", "1440"))
HEIGHT = int(os.environ.get("H", "900"))
SHELL = os.environ.get("SHELL_OPEN") == "1"
DIFF = os.environ.get("DIFF", "1") == "1"

with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless=True)
    page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=2, locale="zh-CN")
    page.goto(URL)
    page.get_by_role("button", name="修复退款金额差一分钱").first.click()
    page.get_by_text("已处理 5m 0s", exact=True).first.click()
    page.wait_for_timeout(500)
    page.get_by_text("编辑 2 个文件 · 运行 1 条命令", exact=True).first.click()
    page.wait_for_timeout(700)
    if SHELL:
        page.get_by_text("运行退款回归测试").first.click()
        page.wait_for_timeout(700)
    if DIFF:
        page.get_by_role("button", name="审核 src/payments/refund.py").click()
        page.wait_for_timeout(1200)
    widen = int(os.environ.get("WIDEN", "0"))
    if DIFF and widen:
        box = page.get_by_role("separator", name="调整工作区宽度").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x - widen / 2, y, steps=5)
        page.mouse.move(x - widen, y, steps=5)
        page.mouse.up()
        page.wait_for_timeout(600)
    # The jump button only reflects the scroll position chosen below.
    page.add_style_tag(content=".feed-jump-to-bottom{display:none!important}")
    # Bring the user's request back into view.
    page.evaluate("""() => {
      for (const el of document.querySelectorAll('*')) {
        const s = getComputedStyle(el);
        if ((s.overflowY === 'auto' || s.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + 4
            && el.textContent.includes('线上有几笔部分退款')) el.scrollTop = 0;
      }
    }""")
    page.mouse.move(WIDTH - 2, HEIGHT - 2)
    page.wait_for_timeout(800)
    page.screenshot(path=OUT)
    browser.close()
print("saved", OUT)
