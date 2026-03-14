"""
Lakebase Cold Start Demo - FastAPI Application Entry Point.

Serves the React frontend and exposes API endpoints for
demonstrating Lakebase scale-to-zero and instant wake-up.
"""

from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from server.routes import router

app = FastAPI(
    title="Lakebase Cold Start Demo",
    description="Showcase Lakebase scale-to-zero and instant wake-up",
    version="1.0.0",
)

# Mount API routes
app.include_router(router)

# Serve React frontend
frontend_dist = Path(__file__).parent / "frontend" / "dist"

if frontend_dist.exists():
    # Serve static assets (JS, CSS, images)
    assets_dir = frontend_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    # Serve any other static files at root level (favicon, etc.)
    @app.get("/vite.svg")
    async def serve_vite_svg():
        svg_path = frontend_dist / "vite.svg"
        if svg_path.exists():
            return FileResponse(str(svg_path))

    # SPA fallback - serve index.html for all non-API routes
    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        # Don't intercept API routes
        if full_path.startswith("api/"):
            return {"error": "Not found"}, 404
        return FileResponse(str(frontend_dist / "index.html"))
else:
    @app.get("/")
    async def root():
        return {
            "message": "Lakebase Cold Start Demo API",
            "note": "Frontend not built yet. Run: cd frontend && npm install && npm run build",
        }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
