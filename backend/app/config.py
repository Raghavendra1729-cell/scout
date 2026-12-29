"""Settings, read from the environment (Docker Compose fills it from .env)."""

import os
from pathlib import Path

# Where the built React pages are. In Docker this is set to the build folder.
DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def database_url():
    return os.environ.get("DATABASE_URL", "")


def manager_passcode():
    return os.environ.get("MANAGER_PASSCODE", "")


def session_secret():
    return os.environ.get("SESSION_SECRET", "")


def model_settings():
    return [os.environ.get(name, "") for name in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")]


def files_dir():
    return Path(os.environ.get("FILES_DIR", Path(__file__).resolve().parents[2] / "uploads"))


def static_dir():
    return Path(os.environ.get("STATIC_DIR", DEFAULT_STATIC_DIR))
