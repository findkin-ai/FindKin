"""Run a real Edge browser smoke test against a started localhost FindKin server."""
import argparse
from base64 import b64decode
from contextlib import closing
import json
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import urlopen

import websocket


class Browser:
    def __init__(self, connection):
        self.connection = connection
        self.sequence = 0
        self.errors = []
        self.failed_responses = []
        self.requests = []

    def call(self, method, **params):
        self.sequence += 1
        self.connection.send(json.dumps({"id": self.sequence, "method": method, "params": params}))
        while True:
            message = json.loads(self.connection.recv())
            event = message.get("method")
            if event == "Runtime.exceptionThrown":
                details = message["params"]["exceptionDetails"]
                self.errors.append(details.get("exception", {}).get("description", details["text"]))
            if event == "Runtime.consoleAPICalled" and message["params"]["type"] == "error":
                self.errors.append(str(message["params"]["args"]))
            if event == "Network.requestWillBeSent":
                self.requests.append(message["params"]["request"]["url"])
            if event == "Network.responseReceived":
                response = message["params"]["response"]
                if response["status"] >= 400:
                    self.failed_responses.append((response["status"], response["url"]))
            if message.get("id") == self.sequence:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message.get("result", {})

    def js(self, expr):
        result = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")

    def wait(self, expr, timeout=20):
        return until(lambda: self.js(expr), timeout, expr)

    def click(self, label):
        self.wait("Array.from(document.querySelectorAll('button,a')).some(element => "
                  + "element.textContent.trim() === " + json.dumps(label) + " && !element.disabled)")
        self.js("Array.from(document.querySelectorAll('button,a')).find(element => "
                + "element.textContent.trim() === " + json.dumps(label) + " && !element.disabled).click()")

    def route(self, name, title):
        self.js("location.hash=" + json.dumps(name))
        self.wait("document.querySelector('h1')?.textContent === " + json.dumps(title))

    def screenshot(self, path):
        path.write_bytes(b64decode(self.call("Page.captureScreenshot", format="png")["data"]))


def until(operation, timeout, description):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        answer = operation()
        if answer:
            return answer
        time.sleep(.15)
    raise RuntimeError(f"Timed out waiting for {description}")


def response_json(url):
    with urlopen(url, timeout=2) as response:
        return json.load(response)


