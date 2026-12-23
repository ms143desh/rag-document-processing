import secrets

from fastapi import Header, Request

from app.errors import UnauthorizedError
from app.services import Services


def get_services(request: Request) -> Services:
    return request.app.state.services


def require_api_key(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    expected = request.app.state.services.settings.api_key
    if expected and not (x_api_key and secrets.compare_digest(x_api_key, expected)):
        raise UnauthorizedError("Missing or invalid X-API-Key header")
