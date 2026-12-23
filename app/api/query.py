from fastapi import APIRouter, Depends, Query

from app.api.deps import get_services
from app.errors import NotFoundError
from app.history import HistoryEntry
from app.schemas.api import QueryRequest, QueryResponse
from app.services import Services

router = APIRouter(tags=["rag"])


@router.post("/query", response_model=QueryResponse, summary="Grounded Q&A with citations (RAG)")
def query(req: QueryRequest, services: Services = Depends(get_services)) -> QueryResponse:
    services.documents.ensure_exist(req.document_ids)
    response = services.qa.answer(req.question, document_ids=req.document_ids, top_k=req.top_k)
    if req.save_history:
        services.history.add(req.question, req.document_ids, response)
    return response


@router.get("/history", response_model=list[HistoryEntry], summary="Saved Q&A history (oldest first)")
def list_history(
    limit: int = Query(100, ge=1, le=500), services: Services = Depends(get_services)
) -> list[HistoryEntry]:
    return services.history.list(limit)


@router.delete("/history", summary="Clear all saved Q&A history")
def clear_history(services: Services = Depends(get_services)) -> dict:
    return {"deleted": services.history.clear()}


@router.delete("/history/{entry_id}", summary="Delete one saved Q&A entry")
def delete_history_entry(entry_id: str, services: Services = Depends(get_services)) -> dict:
    if not services.history.delete(entry_id):
        raise NotFoundError(f"History entry '{entry_id}' not found")
    return {"deleted": 1}
