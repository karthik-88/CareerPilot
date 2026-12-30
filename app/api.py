import logging
import os
import secrets
from pathlib import Path
from time import perf_counter
from typing import Annotated
from uuid import UUID, uuid4
from urllib.parse import urlsplit

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from authlib.integrations.starlette_client import OAuth, OAuthError
from prometheus_client import CONTENT_TYPE_LATEST
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.middleware.sessions import SessionMiddleware

from app.auth import (
    authentication_is_configured,
    configured_api_keys,
    get_current_user,
    oidc_settings,
)
from app.auth_oidc import oidc_user_id
from app.data.job_repository import job_data_mode, list_jobs
from app.data.store import clear_user_data, database_check, database_path
from app.rate_limit import enforce_chat_rate_limit, rate_limit_backend_ready
from app.tools.chat_history import (
    conversation_exists,
    delete_conversation,
    get_history,
    save_exchange,
)
from app.tools.errors import ResourceNotFoundError
from app.tools.job_details import get_job_details
from app.tools.job_filter import filter_jobs
from app.tools.job_shortlist import (
    add_to_shortlist,
    remove_from_shortlist,
    view_shortlist,
)
from app.tools.job_matcher import match_jobs
from app.tools.resume_parser import ResumeParsingError, extract_text_from_pdf
from app.tools.skill_extractor import extract_skills
from app.llm.agent import run_agent
from app.middleware import RequestBodyLimitMiddleware
from app.observability import (
    configure_logging,
    new_request_id,
    prometheus_response_body,
    record_request,
    request_id_context,
    route_template,
)

logger = logging.getLogger(__name__)
router = APIRouter()
MAX_RESUME_UPLOAD_BYTES = 5 * 1024 * 1024
DEMO_DATA_NOTICE = "Listings are fictional sample data, not real vacancies."
LIVE_DATA_NOTICE = (
    "Listings are sourced from public job boards. Verify availability and "
    "details on the employer's job page."
)


class JobFilterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str | None = None
    location: str | None = None
    experience: str | None = None
    skills: list[str] | None = None
    remote: bool | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=5000,
        ),
    ]
    conversation_id: UUID | None = None


