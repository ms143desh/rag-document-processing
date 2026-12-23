from fastapi import APIRouter, Depends

from app.api.deps import get_services
from app.schemas.api import AgentRequest, AgentResponse
from app.services import Services

router = APIRouter(tags=["agent"])


@router.post("/agent", response_model=AgentResponse, summary="Free-form request handled by a tool-calling agent")
def run_agent(req: AgentRequest, services: Services = Depends(get_services)) -> AgentResponse:
    services.documents.ensure_exist(req.document_ids)
    return services.agent.run(req.instruction, req.document_ids)
