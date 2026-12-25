"""One same-origin ASGI function for the Vercel project."""

import os
import sys
from pathlib import Path

# The backend uses the same top-level app package as local development and Render.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

if os.environ.get("VERCEL_ENV") != "production" or os.environ.get("PFA_DEPLOYMENT") != "vercel":
    raise RuntimeError("The API requires a production Vercel deployment.")
if not os.environ.get("FRONTEND_ORIGIN") and os.environ.get("VERCEL_PROJECT_PRODUCTION_URL"):
    os.environ["FRONTEND_ORIGIN"] = "https://" + os.environ["VERCEL_PROJECT_PRODUCTION_URL"]

from app.main import app  # noqa: E402,F401
