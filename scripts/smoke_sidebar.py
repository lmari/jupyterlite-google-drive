"""Drive browser layout and navigation with mocked Google services."""
import json
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright, expect
from smoke_drive import ROOT, FakeDrive, start, command


def main():
    with TemporaryDirectory() as temp:
        site = Path(temp) / "site"
        shutil.copytree(ROOT / "dist", site)
        config = site / "jupyter-lite.json"
        data = json.loads(config.read_text())
        data.setdefault("jupyter-config-data", {}).update(
            googleDriveClientId="mock-client", googleDriveApiKey="mock-key",
            googleDriveAppId="123456789")
        config.write_text(json.dumps(data))
        with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=temp)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}/site/lab/index.html?path=welcome.ipynb"
            try:
                with sync_playwright() as pw:
                    for engine in (pw.chromium, pw.firefox):
                        browser = engine.launch()
                        fake = FakeDrive()
                        long_name = "long-name-" * 20 + ".csv"
                        fake.extra_files["long-file"] = {
                            "meta": {"id": "long-file", "name": long_name, "mimeType": "text/csv"},
                            "bytes": "a,b\n1,2"}
                        context, page = start(browser, url, fake, sidebar_connect=True)
                        try:
                            panel = page.locator("#jupyterlite-google-drive-sidebar")
                            expect(panel.get_by_role("toolbar", name="Drive folder actions")).to_be_visible()
                            expect(panel.locator(".jp-DirListing-header")).to_have_text("NameLast Modified")
                            names = panel.locator(".jp-DirListing-itemText")
                            expect(names).to_have_text(["Exercises", "dati.csv", long_name, "remote.ipynb"])
                            assert panel.locator(".jp-DirListing-itemIcon svg").count() == 4
                            assert panel.evaluate("e => e.scrollWidth <= e.clientWidth")
                            expect(panel.get_by_role("button", name="Up one folder")).to_be_disabled()
                            expect(panel.get_by_role("button", name="Rename", exact=True)).to_have_count(0)
                            for target in ["Open folder Exercises", "Open dati.csv"]:
                                row = panel.get_by_role("button", name=target, exact=True)
                                row.click(button="right")
                                page.get_by_role("menuitem", name="Rename item", exact=True).click()
                                expect(page.get_by_role("dialog")).to_be_visible()
                                page.get_by_role("button", name="Cancel", exact=True).click()
                                row.focus()
                                page.keyboard.press("Shift+F10")
                                page.get_by_role("menuitem", name="Move item to trash", exact=True).click()
                                expect(page.get_by_role("dialog")).to_contain_text("Move to Google Drive trash?")
                                page.get_by_role("button", name="Cancel", exact=True).click()
                            assert fake.writes == 0
                            page.screenshot(path=f"/tmp/drive-sidebar-{engine.name}.png")
                            panel.get_by_role("button", name="Open folder Exercises").click()
                            expect(panel.get_by_label("Current Drive folder")).to_have_text("JupyterLite / Exercises")
                            expect(panel.get_by_text("No authorized files in this folder.")).to_be_visible()
                            panel.get_by_role("button", name="Up one folder").click()
                            expect(names).to_have_count(4)
                            reads = fake.workspace_list_reads
                            panel.get_by_role("button", name="Refresh folder").click()
                            expect(panel.get_by_role("button", name="Refresh folder")).to_be_enabled()
                            assert fake.workspace_list_reads > reads
                            # Icon buttons remain keyboard-operable.
                            folder = panel.get_by_role("button", name="Open folder Exercises")
                            folder.focus()
                            page.keyboard.press("Enter")
                            expect(panel.get_by_text("No authorized files in this folder.")).to_be_visible()
                            assert fake.writes == 0
                            command(page, "Notebook and data status")
                            expect(panel.get_by_role("heading", name="Google Drive", exact=True)).to_be_visible()
                            expect(panel.get_by_role("button", name="Download notebook recovery file")).to_be_visible()
                            command(page, "Open folder")
                            expect(panel.get_by_role("toolbar", name="Drive folder actions")).to_be_visible()
                            print(f"Drive sidebar layout/navigation passed: {engine.name}")
                        finally:
                            context.close()
                            browser.close()
            finally:
                server.shutdown()


if __name__ == "__main__":
    main()
