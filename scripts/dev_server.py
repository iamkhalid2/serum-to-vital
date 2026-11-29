#!/usr/bin/env python3
"""Local stand-in for Vercel: serves public/ with clean URLs and routes
/api/convert to the same handler class the Vercel function uses.

    python scripts/build_site.py && python scripts/dev_server.py [port]
"""

from __future__ import annotations

import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT))

import convert as api  # noqa: E402

PUBLIC = ROOT / "public"


class DevHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def _is_api(self) -> bool:
        return self.path.split("?")[0].rstrip("/") == "/api/convert"

    def do_GET(self):
        if self._is_api():
            return api.handler.do_GET(self)
        path = self.path.split("?")[0]
        if path != "/" and "." not in path.rsplit("/", 1)[-1]:
            if (PUBLIC / (path.lstrip("/") + ".html")).is_file():
                self.path = path + ".html"
            else:
                self.send_response(404)
                body = (PUBLIC / "404.html").read_bytes()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        return super().do_GET()

    def do_POST(self):
        if self._is_api():
            return api.handler.do_POST(self)
        self.send_error(405)

    # handler methods reach for these helpers on `self`
    _send = api.handler._send
    _error = api.handler._error


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), DevHandler)
    print(f"serving http://127.0.0.1:{port}  (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
