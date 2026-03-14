from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from contextlib import asynccontextmanager
import os

from server.routes import jobs, metrics, alerts, slos, notifications
from server.db import close_connection, invalidate_cache
from server.llm import invalidate_llm_cache


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    close_connection()


app = FastAPI(title="Jobs Observability", lifespan=lifespan)

app.include_router(jobs.router, prefix="/api")
app.include_router(metrics.router, prefix="/api")
app.include_router(alerts.router, prefix="/api")
app.include_router(slos.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")


@app.post("/api/cache/clear")
def clear_cache():
    """Invalidate all cached query results and LLM cache."""
    invalidate_cache()
    invalidate_llm_cache()
    return {"status": "ok"}


# Serve React frontend
frontend_dir = os.path.join(os.path.dirname(__file__), "frontend", "dist")
if os.path.exists(frontend_dir):
    app.mount("/assets", StaticFiles(directory=os.path.join(frontend_dir, "assets")), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = os.path.join(frontend_dir, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(frontend_dir, "index.html"))