def _validate_cors_origins(origins: list[str]) -> list[str]:
    for origin in origins:
        parsed = urlsplit(origin)
        try:
            hostname = parsed.hostname
            parsed.port
        except ValueError as error:
            raise RuntimeError(
                "CAREERPILOT_CORS_ORIGINS contains an invalid origin."
            ) from error

        if (
            origin == "*"
            or parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or not hostname
            or any(character.isspace() for character in origin)
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise RuntimeError(
                "CAREERPILOT_CORS_ORIGINS must be a comma-separated list "
                "of exact HTTP(S) origins; wildcard origins are not allowed."
            )

    return origins


def _cors_origins_from_environment() -> list[str]:
    raw_origins = os.environ.get("CAREERPILOT_CORS_ORIGINS", "")
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    return _validate_cors_origins(origins)


def handle_tool_error(error: ValueError) -> None:
    status_code = 404 if isinstance(error, ResourceNotFoundError) else 400
    raise HTTPException(status_code=status_code, detail=str(error))


@router.get("/")
def root():
    return {
        "application": "CareerPilot API",
        "docs": "/docs",
        "health": "/health",
    }


@router.get("/auth/status")
def authentication_status(request: Request):
    return {"oidc_enabled": request.app.state.oidc_settings is not None}


@router.get("/auth/login", include_in_schema=False)
async def oidc_login(request: Request):
    oauth = request.app.state.oauth
    settings = request.app.state.oidc_settings
    if oauth is None or settings is None:
        raise HTTPException(status_code=404, detail="OIDC login is not configured.")
    redirect_uri = os.environ.get("CAREERPILOT_OIDC_REDIRECT_URI")
    if not redirect_uri:
        redirect_uri = str(request.url_for("oidc_callback"))
    return await oauth.careerpilot.authorize_redirect(request, redirect_uri)


@router.get("/auth/callback", name="oidc_callback", include_in_schema=False)
async def oidc_callback(request: Request):
    oauth = request.app.state.oauth
    settings = request.app.state.oidc_settings
    if oauth is None or settings is None:
        raise HTTPException(status_code=404, detail="OIDC login is not configured.")
    try:
        token = await oauth.careerpilot.authorize_access_token(request)
    except OAuthError as error:
        logger.warning("OIDC authorization callback failed: %s", error.error)
        raise HTTPException(
            status_code=401,
            detail="Identity provider sign-in failed.",
        ) from error

    userinfo = token.get("userinfo")
    subject = userinfo.get("sub") if userinfo else None
    if not isinstance(subject, str) or not subject:
        logger.error("OIDC callback returned no subject claim.")
        raise HTTPException(status_code=401, detail="Identity response is invalid.")

    request.session.clear()
    request.session["user_id"] = oidc_user_id(settings["issuer"], subject)
    return RedirectResponse("/app", status_code=303)


@router.get("/auth/me")
def authenticated_user(request: Request):
    user_id = request.scope.get("session", {}).get("user_id")
    return {"authenticated": bool(user_id)}


@router.post("/auth/logout", status_code=204)
def oidc_logout(request: Request):
    if "session" in request.scope:
        expected_origin = f"{request.url.scheme}://{request.url.netloc}"
        if request.headers.get("origin") != expected_origin:
            raise HTTPException(
                status_code=403,
                detail="Cross-origin session requests are not allowed.",
            )
        request.session.clear()
    return Response(status_code=204)


@router.delete("/account", status_code=204)
def delete_account_data(
    request: Request,
    user_id: str = Depends(get_current_user),
):
    clear_user_data(user_id)
    if "session" in request.scope:
        request.session.clear()
    return Response(status_code=204)


@router.get("/health")
def health_check():
    return {
        "status": "alive",
        "application": "CareerPilot API",
    }


@router.get("/health/ready")
def readiness_check():
    checks = {
        "database": False,
        "authentication": False,
        "rate_limiter": False,
        "live_job_sources": (
            job_data_mode() != "live"
            or bool(
                os.environ.get("CAREERPILOT_GREENHOUSE_BOARDS")
                or os.environ.get("CAREERPILOT_LEVER_SITES")
            )
        ),
        "gemini_api_key": bool(
            os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
        ),
    }

    try:
        database_check()
        checks["database"] = True
    except Exception:
        logger.exception("Readiness database check failed")

    try:
        checks["authentication"] = authentication_is_configured()
    except RuntimeError:
        logger.exception("Readiness authentication configuration is invalid")

    checks["rate_limiter"] = rate_limit_backend_ready()
    ready = all(checks.values())
    return JSONResponse(
        content={"status": "ready" if ready else "not_ready", "checks": checks},
        status_code=200 if ready else 503,
    )


@router.get("/meta")
def application_metadata():
    mode = job_data_mode()
    return {
        "data_mode": mode,
        "data_notice": DEMO_DATA_NOTICE if mode == "demo" else LIVE_DATA_NOTICE,
    }


@router.get("/jobs")
def get_jobs(
    request: Request,
    role: str | None = None,
    location: str | None = None,
    experience: str | None = None,
    skills: str | None = None,
    remote: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    allowed_filters = {
        "role",
        "location",
        "experience",
        "skills",
        "remote",
        "limit",
        "offset",
    }
    unknown_filters = set(request.query_params) - allowed_filters
    if unknown_filters:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown filter parameters: {', '.join(sorted(unknown_filters))}",
        )

    if all(value is None for value in (
        role,
        location,
        experience,
        skills,
        remote,
    )):
        return list_jobs()[offset:offset + limit]

    try:
        return filter_jobs(
            role=role,
            location=location,
            experience=experience,
            skills=[item.strip() for item in skills.split(",") if item.strip()]
            if skills is not None
            else None,
            remote=remote,
        )[offset:offset + limit]
    except ValueError as error:
        handle_tool_error(error)


@router.get("/jobs/{job_id}")
def get_job(job_id: int):
    try:
        return get_job_details(job_id)
    except ValueError as error:
        handle_tool_error(error)


@router.post("/jobs/filter")
def filter_job_list(request: JobFilterRequest):
    filters = request.model_dump(exclude_none=True)
    limit = filters.pop("limit")
    offset = filters.pop("offset")

    if not filters:
        raise HTTPException(
            status_code=400,
            detail="At least one filter must be provided",
        )

    try:
        return filter_jobs(**filters)[offset:offset + limit]
    except ValueError as error:
        handle_tool_error(error)


@router.post(
    "/resume/analyze",
    dependencies=[Depends(get_current_user)],
)
async def analyze_resume(file: UploadFile = File(...)):
    try:
        media_type = (file.content_type or "").partition(";")[0].strip().lower()
        if media_type != "application/pdf":
            raise HTTPException(
                status_code=415,
                detail="Only PDF files are supported.",
            )
        contents = await file.read(MAX_RESUME_UPLOAD_BYTES + 1)
    finally:
        await file.close()

    if len(contents) > MAX_RESUME_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Resume PDF must be no larger than 5 MB.",
        )

    try:
        resume_text = extract_text_from_pdf(contents)
    except ResumeParsingError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    skills = extract_skills(resume_text)
    return {
        "skills": skills,
        "matches": match_jobs(skills),
        "scoring_formula": (
            "For each job: matched required skills / total required skills, "
            "multiplied by 100 and rounded to the nearest integer."
        ),
        "data_mode": job_data_mode(),
        "data_notice": (
            DEMO_DATA_NOTICE
            if job_data_mode() == "demo"
            else LIVE_DATA_NOTICE
        ),
    }


