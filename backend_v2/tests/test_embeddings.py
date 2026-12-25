"""The real client, pointed at a stand-in server on this machine."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.embeddings import OpenAICompatibleEmbedder


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers["Authorization"], body))
            data = [
                {"object": "embedding", "index": i, "embedding": [float(len(text)), 0.0]}
                for i, text in enumerate(body["input"])
            ]
            reply = json.dumps({"object": "list", "model": "made-up", "data": data,
                                "usage": {"prompt_tokens": 1, "total_tokens": 1}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/v1", requests
    httpd.shutdown()
    httpd.server_close()


def test_it_sends_text_in_batches_and_keeps_the_order(server):
    base_url, requests = server
    embedder = OpenAICompatibleEmbedder(base_url, "made-up/model", "made-up-key")
    texts = ["x" * (n + 1) for n in range(150)]

    vectors = asyncio.run(embedder.embed(texts))

    assert [vector[0] for vector in vectors] == [float(n + 1) for n in range(150)]
    assert [len(body["input"]) for _, _, body in requests] == [100, 50]
    path, authorization, body = requests[0]
    assert (path, authorization) == ("/v1/embeddings", "Bearer made-up-key")
    assert body["model"] == "made-up/model"
    assert body["input"][:2] == ["x", "xx"]  # text, not token numbers


def test_without_a_key_nothing_is_sent(server, monkeypatch):
    base_url, requests = server
    monkeypatch.setenv("OPENAI_API_KEY", "a-key-from-the-shell")
    embedder = OpenAICompatibleEmbedder(base_url, "made-up/model", "")

    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        asyncio.run(embedder.embed(["A document."]))

    assert requests == []
