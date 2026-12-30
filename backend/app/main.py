"""Starts the app: the API under /api, and the React pages for every other address."""

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from app import config
from app.controllers import advert, candidates, chat, decisions, health, home, jobs, letters, sample
from app.services import approval, screen, worker
from app.services.ai.client import Model, ModelError


def create_app(database_url=None, static_dir=None, session_secret=None, model=None, files_dir=None):
    @asynccontextmanager
    async def lifespan(app):
        try:
            screen.reset_interrupted(app.state.database_url)
        except psycopg.Error:
            logging.getLogger("scout").error("could not reset interrupted checks: database not reachable")
        stop_worker = worker.start(app.state)
        yield
        stop_worker()

    app = FastAPI(title="Scout", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.database_url = database_url or config.database_url()
    app.state.session_secret = session_secret or config.session_secret()
    app.state.files_dir = Path(files_dir or config.files_dir())
    app.state.wake = threading.Event()  # set whenever there is a new CV to check
    app.state.model = model or Model(*config.model_settings(), app.state.database_url)
    site = Path(static_dir or config.static_dir()).resolve()

    app.include_router(health.router)
    app.include_router(home.router)
    app.include_router(jobs.router)
    app.include_router(candidates.router)
    app.include_router(decisions.router)
    app.include_router(chat.router)
    app.include_router(letters.router)
    app.include_router(advert.router)
    app.include_router(sample.router)

    # Some characters cannot be saved. That is the sender's problem to fix, not a crash.
    @app.exception_handler(psycopg.DataError)
    @app.exception_handler(UnicodeEncodeError)
    def cannot_save(request, error):
        return JSONResponse({"detail": "Some of that text has characters that cannot be saved. "
                                       "Remove unusual symbols and try again."}, status_code=422)

    @app.exception_handler(RequestValidationError)
    def invalid(request, error):
        # What was sent is not repeated back: it may hold the very characters that cannot be written.
        return JSONResponse({"detail": [{"loc": list(e["loc"]), "msg": e["msg"]} for e in error.errors()]}, status_code=422)

    @app.exception_handler(ModelError)
    def model_failed(request, error):
        return JSONResponse({"detail": str(error)}, status_code=503)

    @app.exception_handler(approval.NotAllowed)
    def not_allowed(request, error):
        return JSONResponse({"detail": error.message}, status_code=error.status)

    @app.get("/{path:path}")
    def page(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)

        file = (site / path).resolve()
        if file.is_relative_to(site) and file.is_file():
            return FileResponse(file)

        # Not a file: it is a page address such as /jobs/5, which React handles.
        return FileResponse(site / "index.html")

    return app


app = create_app()
