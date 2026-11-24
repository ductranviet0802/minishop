from typing import Annotated

from fastapi import Depends, Path, Response
from sqlalchemy.orm import Session

from app.database import get_session
from app.schemas import ErrorEnvelope
from app.seed import load_manifest

DatabaseSession = Annotated[Session, Depends(get_session)]
_fixture = load_manifest()


def fixture_id(collection: str, key: str) -> str:
    return next(row["id"] for row in _fixture[collection] if row["key"] == key)


def fixture_path(collection: str, *keys: str):
    return Path(openapi_examples={
        key: {"summary": key, "value": fixture_id(collection, key)}
        for key in keys
    })


def example(value: object, summary: str) -> dict:
    return {"example": {"summary": summary, "value": value}}


def errors(*statuses: int) -> dict:
    descriptions = {
        404: "Resource not found",
        409: "State or uniqueness conflict",
        422: "Invalid request",
        500: "Unexpected error. Use the X-Request-ID header to find the request in server logs.",
    }
    responses = {
        status: {"model": ErrorEnvelope, "description": descriptions[status]}
        for status in (*statuses, 500)
    }
    responses[500]["headers"] = {
        "X-Request-ID": {"description": "Server-generated request UUID", "schema": {"type": "string"}},
    }
    return responses


def created(*statuses: int) -> dict:
    return {
        201: {
            "headers": {
                "Location": {"description": "Path of the new resource", "schema": {"type": "string"}},
            },
        },
        **errors(*statuses),
    }


def set_location(response: Response, collection: str, resource_id: object) -> None:
    response.headers["Location"] = f"/api/v1/{collection}/{resource_id}"
