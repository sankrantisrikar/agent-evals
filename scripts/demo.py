"""Serve docs/ on a free port and open the page. The page needs no other server."""

import argparse
import functools
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DOCS = Path(__file__).parent.parent / "docs"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def make_server(port=0):
    """The server is already listening when this returns, so its address is safe to open."""
    return ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(DOCS)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0, help="0 picks a free port")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    with make_server(args.port) as server:
        url = f"http://127.0.0.1:{server.server_port}/demo/"
        print(f"\nOpen {url}\nPress Ctrl+C to stop.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
