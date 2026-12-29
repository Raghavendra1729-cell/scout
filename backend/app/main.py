"""Starts the app: the API under /api, and the React pages for every other address."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from app import config
from app.routes import public


def create_app(database_url=None, static_dir=None):
    app = FastAPI(title="Scout", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.database_url = database_url or config.database_url()
    site = Path(static_dir or config.static_dir()).resolve()

    app.include_router(public.router)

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
