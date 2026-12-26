"""The real client, pointed at a stand-in server on this machine."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.llm import OpenAICompatibleLLM


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            requests.append((self.path, self.headers["Authorization"], json.loads(body)))
            reply = json.dumps(
                {
                    "id": "1",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "made-up",
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "stop",
                            "message": {"role": "assistant", "content": "resume"},
                        }
                    ],
                }
            ).encode()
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


def test_it_sends_a_chat_request_and_returns_the_reply(server):
    base_url, requests = server
    llm = OpenAICompatibleLLM(base_url, "made-up/model", "made-up-key", "none")

    assert asyncio.run(llm.complete("Label this.", "A document.")) == "resume"

    ((path, authorization, body),) = requests
    assert path == "/v1/chat/completions"
    assert authorization == "Bearer made-up-key"
    assert body["model"] == "made-up/model"
    assert body["reasoning_effort"] == "none"
    assert body["messages"] == [
        {"role": "system", "content": "Label this."},
        {"role": "user", "content": "A document."},
    ]


def test_a_schema_asks_for_json_that_matches_it(server):
    base_url, requests = server
    llm = OpenAICompatibleLLM(base_url, "made-up/model", "made-up-key", "none")
    schema = {"title": "Reply", "type": "object", "properties": {"a": {"type": "string"}}}

    # The text comes back as it is, even though it doesn't match.
    assert asyncio.run(llm.complete("List.", "A document.", schema)) == "resume"

    ((_, _, body),) = requests
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["name"] == "Reply"


def test_without_a_key_nothing_is_sent(server, monkeypatch):
    base_url, requests = server
    monkeypatch.setenv("OPENAI_API_KEY", "a-key-for-someone-else")
    llm = OpenAICompatibleLLM(base_url, "made-up/model", "", "none")

    with pytest.raises(RuntimeError, match="API key"):
        asyncio.run(llm.complete("Label this.", "A document."))

    assert requests == []


def test_streamed_replies_are_asked_to_count_their_tokens(server):
    base_url, _ = server
    llm = OpenAICompatibleLLM(base_url, "made-up/model", "made-up-key", "none")

    assert llm.chat._should_stream_usage() is True
