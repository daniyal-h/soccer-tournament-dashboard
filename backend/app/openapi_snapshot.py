"""
Committed OpenAPI snapshot of the API contract (see docs/api/v1.md, "Contract Snapshot").

The backend unit tests fail when docs/api/openapi.json differs from the running
app's schema, and the frontend contract test checks its type guards against it.
Regenerate it after changing a route or response model, from backend/:

    python -m app.openapi_snapshot
"""

import copy
import json
from pathlib import Path
from typing import Any

from app.main import app

SNAPSHOT_PATH = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.json"

# routes registered only outside production, so the snapshot does not depend on ENVIRONMENT
NON_PRODUCTION_PATHS = {"/api/v1/rate-limit"}


def build_snapshot() -> dict[str, Any]:
    schema = copy.deepcopy(app.openapi())

    for path in NON_PRODUCTION_PATHS:
        schema["paths"].pop(path, None)

    return schema


def render_snapshot() -> str:
    return json.dumps(build_snapshot(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    SNAPSHOT_PATH.write_text(render_snapshot(), encoding="utf-8", newline="\n")
    print(f"Wrote {SNAPSHOT_PATH}")


if __name__ == "__main__":
    main()
