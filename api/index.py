# Vercel entry point: every /api/* request is sent here (see vercel.json) and handled by the Flask app in backend/.
import os
import sys
from urllib.parse import parse_qsl, urlencode

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app import create_app  # noqa: E402


class RestorePath:
    """vercel.json rewrites /api/<path> to /api/index?__path=<path>. Depending on Vercel's routing mode Flask sees
    either the original path or /api/index; in the second case put the original path back so the routes match."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        query = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
        original = next((v for k, v in query if k == "__path"), None)
        if original is not None:
            if environ.get("PATH_INFO", "").rstrip("/") in ("/api/index", "/api/index.py", "/api", ""):
                environ["PATH_INFO"] = "/api/" + original.lstrip("/")
            environ["QUERY_STRING"] = urlencode([(k, v) for k, v in query if k != "__path"])
        return self.wsgi_app(environ, start_response)


app = create_app()
app.wsgi_app = RestorePath(app.wsgi_app)
