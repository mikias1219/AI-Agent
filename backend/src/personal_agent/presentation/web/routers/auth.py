"""Login, registration, profile and onboarding (Phase 6 split)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from personal_agent.app.container import AppContainer
from personal_agent.application.security.login_lockout import LoginLockoutStore
from personal_agent.application.security.telegram_webapp import (
    TelegramWebAppError,
    validate_webapp_init_data,
)
from personal_agent.application.services.task_service import UNSET
from personal_agent.domain.exceptions import StorageError
from personal_agent.infrastructure.integrations.telegram.runner import build_allowed_chats
from personal_agent.presentation.web.routers._common import (
    DASHBOARD_OWNER,
    SESSION_COOKIE,
    create_dashboard_session,
    profile_payload,
    session_id_of,
    valid_dashboard_session,
)


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=1024)
    email: str = Field(default="", max_length=254)
    remember: bool = False  # 30-day sliding session instead of 12 hours


class RegistrationRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=8, max_length=1024)


class ProfilePatchRequest(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    language: str | None = Field(default=None, min_length=1, max_length=16)
    bio: str | None = None  # length checked by the service (400, not 422)
    birthday: str | None = None  # YYYY-MM-DD or null to clear


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)  # 12..128 checked below so errors are 400


class WizardCompleteRequest(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)


class TelegramWebAppLoginRequest(BaseModel):
    init_data: str = Field(min_length=1, max_length=8192)


def build_auth_router(
    container: AppContainer,
    *,
    session_key: Callable[[], str],
    cookie_secure: bool,
    cookie_samesite: str,
) -> APIRouter:
    router = APIRouter(tags=["auth"])

    def user_payload() -> dict[str, str]:
        """Login label from the account; display name from the profile (single source)."""
        user = container.auth.profile()
        name = container.profiles.get(DASHBOARD_OWNER).name
        if name and name.strip():
            user = {**user, "name": name.strip()}
        return user

    @router.get("/api/auth")
    def auth_status(request: Request) -> dict[str, Any]:
        authenticated = valid_dashboard_session(request, session_key(), container.sessions)
        return {
            "authenticated": authenticated,
            "registered": container.auth.registered(),
            "user": user_payload() if authenticated else None,
            "email_required": container.auth.requires_email(),
        }

    @router.post("/api/auth/telegram")
    def login_telegram(request: Request, body: TelegramWebAppLoginRequest):
        """Mint a dashboard session from verified Telegram Mini App initData (ADR 0038)."""
        remote_addr = request.client.host if request.client else "unknown"
        lockout: LoginLockoutStore = request.app.state.login_lockout
        lock_key = f"tgwebapp:{remote_addr}"
        if lockout.is_locked(lock_key):
            raise HTTPException(status_code=429, detail="Too many attempts. Try again shortly.")
        allowed = build_allowed_chats(container.settings.telegram_allowed_chat_ids)
        try:
            identity = validate_webapp_init_data(
                body.init_data,
                container.settings.telegram_bot_token,
                allowed_user_ids=allowed,
            )
        except TelegramWebAppError as exc:
            lockout.record_failure(lock_key)
            detail = str(exc)
            status = 403 if "not linked" in detail.lower() else 401
            raise HTTPException(status_code=status, detail=detail) from exc
        lockout.clear(lock_key)
        response = JSONResponse(
            {
                "authenticated": True,
                "user": user_payload(),
                "telegram_user_id": identity.user_id,
                "telegram_username": identity.username,
            }
        )
        token = create_dashboard_session(session_key())
        lifetime = container.sessions.create(
            session_id_of(token) or "",
            DASHBOARD_OWNER,
            remember=True,
            now=datetime.now(UTC),
        )
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=int((lifetime - datetime.now(UTC)).total_seconds()),
            httponly=True,
            secure=cookie_secure,
            samesite=cookie_samesite,
            path="/",
        )
        container.audit.record(
            "auth.telegram_miniapp_login",
            DASHBOARD_OWNER,
            {"telegram_user_id": identity.user_id},
        )
        return response

    @router.post("/api/login")
    def login(request: Request, credentials: LoginRequest):
        remote_addr = request.client.host if request.client else "unknown"
        lockout: LoginLockoutStore = request.app.state.login_lockout
        if lockout.is_locked(remote_addr):
            raise HTTPException(status_code=429, detail="Too many attempts. Try again shortly.")
        if not container.auth.verify(credentials.password, credentials.email):
            lockout.record_failure(remote_addr)
            raise HTTPException(status_code=401, detail="Incorrect password.")
        lockout.clear(remote_addr)
        response = JSONResponse({"authenticated": True, "user": user_payload()})
        token = create_dashboard_session(session_key())
        lifetime = container.sessions.create(
            session_id_of(token) or "",
            DASHBOARD_OWNER,
            remember=credentials.remember,
            now=datetime.now(UTC),
        )
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=int((lifetime - datetime.now(UTC)).total_seconds()),
            httponly=True,
            secure=cookie_secure,
            samesite=cookie_samesite,
            path="/",
        )
        return response

    @router.post("/api/register", status_code=201)
    def register(credentials: RegistrationRequest):
        try:
            container.auth.register(credentials.name, credentials.email, credentials.password)
        except StorageError as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        container.audit.record("workspace.registered", "dashboard", {})
        return {"registered": True}

    @router.post("/api/logout")
    def logout(request: Request):
        sid = session_id_of(request.cookies.get(SESSION_COOKIE, ""))
        if sid:
            container.sessions.revoke(sid, datetime.now(UTC))
        response = JSONResponse({"authenticated": False})
        response.delete_cookie(
            "personal_agent_session",
            path="/",
            httponly=True,
            secure=cookie_secure,
            samesite=cookie_samesite,
        )
        return response

    def full_profile() -> dict[str, Any]:
        profile = container.profiles.get(DASHBOARD_OWNER)
        since = container.auth.member_since() or profile.created_at
        if since is None:
            # Env-password workspace with no profile row yet: start the clock now.
            container.profiles.save(profile)
            since = container.profiles.get(DASHBOARD_OWNER).created_at
        return profile_payload(
            profile,
            email=container.auth.profile().get("email", ""),
            has_photo=container.photos.has_photo(DASHBOARD_OWNER),
            member_since=since,
        )

    @router.get("/api/profile")
    def get_profile() -> dict[str, Any]:
        return full_profile()

    @router.patch("/api/profile")
    def patch_profile(request: ProfilePatchRequest) -> dict[str, Any]:
        sent = request.model_fields_set
        try:
            container.profiles.update(
                DASHBOARD_OWNER,
                name=request.name if "name" in sent else UNSET,
                timezone=request.timezone if request.timezone is not None else UNSET,
                language=request.language if request.language is not None else UNSET,
                bio=(request.bio or "") if "bio" in sent else UNSET,
                birthday=request.birthday if "birthday" in sent else UNSET,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if "name" in sent:
            container.auth.sync_name(request.name)
        return full_profile()

    @router.post("/api/auth/password", status_code=204)
    def change_password(request: Request, body: PasswordChangeRequest):
        remote_addr = request.client.host if request.client else "unknown"
        key = f"password:{remote_addr}"
        lockout: LoginLockoutStore = request.app.state.login_lockout
        if lockout.is_locked(key):
            raise HTTPException(status_code=429, detail="Too many attempts. Try again shortly.")
        if not container.auth.verify_current(body.current_password):
            lockout.record_failure(key)
            raise HTTPException(status_code=401, detail="Current password is incorrect.")
        lockout.clear(key)
        if not 12 <= len(body.new_password) <= 128:
            raise HTTPException(400, "The new password must be 12 to 128 characters.")
        if body.new_password == body.current_password:
            raise HTTPException(400, "The new password must be different from the current one.")
        if not container.auth.can_change_password():
            raise HTTPException(409, "This password is managed in backend/.env. Change it there.")
        container.auth.change_password(body.new_password)
        # Audit the event only, never either password.
        container.audit.record("auth.password_changed", DASHBOARD_OWNER, {})
        # The session key derives from the password hash: every older cookie is now invalid.
        # Issue a fresh one so this browser stays signed in.
        container.sessions.revoke_all(DASHBOARD_OWNER, datetime.now(UTC))
        response = Response(status_code=204)
        token = create_dashboard_session(session_key())
        container.sessions.create(
            session_id_of(token) or "", DASHBOARD_OWNER, remember=False, now=datetime.now(UTC)
        )
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=12 * 60 * 60,
            httponly=True,
            secure=cookie_secure,
            samesite=cookie_samesite,
            path="/",
        )
        return response

    @router.get("/api/onboarding")
    def get_onboarding() -> dict[str, Any]:
        return container.onboarding.payload(DASHBOARD_OWNER)

    @router.post("/api/onboarding/wizard")
    def complete_wizard(request: WizardCompleteRequest) -> dict[str, Any]:
        try:
            result = container.onboarding.complete_wizard(
                DASHBOARD_OWNER, name=request.name, timezone=request.timezone
            )
            container.auth.sync_name(request.name)
            return result
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/api/onboarding/skip-briefing")
    def skip_briefing() -> dict[str, Any]:
        return container.onboarding.skip_briefing(DASHBOARD_OWNER)

    return router
