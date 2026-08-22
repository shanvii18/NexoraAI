"""Supplier catalogue upload and profiling endpoints."""

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from app.models.ingestion import IngestionResponse
from app.services.ingestion import IngestionError, process_catalogue_upload

router = APIRouter(prefix="/api/ingestion", tags=["ingestion"])


@router.post("/upload", response_model=IngestionResponse)
async def upload_catalogue(
    file: UploadFile = File(..., description="Supplier catalogue CSV or XLSX file"),
) -> IngestionResponse | JSONResponse:
    """
    Accept a supplier catalogue file, validate it, and return a data profile.

    Files are processed in memory and discarded after profiling.
    """
    try:
        content = await file.read()
        return process_catalogue_upload(file.filename, content)
    except IngestionError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": "error", "detail": exc.message},
        )
    except Exception:  # noqa: BLE001 — never expose internal stack traces
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "detail": "An unexpected error occurred while processing the upload.",
            },
        )
