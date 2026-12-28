"""Browser version. Run: python app.py   (add --offline for scripted replies)"""
import json
import os
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cases import generate_case, load_first_case
from detective import Game, connect

STATIC = Path(__file__).with_name("static")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2"}
LLM = EMBED = None
GAMES = {}  # session id -> (game, lock)


def public(doc):
    """Documents as the player sees them: no solver facts."""
    return {"id": doc["id"], "title": doc["title"], "text": doc["text"], "events": doc.get("events", [])}


def start(body):
    rejected = 0
    if body.get("kind") == "new":
        case, rejected = generate_case(llm=LLM)
    else:
        case = load_first_case()
    while len(GAMES) > 20:
        GAMES.pop(next(iter(GAMES)))
    session = secrets.token_urlsafe(16)
    GAMES[session] = (Game(case, LLM, EMBED), threading.Lock())
    return {"session": session, "title": case["title"], "intro": case["intro"], "questions": case["max_questions"], "documents": len(case["documents"]),
            "date": case["context"]["date"], "place": case["context"]["place"], "rejected": rejected, "model": os.environ.get("LLM_MODEL") if LLM else None,
            "embedding": os.environ.get("EMBED_MODEL") if EMBED else None,
            "suspects": [{"id": s["id"], "name": s["name"], "role": s["role"], "witness": bool(s.get("witness"))} for s in case["suspects"]]}


def act(path, body):
    game, lock = GAMES[body["session"]]
    with lock:
        if path == "/api/search":
            return {"documents": [public(d) for d in game.search(str(body["query"])[:200])]}
        if path == "/api/accuse":
            solved, text = game.accuse(body["who"], body["evidence"])
            return {"solved": solved, "text": text, "wrong": game.wrong_accusations, "used": game.case["max_questions"] - game.questions_left}
        suspect = game.suspects[body["who"]]
        suspect.steps = []
        suspect.use_checker = bool(body.get("check"))
        if path == "/api/ask":
            reply = game.ask(body["who"], str(body["question"])[:400])
        elif path == "/api/show":
            reply = game.show(body["who"], body["document"])
        else:
            raise KeyError(path)
        return {"reply": reply, "steps": suspect.steps, "mood": suspect.mood, "questions": game.questions_left}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, content, kind):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        name = self.path.split("?")[0].lstrip("/") or "index.html"
        file = (STATIC / name).resolve()
        if file.is_relative_to(STATIC.resolve()) and file.is_file() and file.suffix in TYPES:
            self.send(200, file.read_bytes(), TYPES[file.suffix])
        else:
            self.send(404, b"Not found", "text/plain")

    def do_POST(self):
        try:
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("expected JSON")
            length = int(self.headers.get("Content-Length", 0))
            if length > 20000:
                raise ValueError("request too large")
            body = json.loads(self.rfile.read(length))
            status, data = 200, start(body) if self.path == "/api/start" else act(self.path, body)
        except (KeyError, ValueError, TypeError, AttributeError):
            status, data = 400, {"error": "That request didn't work. Reload the page to start again."}
        self.send(status, json.dumps(data).encode(), "application/json")

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows this would let two games share a port


def main():
    global LLM, EMBED
    if "--offline" not in sys.argv:
        LLM, EMBED = connect()
    port = int(os.environ.get("PORT", 8000))
    server = None
    for candidate in range(port, port + 20):
        try:
            server = Server(("127.0.0.1", candidate), Handler)
            break
        except OSError:
            continue
    if not server:
        sys.exit("No free port found. Set PORT to another number.")
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Language model:  {os.environ.get('LLM_MODEL') if LLM else 'none, using scripted replies'}")
    print(f"Embedding model: {os.environ.get('EMBED_MODEL') if EMBED else 'none, using keyword search'}")
    print(f"\nPlay at {url}\nKeep this window open. Press Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
