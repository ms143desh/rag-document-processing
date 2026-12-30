from fastapi import APIRouter, Depends

from app.api.deps import get_services
from app.schemas.api import SearchRequest, SearchResponse
from app.services import Services

router = APIRouter(tags=["rag"])


@router.post("/search", response_model=SearchResponse, summary="Semantic search over document chunks")
def search(req: SearchRequest, services: Services = Depends(get_services)) -> SearchResponse:
    services.documents.ensure_exist(req.document_ids)
    hits = services.retriever.search(req.query, top_k=req.top_k, document_ids=req.document_ids)
    return SearchResponse(query=req.query, results=hits)
