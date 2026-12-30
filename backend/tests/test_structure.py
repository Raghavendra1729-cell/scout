"""The shape of the code. Models hold every query, controllers answer the web, services do the recruiter's work.
Each layer may only use the ones below it: controllers > services > models."""

import re
from pathlib import Path

APP = Path(__file__).parent.parent / "app"


def files(*folders):
    return [file for folder in folders for file in (APP / folder).rglob("*.py")]


def imported(file):
    """Every `app...` module a file imports, such as app.models.jobs."""
    found = set()
    for module, names in re.findall(r"(?m)^\s*from (app[\w.]*) import (.+)$", file.read_text()):
        found.update(f"{module}.{name.split(' as ')[0].strip()}" for name in names.split(","))
    return found


def test_only_models_talk_to_the_database():
    # setup.py makes the tables as the database owner, before the app starts.
    for file in [*files("controllers", "services"), APP / "main.py", APP / "config.py"]:
        assert ".execute(" not in file.read_text(), file.name


def test_only_controllers_answer_the_web():
    for file in files("models", "services"):
        assert "fastapi" not in file.read_text(), file.name


def test_each_layer_uses_only_the_ones_below():
    assert files("models") and files("services") and files("controllers")
    for file in files("models"):
        assert all(name.startswith("app.models") for name in imported(file)), file.name
    for file in files("services"):
        assert not any(name.startswith("app.controllers") for name in imported(file)), file.name


def test_every_import_is_at_the_top():
    for file in APP.rglob("*.py"):
        assert not re.search(r"(?m)^[ \t]+(from app|import app)", file.read_text()), file.name
