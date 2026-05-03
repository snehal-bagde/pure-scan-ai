from fastapi import APIRouter, Depends
from api.schemas.request_schemas import AnalyzeTextRequest
from api.schemas.response_schemas import AnalysisResponse
from api.controllers.analysis_controller import AnalysisController
from api.dependencies import get_analysis_controller

router = APIRouter(tags=["analysis"])


@router.post("/analyze/text", response_model=AnalysisResponse)
async def analyze_text(
    request: AnalyzeTextRequest,
    controller: AnalysisController = Depends(get_analysis_controller),
) -> AnalysisResponse:
    return await controller.analyze_text(request)
