"""Run the Lambda handler on this computer: python local.py [port]"""
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from lambda_function import handler


class Server(BaseHTTPRequestHandler):
    def _send(self, body=""):
        r = handler({"requestContext": {"http": {"method": self.command}}, "body": body})
        data = r["body"].encode()
        self.send_response(r["statusCode"])
        self.send_header("content-type", r["headers"]["content-type"])
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send()

    def do_POST(self):
        self._send(self.rfile.read(int(self.headers["content-length"])).decode())


class OneAtATime(ThreadingHTTPServer):
    allow_reuse_address = False      # fail loudly if an old copy is still running


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    try:
        server = OneAtATime(("127.0.0.1", port), Server)
    except OSError:
        sys.exit(f"Port {port} is busy. Stop the old copy (Ctrl+C) or run: python local.py {port + 1}")
    print(f"WarmShift on http://localhost:{port}")
    server.serve_forever()