@router.get("/shortlist")
def get_shortlisted_jobs(user_id: str = Depends(get_current_user)):
    return view_shortlist(user_id=user_id)


@router.post("/shortlist/{job_id}")
def add_job_to_shortlist(
    job_id: int,
    user_id: str = Depends(get_current_user),
):
    try:
        return {"message": add_to_shortlist(job_id, user_id=user_id)}
    except ValueError as error:
        handle_tool_error(error)


@router.delete("/shortlist/{job_id}")
def delete_job_from_shortlist(
    job_id: int,
    user_id: str = Depends(get_current_user),
):
    try:
        return {"message": remove_from_shortlist(job_id, user_id=user_id)}
    except ValueError as error:
        handle_tool_error(error)


@router.post("/chat")
def chat_with_agent(
    request: ChatRequest,
    user_id: str = Depends(get_current_user),
):
    enforce_chat_rate_limit(user_id)
    conversation_id = request.conversation_id or uuid4()
    if request.conversation_id and not conversation_exists(
        user_id,
        str(conversation_id),
    ):
        raise HTTPException(status_code=404, detail="Conversation not found.")

    history = get_history(user_id, str(conversation_id))
    try:
        response = run_agent(
            request.prompt,
            user_id=user_id,
            history=history,
        )
    except ValueError as error:
        handle_tool_error(error)
    except Exception as error:
        logger.exception("Chat request failed")
        raise HTTPException(
            status_code=502,
            detail="The AI agent could not process your request.",
        ) from error

    save_exchange(
        user_id,
        str(conversation_id),
        request.prompt,
        response,
    )
    return {
        "response": response,
        "conversation_id": str(conversation_id),
        "data_mode": job_data_mode(),
        "data_notice": (
            DEMO_DATA_NOTICE
            if job_data_mode() == "demo"
            else LIVE_DATA_NOTICE
        ),
    }


@router.delete("/chat/{conversation_id}", status_code=204)
def delete_chat_conversation(
    conversation_id: UUID,
    user_id: str = Depends(get_current_user),
):
    if not delete_conversation(user_id, str(conversation_id)):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return Response(status_code=204)


