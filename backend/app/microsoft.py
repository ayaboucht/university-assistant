"""Connexion Microsoft et échange du code local contre un JWT."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http import HTTPStatus
from secrets import token_urlsafe
from typing import Annotated
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from msal import ConfidentialClientApplication
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from .auth import AUTH_PREFIX, AUTH_TAG, TokenResponse
from .config import Settings
from .db import get_db
from .dependencies import get_settings
from .errors import ApiError, ErrorResponse
from .microsoft_identity import (
    MICROSOFT_AUTHORITY,
    academic_account_required,
    academic_identity,
    find_academic_user,
)
from .models import User, microsoft_codes, microsoft_flows
from .security import issue_token, signing_key

FLOW_LIFETIME = timedelta(minutes=10)
CODE_LIFETIME = timedelta(seconds=60)
TOKEN_BYTES = 32
MICROSOFT_TIMEOUT_SECONDS = 10
NO_STORE = "no-store"

router = APIRouter(prefix=AUTH_PREFIX, tags=[AUTH_TAG])

SettingsDependency = Annotated[Settings, Depends(get_settings)]
SessionDependency = Annotated[Session, Depends(get_db)]
ExchangeValue = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]


class TokenExchange(BaseModel):
    """Code à usage unique et preuve conservée par le navigateur."""

    code: ExchangeValue
    code_verifier: ExchangeValue


def fingerprint(value: str) -> str:
    """Hache un code avant son stockage ou sa recherche."""
    return sha256(value.encode()).hexdigest()


def microsoft_unavailable() -> ApiError:
    """Signale une configuration ou un service Microsoft indisponible."""
    return ApiError(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "La connexion Microsoft n’est pas disponible.",
        "MICROSOFT_UNAVAILABLE",
    )


def create_microsoft_client(settings: Settings) -> ConfidentialClientApplication:
    """Construit le client confidentiel du tenant EMSI."""
    try:
        tenant = UUID(settings.ms_tenant_id)
        client_id = UUID(settings.ms_client_id)
    except ValueError as error:
        raise microsoft_unavailable() from error
    if (
        not settings.ms_client_secret
        or not settings.ms_client_secret.get_secret_value()
    ):
        raise microsoft_unavailable()
    try:
        return ConfidentialClientApplication(
            str(client_id),
            client_credential=settings.ms_client_secret.get_secret_value(),
            authority=f"{MICROSOFT_AUTHORITY}/{tenant}",
            exclude_scopes=["offline_access"],
            timeout=MICROSOFT_TIMEOUT_SECONDS,
        )
    except (OSError, ValueError) as error:
        raise microsoft_unavailable() from error


def frontend_redirect(settings: Settings, path: str, **query: str) -> RedirectResponse:
    """Redirige vers l’interface configurée avec un code ou un résultat public."""
    url = str(settings.frontend_url).rstrip("/") + path
    return RedirectResponse(
        f"{url}?{urlencode(query)}",
        status_code=HTTPStatus.SEE_OTHER,
        headers={"Cache-Control": NO_STORE, "Referrer-Policy": "no-referrer"},
    )


@router.get(
    "/microsoft/login",
    response_class=RedirectResponse,
    status_code=HTTPStatus.SEE_OTHER,
    responses={HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse}},
)
def microsoft_login(
    settings: SettingsDependency,
    session: SessionDependency,
    code_challenge: Annotated[str, Query(pattern=r"^[0-9a-f]{64}$")],
) -> RedirectResponse:
    """Démarre la connexion et lie l’échange local à son navigateur."""
    client = create_microsoft_client(settings)
    try:
        flow = client.initiate_auth_code_flow(
            ["email"], redirect_uri=str(settings.ms_redirect_uri)
        )
        state = flow["state"]
        auth_uri = flow["auth_uri"]
    except (KeyError, OSError, ValueError) as error:
        raise microsoft_unavailable() from error

    now = datetime.now(UTC)
    session.execute(delete(microsoft_flows).where(microsoft_flows.c.expires_at <= now))
    session.execute(delete(microsoft_codes).where(microsoft_codes.c.expires_at <= now))
    session.execute(
        insert(microsoft_flows).values(
            state_hash=fingerprint(state),
            challenge=code_challenge,
            flow=flow,
            expires_at=now + FLOW_LIFETIME,
        )
    )
    session.commit()
    return RedirectResponse(
        auth_uri,
        status_code=HTTPStatus.SEE_OTHER,
        headers={"Cache-Control": NO_STORE},
    )


def acquire_microsoft_claims(
    settings: Settings, flow: dict[str, object], response: dict[str, str]
) -> dict[str, object]:
    """Achève le flux MSAL et récupère les informations du jeton d’identité."""
    client = create_microsoft_client(settings)
    try:
        result = client.acquire_token_by_auth_code_flow(flow, response)
    except OSError as error:
        raise microsoft_unavailable() from error
    except ValueError as error:
        raise academic_account_required() from error
    claims = result.get("id_token_claims")
    if not isinstance(claims, dict):
        raise academic_account_required()
    return claims


@router.get(
    "/microsoft/callback",
    response_class=RedirectResponse,
    status_code=HTTPStatus.SEE_OTHER,
)
def microsoft_callback(
    request: Request,
    settings: SettingsDependency,
    session: SessionDependency,
) -> RedirectResponse:
    """Consomme l’état Microsoft et remet un code temporaire à Next.js."""
    state = request.query_params.get("state")
    if not state:
        return frontend_redirect(settings, "/login", error="microsoft-login")

    query = (
        delete(microsoft_flows)
        .where(
            microsoft_flows.c.state_hash == fingerprint(state),
            microsoft_flows.c.expires_at > datetime.now(UTC),
        )
        .returning(microsoft_flows.c.flow, microsoft_flows.c.challenge)
    )
    pending = session.execute(query).one_or_none()
    session.commit()
    if pending is None or "code" not in request.query_params:
        return frontend_redirect(settings, "/login", error="microsoft-login")

    try:
        claims = acquire_microsoft_claims(
            settings, pending.flow, dict(request.query_params)
        )
        user = find_academic_user(
            session, academic_identity(claims, settings), settings
        )
    except ApiError as error:
        if error.status_code == HTTPStatus.FORBIDDEN:
            return frontend_redirect(settings, "/login", error="microsoft-account")
        return frontend_redirect(settings, "/login", error="microsoft-unavailable")

    code = token_urlsafe(TOKEN_BYTES)
    session.execute(
        insert(microsoft_codes).values(
            code_hash=fingerprint(code),
            challenge=pending.challenge,
            user_id=user.id,
            expires_at=datetime.now(UTC) + CODE_LIFETIME,
        )
    )
    session.commit()
    return frontend_redirect(settings, "/auth/callback", code=code)


@router.post(
    "/token",
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
    },
)
def exchange_token(
    payload: TokenExchange,
    response: Response,
    settings: SettingsDependency,
    session: SessionDependency,
) -> TokenResponse:
    """Consomme le code local une seule fois avant d’émettre le JWT."""
    key = signing_key(settings)
    query = (
        delete(microsoft_codes)
        .where(
            microsoft_codes.c.code_hash == fingerprint(payload.code),
            microsoft_codes.c.challenge == fingerprint(payload.code_verifier),
            microsoft_codes.c.expires_at > datetime.now(UTC),
        )
        .returning(microsoft_codes.c.user_id)
    )
    user_id = session.scalar(query)
    if user_id is None:
        raise ApiError(
            HTTPStatus.UNAUTHORIZED,
            "Le code de connexion est invalide ou expiré.",
            "INVALID_LOGIN_CODE",
        )
    user = session.get(User, user_id, with_for_update=True)
    if user is None or not user.is_active:
        session.commit()
        raise academic_account_required()

    token = issue_token(user, settings, key)
    session.commit()
    response.headers["Cache-Control"] = NO_STORE
    return TokenResponse(access_token=token)
