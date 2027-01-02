from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from gamis.runtime import LocalRuntime, default_state_dir

from .api import APIContext, router
from .dashboard import router as dashboard_router
from .schemas import APIModel
from .security import Authenticator, RequestSecurityMiddleware, SESSION_COOKIE, SESSION_SECONDS, cors_origins

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_PATH = REPOSITORY_ROOT / "gamis_dashboard.html"
LOGGER = logging.getLogger(__name__)


class LoginRequest(APIModel):
    username: str
    password: str


def create_app(*, runtime: LocalRuntime | None = None, state_dir: Path | None = None,
               dataset_state_dir: Path | None = None) -> FastAPI:
    supplied_runtime = runtime
    authenticator = Authenticator.from_environment()
    origins = cors_origins()
    production = os.getenv("GAMIS_ENV", "development").lower() == "production"
    dataset_setting = os.getenv("GAMIS_DATASET_WORKSPACE_DIR")
    dataset_dir = dataset_state_dir or (Path(dataset_setting) if dataset_setting else None)
    if dataset_dir is not None and (production or not authenticator.enabled):
        raise RuntimeError("the private dataset workspace needs local authenticated development mode")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        active_runtime = supplied_runtime
        if active_runtime is None:
            active_runtime = LocalRuntime(state_dir or default_state_dir())
        if active_runtime.intake is not None:
            raise RuntimeError("registered dataset state is restricted to the local operator CLI")
        ctx = APIContext(active_runtime)
        app.state.gamis = ctx
        app.state.dataset_workspace = None
        try:
            if dataset_dir is not None:
                normal_dir = active_runtime.state_dir.resolve()
                private_dir = dataset_dir.resolve()
                if normal_dir == private_dir or normal_dir in private_dir.parents or private_dir in normal_dir.parents:
                    raise RuntimeError("dataset and synthetic workspaces need separate state directories")
                private = LocalRuntime(dataset_dir, enable_intake=True)
                app.state.dataset_workspace = APIContext(private)
            yield
        finally:
            if app.state.dataset_workspace is not None:
                app.state.dataset_workspace.close()
            ctx.close()

    app = FastAPI(
        title="GAMIS Local API", version="1.0.0",
        description="HTTP adapter for the existing GAMIS runtime. All worker tool execution remains Gateway-mediated.",
        lifespan=lifespan,
    )
    app.add_middleware(
        RequestSecurityMiddleware, authenticator=authenticator,
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"],
    )
    app.include_router(router)
    app.include_router(dashboard_router)
    app.state.controlled_demos = authenticator.enabled and not production

    @app.exception_handler(HTTPException)
    async def http_error_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict):
            code = str(detail.get("code", f"HTTP_{exc.status_code}"))
            message = str(detail.get("message", detail))
        else:
            code, message = f"HTTP_{exc.status_code}", str(detail)
        return JSONResponse(status_code=exc.status_code, content={"error": {"code": code, "message": message}},
                            headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['type']}"
            for error in exc.errors()
        )
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "INVALID_REQUEST",
                               "message": "Request validation failed." if not details else details}},
        )

    @app.exception_handler(Exception)
    async def internal_error_handler(request: Request, exc: Exception) -> JSONResponse:
        route = request.scope.get("route")
        LOGGER.error("Unhandled GAMIS API error on %s (%s)", getattr(route, "path", "<unmatched>"),
                     type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL_ERROR", "message": "The request could not be completed."}},
        )

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        if not DASHBOARD_PATH.is_file():
            raise HTTPException(status_code=503, detail={
                "code": "DASHBOARD_UNAVAILABLE",
                "message": "The GAMIS dashboard file is missing from this deployment.",
            })
        return FileResponse(DASHBOARD_PATH, media_type="text/html")

    @app.post("/api/auth/login", include_in_schema=False)
    def login(payload: LoginRequest, response: Response) -> dict[str, object]:
        if not authenticator.enabled:
            return {"authenticated": True, "csrf_token": ""}
        token = authenticator.login(payload.username, payload.password)
        if token is None:
            raise HTTPException(status_code=401, detail={
                "code": "INVALID_CREDENTIALS", "message": "The username or password is incorrect.",
            })
        response.set_cookie(
            SESSION_COOKIE, token, max_age=SESSION_SECONDS, path="/", httponly=True,
            secure=authenticator.secure_cookie,
            samesite="none" if authenticator.secure_cookie else "lax",
        )
        return {"authenticated": True, "csrf_token": authenticator.csrf_token(token)}

    @app.get("/api/auth/session", include_in_schema=False)
    def auth_session(request: Request) -> dict[str, object]:
        token = request.cookies.get(SESSION_COOKIE)
        authenticated = authenticator.session_valid(token)
        return {
            "authentication_required": authenticator.enabled,
            "authenticated": authenticated,
            "csrf_token": authenticator.csrf_token(token) if token and authenticated else "",
        }

    @app.post("/api/auth/logout", include_in_schema=False)
    def logout(response: Response) -> dict[str, bool]:
        response.delete_cookie(
            SESSION_COOKIE, path="/", httponly=True, secure=authenticator.secure_cookie,
            samesite="none" if authenticator.secure_cookie else "lax",
        )
        return {"logged_out": True}

    @app.get("/api", include_in_schema=False)
    def api_root() -> dict[str, str]:
        return {"service": "GAMIS Local API", "docs": "/docs", "health": "/health"}

    return app
app = create_app()
