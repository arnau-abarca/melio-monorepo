"""Writes the API contract to `backend/openapi.json` (task 1.16): `uv run melio-openapi`."""

import json

from melio.infra.settings import BACKEND_DIR, Settings
from melio.main import create_app

CONTRACT_FILE = BACKEND_DIR / "openapi.json"


def render() -> str:
    app = create_app(Settings(environment="test"))
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


def write() -> None:
    CONTRACT_FILE.write_text(render(), encoding="utf-8")
    print(f"Written: {CONTRACT_FILE}")
