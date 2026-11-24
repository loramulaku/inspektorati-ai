"""The procesverbal PDF in the in-app viewer (STEP 24), as the Selenium tests check it: opened
with "Shiko procesverbalin", read back from the viewer's blob, printed with "Printo" (print is
stubbed: no print dialog in a test), and never downloaded."""

import base64
import time
from io import BytesIO

from pypdf import PdfReader
from selenium.webdriver.common.by import By

FRAME = "[data-testid=pdf-korniza]"


def open_viewer(app, downloads):
    """Open the viewer (with downloads going to `downloads`, so a download would be seen);
    returns the PDF shown, as a PdfReader."""
    downloads.mkdir(exist_ok=True)
    app.driver.execute_cdp_cmd("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(downloads)})
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=shkarko-pdf]") == []  # no download action
    app.find("[data-testid=shiko-pdf]").click()
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, FRAME), "the in-app viewer")
    src = app.find(FRAME).get_attribute("src")
    assert src.startswith("blob:") and src.endswith("#toolbar=0&navpanes=0"), src  # embedded, no viewer toolbar
    data = app.driver.execute_async_script(
        "const done = arguments[1];"
        "fetch(arguments[0]).then(r => r.arrayBuffer()).then(b => {"
        "  let s = ''; const bytes = new Uint8Array(b);"
        "  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);"
        "  done(btoa(s)); });",
        src.split("#")[0],
    )
    content = base64.b64decode(data)
    assert content.startswith(b"%PDF")
    return PdfReader(BytesIO(content))


def print_and_close(app, downloads):
    """'Printo' prints the embedded PDF (print stubbed); nothing was downloaded."""
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=printo]").is_enabled(), "the PDF did not load")
    app.driver.execute_script(
        "window.__printed = 0;"
        "document.querySelector(arguments[0]).contentWindow.print = () => { window.__printed += 1 };", FRAME)
    app.find("[data-testid=printo]").click()
    app.wait(lambda d: d.execute_script("return window.__printed") == 1, "Printo did not print")
    time.sleep(0.5)
    assert list(downloads.iterdir()) == []  # viewed and printed inside the app: no file downloaded
    app.find("[data-testid=mbyll-pdf]").click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid=pdf-shikuesi]"), "the viewer did not close")


def pages_text(reader):
    return [" ".join(page.extract_text().split()) for page in reader.pages]
