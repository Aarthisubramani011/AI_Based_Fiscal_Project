from pathlib import Path
import sys

# Allow running `uvicorn main:app` from the repo root.
# It adds `backend/` to sys.path so `backend/main.py` can import the `app` package.
_BACKEND_DIR = Path(__file__).resolve().parent / "backend"
sys.path.insert(0, str(_BACKEND_DIR))

from backend.main import app  # noqa: E402

