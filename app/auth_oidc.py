from functools import lru_cache
import hashlib

import httpx
import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError


class OIDCProviderUnavailable(RuntimeError):
    pass


def oidc_user_id(issuer: str, subject: str) -> str:
    identity = f"{issuer.rstrip('/')}|{subject}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return f"oidc:{digest}"


@lru_cache(maxsize=4)
def _jwks_client(issuer: str) -> PyJWKClient:
    discovery_url = issuer.rstrip("/") + "/.well-known/openid-configuration"
    try:
        response = httpx.get(
            discovery_url,
            timeout=httpx.Timeout(5, connect=3),
            follow_redirects=False,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise OIDCProviderUnavailable(
            "OIDC discovery is temporarily unavailable."
        ) from error

    metadata = response.json()
    if not isinstance(metadata, dict) or metadata.get("issuer") != issuer:
        raise RuntimeError("OIDC discovery issuer does not match configuration.")
    jwks_url = metadata.get("jwks_uri")
    if not isinstance(jwks_url, str) or not jwks_url.startswith("https://"):
        raise RuntimeError("OIDC discovery returned an invalid JWKS URL.")
    return PyJWKClient(jwks_url, cache_keys=True, timeout=5)


def verify_oidc_bearer_token(token: str, settings: dict[str, str]) -> str:
    try:
        signing_key = _jwks_client(settings["issuer"]).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "ES512"],
            audience=settings["audience"],
            issuer=settings["issuer"],
            options={"require": ["exp", "sub"]},
        )
    except InvalidTokenError as error:
        raise ValueError("Invalid OIDC bearer token.") from error
    except PyJWKClientError as error:
        raise OIDCProviderUnavailable(
            "OIDC signing keys are temporarily unavailable."
        ) from error

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise ValueError("Invalid OIDC bearer token.")
    return oidc_user_id(settings["issuer"], subject)
