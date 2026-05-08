from pathlib import Path
import sys
import importlib.util

# Allow running `python -m uvicorn main:app` from the `frontend/` directory.
_REPO_ROOT = Path(__file__).resolve().parents[1]
_ROOT_MAIN = _REPO_ROOT / "main.py"
sys.path.insert(0, str(_REPO_ROOT))

spec = importlib.util.spec_from_file_location("root_main", _ROOT_MAIN)
if spec is None or spec.loader is None:
    raise ImportError("Could not load repo-root main.py")
root_main = importlib.util.module_from_spec(spec)
sys.modules["root_main"] = root_main
spec.loader.exec_module(root_main)

app = root_main.app
