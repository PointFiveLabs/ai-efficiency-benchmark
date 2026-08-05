#!/usr/bin/env python3
"""BGE embedding sidecar for RTK's embedding ranking leg.

Serves the exact wire contract of apps/cli/internal/mlfilter/embedder:
POST /embed  {"texts": [...]}  ->  {"embeddings": [[...384 floats...], ...]}

Loopback TCP only (the Go client refuses non-loopback URLs). Model:
BAAI/bge-small-en-v1.5 via fastembed/ONNX, loaded OFFLINE from local cache.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ.setdefault("HF_HUB_OFFLINE", "1")
from fastembed import TextEmbedding  # noqa: E402

MODEL = TextEmbedding("BAAI/bge-small-en-v1.5")
print("sidecar: model loaded", flush=True)


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/embed":
            self.send_response(404)
            self.end_headers()
            return
        try:
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            texts = json.loads(body)["texts"]
            vecs = [[float(x) for x in v] for v in MODEL.passage_embed(texts)]
            out = json.dumps({"embeddings": vecs}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        except Exception as e:  # noqa: BLE001 - sidecar must answer, client fails open
            msg = json.dumps({"error": str(e)}).encode()
            self.send_response(500)
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8876
    print(f"sidecar: listening on 127.0.0.1:{port}", flush=True)
    HTTPServer(("127.0.0.1", port), H).serve_forever()
