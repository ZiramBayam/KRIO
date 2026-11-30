"""Consistent error responses shared by all API endpoints."""

from http import HTTPStatus

from fastapi.responses import JSONResponse
from pydantic import BaseModel


class Error(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: Error


def response(status: int, detail, headers=None) -> JSONResponse:
    try:
        fallback = HTTPStatus(status).phrase
    except ValueError:
        fallback = "Request failed"
    if isinstance(detail, list):
        detail = "; ".join(f"{item['field']}: {item['message']}" for item in detail)
    payload = ErrorResponse(error=Error(
        code="VALIDATION_ERROR" if status == 422 else fallback.upper().replace(" ", "_"),
        message=detail if isinstance(detail, str) else fallback,
    ))
    return JSONResponse(status_code=status, content=payload.model_dump(), headers={"Cache-Control": "no-store", **(headers or {})})
