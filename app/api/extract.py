from fastapi import APIRouter, Depends

from app.api.deps import get_services
from app.schemas.api import ExtractionResponse, ExtractRequest
from app.services import Services

router = APIRouter(tags=["extraction"])


@router.post("/extract", response_model=ExtractionResponse, summary="Extract structured JSON from a document")
def extract(req: ExtractRequest, services: Services = Depends(get_services)) -> ExtractionResponse:
    return services.extraction.extract(req.document_id, req.schema_name, req.custom_fields, req.instructions)
