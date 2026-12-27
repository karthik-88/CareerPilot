import logging
import os
from typing import Annotated
from uuid import UUID, uuid4
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth import configured_api_keys, get_current_user
from app.data.sample_jobs import jobs
from app.data.store import connect, database_path
from app.rate_limit import enforce_chat_rate_limit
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
from app.llm.agent import run_agent

logger = logging.getLogger(__name__)
router = APIRouter()
DATA_MODE = "demo"
DEMO_DATA_NOTICE = (
    "Listings are fictional sample data, not real vacancies."
)


class JobFilterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str | None = None
    location: str | None = None
    experience: str | None = None
    skills: list[str] | None = None
    remote: bool | None = None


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
        "gemini_api_key": bool(
            os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
        ),
    }

    try:
        with connect():
            checks["database"] = True
    except Exception:
        logger.exception("Readiness database check failed")

    try:
        checks["authentication"] = bool(configured_api_keys())
    except RuntimeError:
        logger.exception("Readiness authentication configuration is invalid")

    ready = all(checks.values())
    return JSONResponse(
        content={"status": "ready" if ready else "not_ready", "checks": checks},
        status_code=200 if ready else 503,
    )


@router.get("/meta")
def application_metadata():
    return {
        "data_mode": DATA_MODE,
        "data_notice": DEMO_DATA_NOTICE,
    }


@router.get("/jobs")
def get_jobs(
    request: Request,
    role: str | None = None,
    location: str | None = None,
    experience: str | None = None,
    skills: str | None = None,
    remote: bool | None = None,
):
    allowed_filters = {
        "role",
        "location",
        "experience",
        "skills",
        "remote",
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
        return jobs

    try:
        return filter_jobs(
            role=role,
            location=location,
            experience=experience,
            skills=[item.strip() for item in skills.split(",") if item.strip()]
            if skills is not None
            else None,
            remote=remote,
        )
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

    if not filters:
        raise HTTPException(
            status_code=400,
            detail="At least one filter must be provided",
        )

    try:
        return filter_jobs(**filters)
    except ValueError as error:
        handle_tool_error(error)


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
        "data_mode": DATA_MODE,
        "data_notice": DEMO_DATA_NOTICE,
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
    database_path()
    if os.environ.get("CAREERPILOT_API_KEYS"):
        configured_api_keys()

    allowed_origins = (
        _cors_origins_from_environment()
        if cors_origins is None
        else _validate_cors_origins(cors_origins)
    )

    application = FastAPI(
        title="CareerPilot API",
        description=(
            "CareerPilot job search API. Current listings are fictional "
            "demo data; see /meta and the X-CareerPilot-Data-Mode header."
        ),
        version="1.0.0",
    )
    application.include_router(router)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-CareerPilot-Data-Mode"],
        allow_credentials=False,
    )

    @application.middleware("http")
    async def add_data_mode_header(request, call_next):
        response = await call_next(request)
        response.headers["X-CareerPilot-Data-Mode"] = DATA_MODE
        return response

    return application


app = create_app()
