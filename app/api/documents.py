from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.api.deps import get_services
from app.schemas.api import DeleteResponse, DocumentInfo, SummaryResponse
from app.services import Services

router = APIRouter(prefix="/documents", tags=["documents"])


def _to_info(record) -> DocumentInfo:
    return DocumentInfo.model_validate(record.model_dump())


@router.post("", response_model=list[DocumentInfo], summary="Upload one or more PDF/TXT/MD files")
def upload_documents(
    files: list[UploadFile] = File(..., description="Files to ingest (.pdf, .txt, .md)"),
    force: bool = Query(False, description="Re-ingest even if an identical file already exists"),
    services: Services = Depends(get_services),
) -> list[DocumentInfo]:
    limit = services.settings.max_upload_bytes + 1
    return [services.documents.ingest(f.filename or "upload", f.file.read(limit), force=force) for f in files]


@router.post(
    "/reindex",
    response_model=list[DocumentInfo],
    summary="Re-parse, re-chunk and re-embed all documents (after a chunking/embedding change)",
)
def reindex_all(services: Services = Depends(get_services)) -> list[DocumentInfo]:
    return [services.documents.reindex(r.document_id) for r in services.documents.list_all()]


@router.post(
    "/{document_id}/reindex", response_model=DocumentInfo, summary="Re-parse, re-chunk and re-embed one document"
)
def reindex_document(document_id: str, services: Services = Depends(get_services)) -> DocumentInfo:
    return services.documents.reindex(document_id)


@router.get("", response_model=list[DocumentInfo], summary="List documents")
def list_documents(services: Services = Depends(get_services)) -> list[DocumentInfo]:
    return [_to_info(r) for r in services.documents.list_all()]


@router.get("/{document_id}", response_model=DocumentInfo, summary="Get document info")
def get_document(document_id: str, services: Services = Depends(get_services)) -> DocumentInfo:
    return _to_info(services.documents.get(document_id))


@router.delete("/{document_id}", response_model=DeleteResponse, summary="Delete a document, its file and vectors")
def delete_document(document_id: str, services: Services = Depends(get_services)) -> DeleteResponse:
    services.documents.delete(document_id)
    return DeleteResponse(document_id=document_id, deleted=True)


@router.post("/{document_id}/summary", response_model=SummaryResponse, summary="Summarise a document")
def summarize_document(document_id: str, services: Services = Depends(get_services)) -> SummaryResponse:
    return services.extraction.summarize(document_id)
