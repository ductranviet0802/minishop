import logging
import os

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

router = APIRouter(prefix="/health", include_in_schema=False)
logger = logging.getLogger("uvicorn.error")


@router.get("/live")
def live():
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request):
    try:
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM public.products LIMIT 1"))
    except SQLAlchemyError as exc:
        logger.warning("Readiness check failed (%s)", type(exc).__name__)
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}


@router.get("/test-environment")
def test_environment(request: Request):
    if os.environ.get("MINISHOP_TEST_MODE") != "1":
        return JSONResponse({"status": "unavailable"}, status_code=404)

    with request.app.state.engine.connect() as connection:
        marker = connection.execute(text(
            "SELECT project, mode FROM public.minishop_environment WHERE singleton"
        )).mappings().one_or_none()

    project = os.environ.get("MINISHOP_COMPOSE_PROJECT")
    if not project or marker is None or (marker["project"], marker["mode"]) != (project, "acceptance"):
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"project": project, "mode": "acceptance"}
