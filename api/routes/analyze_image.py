from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from api.schemas.response_schemas import JobStatusResponse
from api.controllers.analysis_controller import AnalysisController
from api.dependencies import get_analysis_controller
from core.config import settings
from core.constants import Category

router = APIRouter(tags=["analysis"])


@router.post("/analyze/image", response_model=JobStatusResponse, status_code=202)
async def analyze_image(
    file: UploadFile = File(...),
    category: Category = Form(...),
    product_name: str = Form(None),
    controller: AnalysisController = Depends(get_analysis_controller),
) -> JobStatusResponse:
    if file.content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(status_code=415, detail="Unsupported image format")

    content = await file.read()
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image exceeds size limit")

    return await controller.submit_image_analysis(
        image_bytes=content,
        filename=file.filename,
        category=category,
        product_name=product_name,
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: str,
    controller: AnalysisController = Depends(get_analysis_controller),
) -> JobStatusResponse:
    return await controller.get_job_status(job_id)
