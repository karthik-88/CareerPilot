import json
import os
import secrets

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

MAX_API_TOKEN_LENGTH = 512
MAX_BEARER_TOKEN_LENGTH = 8192

bearer_auth = HTTPBearer(auto_error=False)


def oidc_settings() -> dict[str, str] | None:
    names = {
        "issuer": "CAREERPILOT_OIDC_ISSUER",
        "client_id": "CAREERPILOT_OIDC_CLIENT_ID",
        "client_secret": "CAREERPILOT_OIDC_CLIENT_SECRET",
        "session_secret": "CAREERPILOT_SESSION_SECRET",
    }
    configured = {
        key: os.environ.get(environment_name, "").strip()
        for key, environment_name in names.items()
    }
    if not any(configured.values()):
        return None
    if not all(configured.values()):
        raise RuntimeError(
            "OIDC requires CAREERPILOT_OIDC_ISSUER, "
            "CAREERPILOT_OIDC_CLIENT_ID, CAREERPILOT_OIDC_CLIENT_SECRET, "
            "and CAREERPILOT_SESSION_SECRET."
        )
    if len(configured["session_secret"]) < 32:
        raise RuntimeError("CAREERPILOT_SESSION_SECRET must be at least 32 characters.")
    if not configured["issuer"].startswith("https://"):
        raise RuntimeError("CAREERPILOT_OIDC_ISSUER must use HTTPS.")
    redirect_uri = os.environ.get("CAREERPILOT_OIDC_REDIRECT_URI", "").strip()
    if os.environ.get("CAREERPILOT_ENV") == "production" and not redirect_uri:
        raise RuntimeError(
            "CAREERPILOT_OIDC_REDIRECT_URI is required in production."
        )
    if redirect_uri and not redirect_uri.startswith("https://"):
        raise RuntimeError("CAREERPILOT_OIDC_REDIRECT_URI must use HTTPS.")
    configured["audience"] = (
        os.environ.get("CAREERPILOT_OIDC_AUDIENCE", "").strip()
        or configured["client_id"]
    )
    return configured


def authentication_is_configured() -> bool:
    return bool(configured_api_keys() or oidc_settings())


def configured_api_keys() -> dict[str, str]:
    raw_keys = os.environ.get("CAREERPILOT_API_KEYS")
    if not raw_keys:
        return {}

    try:
        keys = json.loads(raw_keys)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            "CAREERPILOT_API_KEYS must be a JSON object mapping bearer "
            "tokens to user IDs."
        ) from error

    if not isinstance(keys, dict):
        raise RuntimeError(
            "CAREERPILOT_API_KEYS must map bearer tokens of 32-512 ASCII "
            "characters to non-empty user IDs."
        )

    normalized_keys = {}
    for token, user_id in keys.items():
        if (
            not isinstance(token, str)
            or len(token) < 32
            or len(token) > MAX_API_TOKEN_LENGTH
            or not token.isascii()
            or any(character.isspace() for character in token)
            or not isinstance(user_id, str)
            or not user_id.strip()
            or len(user_id) > 200
        ):
            raise RuntimeError(
                "CAREERPILOT_API_KEYS must map bearer tokens of 32-512 ASCII "
                "characters to non-empty user IDs."
            )
        normalized_keys[token] = user_id.strip()

    return normalized_keys


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_auth),
) -> str:
    from app.auth_oidc import (
        OIDCProviderUnavailable,
        verify_oidc_bearer_token,
    )

    keys = configured_api_keys()
    if credentials is not None:
        token = credentials.credentials
        if (
            not token
            or len(token) > MAX_BEARER_TOKEN_LENGTH
            or not token.isascii()
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid bearer token.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        for configured_token, configured_user_id in keys.items():
            if (
                len(token) <= MAX_API_TOKEN_LENGTH
                and secrets.compare_digest(token, configured_token)
            ):
                return configured_user_id

        settings = oidc_settings()
        if settings:
            try:
                return verify_oidc_bearer_token(token, settings)
            except ValueError as error:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid bearer token.",
                    headers={"WWW-Authenticate": "Bearer"},
                ) from error
            except OIDCProviderUnavailable as error:
                raise HTTPException(
                    status_code=503,
                    detail="Identity provider verification is unavailable.",
                ) from error
        if not keys:
            raise HTTPException(
                status_code=503,
                detail="API authentication is not configured.",
            )
        raise HTTPException(
            status_code=401,
            detail="Invalid bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    session = request.scope.get("session", {})
    if session.get("user_id"):
        expected_origin = f"{request.url.scheme}://{request.url.netloc}"
        if (
            request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and request.headers.get("origin") != expected_origin
        ):
            raise HTTPException(
                status_code=403,
                detail="Cross-origin session requests are not allowed.",
            )
        return session["user_id"]

    if not authentication_is_configured():
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured.",
        )

    raise HTTPException(
        status_code=401,
        detail="Authentication is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )
