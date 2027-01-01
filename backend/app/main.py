from collections.abc import Awaitable, Callable

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings
from app.deps import Db
from app.routers import auth, companies, discover, insights, people, sectors, users

docs = get_settings().api_docs
app = FastAPI(
    title="IntelSync AI",
    version="2.0.0",
    docs_url="/api/docs" if docs else None,
    openapi_url="/api/openapi.json" if docs else None,
    redoc_url=None,
)

CLIENT_HEADER = "X-IntelSync-Client"


@app.middleware("http")
async def block_cross_site_writes(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """CSRF defence. Another site cannot add this header without a CORS preflight, and we
    never allow one: the browser app is served from the same origin as the API."""
    if request.method not in {"GET", "HEAD", "OPTIONS"} and CLIENT_HEADER not in request.headers:
        return JSONResponse({"detail": f"Missing {CLIENT_HEADER} header"}, status_code=403)
    return await call_next(request)


api = APIRouter(prefix="/api")


@api.get("/health", tags=["health"])
def health(db: Db) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


for module in (auth, users, sectors, companies, people, insights, discover):
    api.include_router(module.router)
app.include_router(api)
