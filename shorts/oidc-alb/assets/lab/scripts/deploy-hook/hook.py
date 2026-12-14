# Deploy hook. No API key, no JWT library: the ALB has already checked the
# caller's token and written these headers from its claims.
import json, socket
from http.server import BaseHTTPRequestHandler, HTTPServer

class Hook(BaseHTTPRequestHandler):
    def do_POST(self):
        repo = self.headers.get("x-repo")
        ref = self.headers.get("x-ref")
        sha = self.headers.get("x-sha") or ""
        print(f"deploy {repo}@{sha[:7]} from {ref}", flush=True)
        body = json.dumps({"deploying": f"{repo}@{sha[:7]}", "ref": ref}).encode()
        self.send_response(202)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(body)

class Server(HTTPServer):
    address_family = socket.AF_INET6  # Datum networks are IPv6

Server(("::", 8080), Hook).serve_forever()
