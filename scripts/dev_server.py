#!/usr/bin/env python3
"""Preview the static site on loopback with clean URLs.

    python scripts/build_site.py && python scripts/dev_server.py [port]
"""

from __future__ import annotations

import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"


class DevHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def do_GET(self):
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


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), DevHandler)
    print(f"serving http://127.0.0.1:{port}  (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
