"""Start an isolated Flask instance for the real Phase 09 browser workflow."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import app as app_module
from app import create_app


def main() -> None:
    # Browser tests must not read the developer's .env or use the normal database.
    app_module.load_dotenv = lambda *_args, **_kwargs: False
    os.environ.pop("GROQ_API_KEY", None)
    port = int(os.environ.get("MDDS_E2E_BACKEND_PORT", "5000"))
    with tempfile.TemporaryDirectory(prefix="mdds-phase09-browser-") as temporary:
        root = Path(temporary)
        app = create_app({
            "SECRET_KEY": "temporary-phase09-browser-test-key",
            "DATABASE_PATH": root / "browser-test.db",
            "INSTANCE_PATH": root / "instance",
            "TESTING": False,
        })
        app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True, load_dotenv=False)


if __name__ == "__main__":
    main()