def create_app(cors_origins: list[str] | None = None) -> FastAPI:
    if not os.environ.get("CAREERPILOT_DATABASE_URL"):
        database_path()
    job_data_mode()
    configure_logging()
    if os.environ.get("CAREERPILOT_API_KEYS"):
        configured_api_keys()
    configured_oidc = oidc_settings()

    allowed_origins = (
        _cors_origins_from_environment()
        if cors_origins is None
        else _validate_cors_origins(cors_origins)
    )

    application = FastAPI(
        title="CareerPilot API",
        description=(
            "CareerPilot job search API. Review /meta and the "
            "X-CareerPilot-Data-Mode header to identify listing sources."
        ),
        version="1.0.0",
    )
    application.add_middleware(
        RequestBodyLimitMiddleware,
        path="/resume/analyze",
        max_bytes=MAX_RESUME_UPLOAD_BYTES + 128 * 1024,
    )
    application.state.oidc_settings = configured_oidc
    application.state.oauth = None
    if configured_oidc:
        oauth = OAuth()
        oauth.register(
            name="careerpilot",
            server_metadata_url=(
                configured_oidc["issuer"].rstrip("/")
                + "/.well-known/openid-configuration"
            ),
            client_id=configured_oidc["client_id"],
            client_secret=configured_oidc["client_secret"],
            client_kwargs={"scope": "openid profile email"},
        )
        application.state.oauth = oauth
        application.add_middleware(
            SessionMiddleware,
            secret_key=configured_oidc["session_secret"],
            session_cookie="careerpilot_session",
            same_site="lax",
            https_only=os.environ.get("CAREERPILOT_ENV") == "production",
        )
    application.include_router(router)
    @application.get("/metrics", include_in_schema=False)
    def metrics(request: Request):
        expected_token = os.environ.get("CAREERPILOT_METRICS_TOKEN", "")
        if not expected_token:
            raise HTTPException(status_code=404, detail="Not found.")
        authorization = request.headers.get("authorization", "")
        scheme, separator, supplied_token = authorization.partition(" ")
        if (
            scheme.lower() != "bearer"
            or not separator
            or not secrets.compare_digest(
                supplied_token.encode("utf-8"),
                expected_token.encode("utf-8"),
            )
        ):
            raise HTTPException(status_code=404, detail="Not found.")
        return Response(
            content=prometheus_response_body(),
            media_type=CONTENT_TYPE_LATEST,
        )

    static_directory = Path(__file__).with_name("static")
    application.mount(
        "/static",
        StaticFiles(directory=static_directory),
        name="static",
    )

    @application.get("/app", include_in_schema=False)
    def careerpilot_ui():
        return FileResponse(static_directory / "index.html")

    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-CareerPilot-Data-Mode"],
        allow_credentials=bool(configured_oidc),
    )

    @application.middleware("http")
    async def add_data_mode_header(request, call_next):
        response = await call_next(request)
        response.headers["X-CareerPilot-Data-Mode"] = job_data_mode()
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self' "
            + " ".join(allowed_origins)
            + "; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; "
            "form-action 'self'"
        )
        if os.environ.get("CAREERPILOT_ENV") == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        if request.url.path.startswith(("/shortlist", "/chat", "/resume", "/account")):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        return response

    @application.middleware("http")
    async def observe_http_request(request, call_next):
        request_id = new_request_id()
        token = request_id_context.set(request_id)
        started = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            logger.info(
                "HTTP request completed",
                extra={
                    "http_method": request.method,
                    "http_route": route_template(request.scope),
                    "http_status": status,
                    "http_duration_seconds": round(perf_counter() - started, 6),
                },
            )
            return response
        finally:
            record_request(
                request.method,
                route_template(request.scope),
                status,
                perf_counter() - started,
            )
            request_id_context.reset(token)

    return application


app = create_app()
