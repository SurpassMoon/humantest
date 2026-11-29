from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def server(port):
    handler = partial(SimpleHTTPRequestHandler, directory=Path(__file__).with_name("site"))
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def serve(port):
    with server(port) as httpd:
        print(f"Demo: http://127.0.0.1:{httpd.server_port}", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
