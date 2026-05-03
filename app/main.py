import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

from app.routers.exolve import router as exolve_router
from app.services.session import purge_loop
from app.services.audio_store import get_local_file

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(purge_loop())
    yield
    task.cancel()


app = FastAPI(
    title="Voice Motivator — MTS Exolve + Yandex",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(exolve_router)


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@app.get("/audio/{filename}")
async def serve_audio(filename: str) -> FileResponse:
    """Serve locally stored TTS audio files to Exolve."""
    # Basic path traversal guard
    if "/" in filename or "\\" in filename or filename.startswith("."):
        return JSONResponse({"error": "invalid filename"}, status_code=400)

    path = get_local_file(filename)
    if path is None:
        return JSONResponse({"error": "not found"}, status_code=404)

    return FileResponse(path, media_type="audio/ogg")
