"""A real crawl against a local stand-in for the proxy and Indeed.

Twisted's reactor runs once per process, so keep this to a single test.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from indeed_scraper import runner, spider


class FakeProxy(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        target = urlparse(parse_qs(urlparse(self.path).query)["url"][0])
        if target.path == "/jobs":
            offset = parse_qs(target.query)["start"][0]
            data = {"metaData": {"mosaicProviderJobCardsModel": {
                "results": [{"jobkey": f"job-{offset}", "title": "Engineer"}],
                "tierSummaries": [{"jobCount": 25}]}}}
            script = f'window.mosaic.providerData["mosaic-provider-jobcards"]={json.dumps(data)};'
        else:
            data = {"jobInfoWrapperModel": {"jobInfoModel": {}}}
            script = f"window._initialData={json.dumps(data)};"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(f"<html><script>{script}</script></html>".encode())


def test_crawl_collects_every_page(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeProxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("SCRAPEOPS_API_KEY", "test-key")
    monkeypatch.setattr(spider, "PROXY_URL", f"http://127.0.0.1:{server.server_port}/?")
    try:
        items = runner.crawl("python", "Texas")
    finally:
        server.shutdown()
    assert {item["jobkey"] for item in items} == {"job-0", "job-10", "job-20"}
