"""The shape of the code: the core never depends on the web routes, and imports never go round in a circle."""

import re
from pathlib import Path

APP = Path(__file__).parent.parent / "app"


def test_only_main_and_the_routes_know_about_the_routes():
    for file in [*APP.glob("*.py"), *(APP / "ai").glob("*.py")]:
        if file.name != "main.py":
            assert "app.routes" not in file.read_text(), file.name


def test_every_import_is_at_the_top():
    for file in APP.rglob("*.py"):
        assert not re.search(r"(?m)^[ \t]+(from app|import app)", file.read_text()), file.name


def test_the_core_does_not_answer_web_requests():
    for file in APP.glob("*.py"):
        if file.name not in ("main.py", "auth.py"):
            assert "fastapi" not in file.read_text(), file.name
