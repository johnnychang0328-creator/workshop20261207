"""Vercel entry point for the volunteer scheduling app. Keep this file a pure re-export.

Vercel turns every .py file in api/ into its own Function when no Python framework preset is
detected. This project has none, so the root app.py is not a Function. This file is the one
Function that serves every request. vercel.json rewrites all paths to it. The Python runtime
loads the top-level name `app`, which is the WSGI callable defined in app.py.
"""

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app import app  # noqa: E402  (needs the repository root on sys.path)

application = app
