import json
import os
import secrets

from fastapi import Header, HTTPException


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
            "CAREERPILOT_API_KEYS must map tokens of at least 32 "
            "characters to non-empty user IDs."
        )

    normalized_keys = {}
    for token, user_id in keys.items():
        if (
            not isinstance(token, str)
            or len(token) < 32
            or not token.isascii()
            or any(character.isspace() for character in token)
            or not isinstance(user_id, str)
            or not user_id.strip()
            or len(user_id) > 200
        ):
            raise RuntimeError(
                "CAREERPILOT_API_KEYS must map tokens of at least 32 "
                "characters to non-empty user IDs."
            )
        normalized_keys[token] = user_id.strip()

    return normalized_keys


def get_current_user(
    authorization: str | None = Header(default=None),
) -> str:
    keys = configured_api_keys()
    if not keys:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured.",
        )

    scheme, separator, token = (authorization or "").partition(" ")
    if (
        scheme.lower() != "bearer"
        or not separator
        or not token
        or len(token) > 512
        or not token.isascii()
    ):
        raise HTTPException(
            status_code=401,
            detail="A bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = None
    for configured_token, configured_user_id in keys.items():
        if secrets.compare_digest(token, configured_token):
            user_id = configured_user_id

    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_id
