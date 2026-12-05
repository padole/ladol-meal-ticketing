# Vercel entry point: every /api/* request is sent here (see vercel.json) and handled by the Flask app in backend/.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app import create_app  # noqa: E402

app = create_app()
