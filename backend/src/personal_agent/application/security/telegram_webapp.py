"""Validate Telegram Mini App ``initData`` (HMAC) without network calls."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl

# Telegram recommends checking auth_date freshness; five minutes is enough for login.
DEFAULT_MAX_AGE_SECONDS = 300


class TelegramWebAppError(ValueError):
    """Raised when initData fails verification or policy checks."""


@dataclass(frozen=True, slots=True)
class TelegramWebAppIdentity:
    user_id: int
    username: str | None
    auth_date: int


def validate_webapp_init_data(
    init_data: str,
    bot_token: str,
    *,
    allowed_user_ids: frozenset[int],
    now: float | None = None,
    max_age_seconds: int = DEFAULT_MAX_AGE_SECONDS,
) -> TelegramWebAppIdentity:
    """Verify Telegram WebApp initData and enforce the owner allowlist.

    Algorithm matches Telegram Bot API docs: HMAC-SHA-256 with key derived from
    ``WebAppData`` + bot token, then hex digest compared to the ``hash`` field.
    """
    raw = (init_data or "").strip()
    if not raw:
        raise TelegramWebAppError("Missing Telegram init data.")
    token = (bot_token or "").strip()
    if not token:
        raise TelegramWebAppError("Telegram bot token is not configured.")

    pairs = parse_qsl(raw, keep_blank_values=True)
    data = dict(pairs)
    received_hash = data.pop("hash", None)
    if not received_hash:
        raise TelegramWebAppError("Telegram init data is missing a hash.")

    check_string = "\n".join(f"{key}={value}" for key, value in sorted(data.items()))
    secret_key = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    calculated = hmac.new(secret_key, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        raise TelegramWebAppError("Telegram init data signature is invalid.")

    try:
        auth_date = int(data.get("auth_date", ""))
    except ValueError as exc:
        raise TelegramWebAppError("Telegram init data has an invalid auth_date.") from exc

    clock = time.time() if now is None else now
    if auth_date > clock + 60:
        raise TelegramWebAppError("Telegram init data auth_date is in the future.")
    if clock - auth_date > max_age_seconds:
        raise TelegramWebAppError(
            "Telegram init data has expired. Open the app again from the bot."
        )

    user_raw = data.get("user")
    if not user_raw:
        raise TelegramWebAppError("Telegram init data is missing user.")
    try:
        user = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise TelegramWebAppError("Telegram init data user is not valid JSON.") from exc
    try:
        user_id = int(user["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise TelegramWebAppError("Telegram init data user id is missing.") from exc

    if user_id not in allowed_user_ids:
        raise TelegramWebAppError(
            "This Telegram account is not linked. Add your chat id to "
            "TELEGRAM_ALLOWED_CHAT_IDS under Connections."
        )

    username = user.get("username")
    return TelegramWebAppIdentity(
        user_id=user_id,
        username=str(username) if username else None,
        auth_date=auth_date,
    )
