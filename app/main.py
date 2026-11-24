import logging
from collections.abc import Mapping, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app.database import create_engine_and_session_factory
from app.errors import DomainError
from app.routers import carts, customers, health, orders, products

logger = logging.getLogger("uvicorn.error")
API_VERSION = "1.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine, session_factory = create_engine_and_session_factory()
    app.state.engine = engine
    app.state.session_factory = session_factory
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Mini Shop API Lab",
    version=API_VERSION,
    description=(
        "Practice API testing against a Mini Shop catalog, customers, carts, and orders. "
        "Amounts are integers in Vietnamese đồng (VND). With the lab fixture loaded, the examples "
        "in each operation support standalone exercises. The operation descriptions also show "
        "which response IDs to pass between requests in chains A, B, and C."
    ),
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
)
for router in (products.router, customers.router, carts.router, orders.router):
    app.include_router(router, prefix="/api/v1")
app.include_router(health.router)

app.mount("/static/swagger", StaticFiles(directory=Path(__file__).parent / "static" / "swagger"), name="swagger")


@app.get("/docs", include_in_schema=False)
def swagger_ui():
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="Mini Shop API Lab — Swagger UI",
        swagger_js_url="/static/swagger/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger/swagger-ui.css",
        swagger_favicon_url="/static/swagger/favicon-32x32.png",
    )


def error_response(
    status: int,
    code: str,
    message: str,
    details: Sequence[dict[str, object]] = (),
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "details": list(details)}},
        headers=headers,
    )


@app.exception_handler(DomainError)
async def domain_error(_request: Request, exc: DomainError):
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    details = [
        {"location": error["loc"], "message": error["msg"]}
        for error in exc.errors()
    ]
    return error_response(422, "VALIDATION_ERROR", "Request validation failed", details)


@app.exception_handler(HTTPException)
async def http_error(_request: Request, exc: HTTPException):
    if exc.status_code == 400 and isinstance(exc.__cause__, UnicodeDecodeError):
        return error_response(
            422, "VALIDATION_ERROR", "Request validation failed",
            [{"location": ["body"], "message": "JSON encoding is invalid"}],
        )
    code, message = {
        404: ("NOT_FOUND", "Route not found"),
        405: ("METHOD_NOT_ALLOWED", "HTTP method not allowed"),
    }.get(exc.status_code, ("HTTP_ERROR", "Request could not be completed"))
    return error_response(exc.status_code, code, message, headers=exc.headers)


@app.middleware("http")
async def request_id_and_logging(request: Request, call_next):
    request_id = str(uuid4())
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - keep internal errors out of ASGI trace logging
        logger.error("Unexpected request failure id=%s type=%s", request_id, type(exc).__name__)
        response = error_response(500, "INTERNAL_ERROR", "An unexpected error occurred")

    response.headers["X-Request-ID"] = request_id
    route = getattr(request.scope.get("route"), "path", "(unknown route)")
    if not request.url.path.startswith("/health/"):
        logger.info("Request id=%s route=%s status=%s", request_id, route, response.status_code)
    return response
