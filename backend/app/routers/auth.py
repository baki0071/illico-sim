"""Routes de connexion, session et vérification PIN."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from slowapi import Limiter
from slowapi.util import get_remote_address

from backend.app.api.dependencies import get_current_user
from backend.app.core.config import get_settings
from backend.app.core.tokens import create_access_token
from backend.app.schemas.auth import (
    CurrentUserResponse,
    LoginRequest,
    PinVerificationRequest,
    PinVerificationResponse,
    TokenResponse,
)
from backend.app.services.auth import (
    AuthenticationFailed,
    authenticate,
    verify_user_pin,
)

limiter = Limiter(key_func=get_remote_address)
_LOGIN_LIMIT = f"{get_settings().login_rate_limit_per_minute}/minute"
_bearer_scheme = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/auth", tags=["auth"])


def _request_metadata(request: Request) -> tuple[str | None, str | None]:
    ip_address = request.client.host if request.client is not None else None
    user_agent = request.headers.get("user-agent")
    return ip_address, user_agent


@router.post("/login", response_model=TokenResponse)
@limiter.limit(_LOGIN_LIMIT)
def login(
    request: Request,
    response: Response,
    payload: LoginRequest,
) -> TokenResponse:
    ip_address, user_agent = _request_metadata(request)
    try:
        user = authenticate(
            request.app.state.db_path,
            payload.username,
            payload.password,
            ip_address,
            user_agent,
        )
        access_token, expires_in = create_access_token(user["id"], user["role"])
    except AuthenticationFailed:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants invalides",
        ) from None
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service d'authentification indisponible",
        ) from exc
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=access_token, expires_in=expires_in)


@router.get("/me", response_model=CurrentUserResponse)
def current_session(
    current_user: dict = Depends(get_current_user),
) -> CurrentUserResponse:
    return CurrentUserResponse(**current_user)


@router.post("/verify-pin", response_model=PinVerificationResponse)
@limiter.limit(_LOGIN_LIMIT)
def verify_pin(
    request: Request,
    response: Response,
    payload: PinVerificationRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> PinVerificationResponse:
    ip_address, user_agent = _request_metadata(request)
    try:
        current_user = get_current_user(request, credentials)
        verify_user_pin(
            request.app.state.db_path,
            current_user["id"],
            payload.pin,
            ip_address,
            user_agent,
        )
    except AuthenticationFailed:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Opération refusée",
        ) from None
    response.headers["Cache-Control"] = "no-store"
    return PinVerificationResponse()