def smoke(browser, base, scratch, screenshots):
    for domain in ("Page", "Runtime", "DOM", "Network"):
        browser.call(domain + ".enable")
    browser.call("Emulation.setDeviceMetricsOverride", width=1440, height=1000, deviceScaleFactor=1, mobile=False)
    browser.call("Page.navigate", url=base)
    browser.wait("document.body.innerText.includes('Local model ready')")
    browser.wait("document.querySelector('.metrics')?.innerText.includes('25.0%')")
    if screenshots:
        browser.screenshot(screenshots / "findkin-dashboard.png")

    gallery = response_json(base + "/api/gallery")
    with urlopen(base + gallery["references"][0]["image"]) as response:
        path = scratch / "reference.png"
        path.write_bytes(response.read())
    browser.route("search", "Identity Search")
    browser.wait("document.querySelector('select')?.options.length === 9")
    doc = browser.call("DOM.getDocument")["root"]["nodeId"]
    node = browser.call("DOM.querySelector", nodeId=doc, selector="input[type=file]")["nodeId"]
    browser.call("DOM.setFileInputFiles", nodeId=node, files=[str(path)])
    browser.wait("document.querySelector('.query-preview img')?.complete")
    browser.click("Run identity search")
    browser.wait("document.querySelectorAll('.ranking li').length === 5")
    assert browser.js("document.querySelector('.notice.accepted')?.innerText.includes('human review')")
    assert browser.js("Array.from(document.querySelectorAll('.ranking img')).every(img => img.complete && img.naturalWidth)")
    browser.js("document.querySelector('.ranking button').click()")
    browser.wait("document.querySelectorAll('.visual-grid figure img').length === 3")
    assert browser.js("document.querySelector('h1').textContent === 'Explainable AI'")

    browser.route("search", "Identity Search")
    rejected = next(example["id"] for example in gallery["examples"] if browser.js(
        "fetch('/api/examples/' + " + json.dumps(example["id"])
        + " + '/inference', {method:'POST'}).then(r => r.json()).then(r => !r.above_cutoff)"
    ))
    browser.js("(() => {const select = document.querySelector('select'); select.value = "
               + json.dumps(rejected) + "; select.dispatchEvent(new Event('change',{bubbles:true}));})()")
    browser.click("Run identity search")
    browser.wait("document.querySelector('.notice.rejected') !== null")
    browser.click("Reset")
    assert browser.js("!document.querySelector('.query-preview') && !document.querySelector('.ranking')")

    browser.route("gallery", "Reference Gallery")
    browser.wait("document.querySelectorAll('.image-card').length === 80")
    browser.js("document.querySelector('.image-card').click()")
    browser.wait("document.querySelector('dialog')?.open")
    browser.js("document.querySelector('dialog button').click()")
    browser.wait("!document.querySelector('dialog')?.open")

    browser.route("robustness", "Robustness Lab")
    browser.wait("document.querySelectorAll('input[type=range]').length === 4")
    browser.js("document.querySelector('input[type=range]').focus()")
    for _ in range(10):
        for key_event in ("rawKeyDown", "keyUp"):
            browser.call("Input.dispatchKeyEvent", type=key_event, key="ArrowLeft", code="ArrowLeft", windowsVirtualKeyCode=37)
    browser.wait("document.querySelector('.slider-list strong')?.textContent === '50%'")
    browser.click("Apply and compare")
    browser.wait("document.querySelectorAll('.ranking').length === 2")
    assert browser.js("document.querySelectorAll('.ranking .tabular')[0].textContent !== document.querySelectorAll('.ranking .tabular')[5].textContent")
    assert browser.js("document.body.innerText.includes('lead cosine change')")

    browser.route("analytics", "Model Analytics")
    browser.wait("document.querySelectorAll('.recharts-wrapper').length >= 2")
    assert browser.js("document.querySelector('.metrics').innerText.includes('53.0%')")
    if screenshots:
        browser.screenshot(screenshots / "findkin-analytics.png")
    for label in ("Training and ablations", "Calibration", "Robustness and efficiency"):
        browser.click(label)
        browser.wait("document.querySelectorAll('.recharts-wrapper').length >= 2")
    browser.route("model", "Model Information")
    browser.wait("document.body.innerText.includes('159,360')")
    browser.route("about", "About FindKin")
    assert browser.js("document.body.innerText.includes('Uroosh Maryam')")

    browser.call("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    browser.route("home", "Research dashboard")
    browser.wait("document.documentElement.clientWidth === 390 && document.querySelector('.metrics') !== null")
    assert browser.js("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    browser.js("document.querySelector('[aria-controls=sidebar]').click()")
    browser.wait("document.querySelector('aside.open') !== null")
    browser.js("document.querySelector('nav a[href=\"#search\"]').click()")
    browser.wait("document.querySelector('h1')?.textContent === 'Identity Search' && !document.querySelector('aside.open')")
    assert browser.js("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    browser.route("home", "Research dashboard")
    browser.wait("document.querySelector('.metrics') !== null")
    browser.wait("getComputedStyle(document.querySelector('aside')).visibility === 'hidden'")
    if screenshots:
        browser.screenshot(screenshots / "findkin-mobile.png")

    assert not browser.errors, browser.errors
    assert not browser.failed_responses, browser.failed_responses
    assert not [url for url in browser.requests if url.startswith("http") and not url.startswith(base + "/")]
    print("Edge passed all eight routes, upload, distinct ranking, both gate decisions, reset, gallery preview, Grad-CAM, robustness, analytics, desktop/mobile and localhost-only network checks.")


def debug_tabs(port):
    try:
        return response_json(f"http://127.0.0.1:{port}/json/list")
    except (OSError, ValueError):
        return []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--edge", type=Path, default=Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"))
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    assert response_json(args.url + "/api/health")["ready"]
    with tempfile.TemporaryDirectory(prefix="findkin-smoke-") as directory:
        scratch = Path(directory)
        profile = scratch / "edge"
        process = subprocess.Popen([
            str(args.edge), "--headless=new", "--disable-gpu", "--disable-extensions",
            "--no-first-run", "--disable-background-networking", "--remote-debugging-port=0",
            f"--user-data-dir={profile}", "about:blank",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = profile / "DevToolsActivePort"
            until(port_file.is_file, 15, "Edge debugging port")
            port = int(port_file.read_text().splitlines()[0])
            tabs = until(lambda: debug_tabs(port), 15, "Edge page target")
            target = next(tab for tab in tabs if tab["type"] == "page")
            with closing(websocket.create_connection(target["webSocketDebuggerUrl"], suppress_origin=True, timeout=10)) as connection:
                smoke(Browser(connection), args.url, scratch, args.screenshots)
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
