"""
main.py
=======
FastAPI backend for the Medical Data Engineering Pipeline.

Endpoints
---------
POST /api/process  — triggers MedicalPipeline, returns cleaned data preview
GET  /health       — liveness check

Run (from backend/ directory):
    uvicorn main:app --reload --host 0.0.0.0 --port 8000
"""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, HttpUrl

from scraper_processor import MedicalPipeline

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [API] %(levelname)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Medical Data Engineering Pipeline API",
    description=(
        "FastAPI backend that scrapes, cleans, anonymizes medical data, "
        "tracks it with DVC, and returns a preview to the React dashboard."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ──────────────────────────────────────────────────────────────────────
# Allow the Vite dev server (port 5173) and any localhost origin during development
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",  # fallback for other dev servers
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Request / Response models ─────────────────────────────────────────────────


class ProcessRequest(BaseModel):
    """Body accepted by POST /api/process."""
    url: str = (
        "https://en.wikipedia.org/wiki/List_of_countries_by_cancer_rate"
    )


class ProcessResponse(BaseModel):
    """Shape of the successful response returned by POST /api/process."""
    status: str
    message: str
    data: list[dict[str, Any]]
    dvc_log: list[str]
    total_records: int


# ── Routes ────────────────────────────────────────────────────────────────────


@app.get("/health", tags=["Health"])
async def health_check():
    """Simple liveness probe — returns 200 OK when the server is up."""
    return {"status": "ok", "service": "Medical Data Pipeline API"}


@app.post(
    "/api/process",
    response_model=ProcessResponse,
    tags=["Pipeline"],
    summary="Run the full data pipeline",
    description=(
        "Accepts a URL, runs the full pipeline (scrape → clean → anonymize → DVC), "
        "and returns the first 10 rows of the cleaned dataset."
    ),
)
async def process_pipeline(payload: ProcessRequest):
    """
    Trigger the MedicalPipeline end-to-end and return results.

    - **url**: Wikipedia (or other) page containing a 'wikitable'.

    Returns the pipeline status, a human-readable message, the first 10 rows
    of anonymized data, and the DVC command log.
    """
    logger.info("POST /api/process — url=%s", payload.url)

    try:
        pipeline = MedicalPipeline(url=payload.url)
        result = pipeline.run()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unhandled error in pipeline: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Pipeline raised an unexpected error: {exc}",
        ) from exc

    if result["status"] == "error":
        # Pipeline handled the error internally; surface it as 422 with details
        raise HTTPException(
            status_code=422,
            detail={
                "message": result["message"],
                "dvc_log": result["dvc_log"],
            },
        )

    return ProcessResponse(
        status=result["status"],
        message=result["message"],
        data=result["data"],
        dvc_log=result["dvc_log"],
        total_records=len(result["data"]),
    )


# ── Global exception handler ──────────────────────────────────────────────────


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"status": "error", "message": str(exc)},
    )
