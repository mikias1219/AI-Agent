"""Offline tests for Telegram Mini App initData validation (ADR 0038)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from personal_agent.application.security.telegram_webapp import (
    TelegramWebAppError,
    validate_webapp_init_data,
)
from personal_agent.infrastructure.integrations.telegram.client import (
    approval_inline_keyboard,
    open_app_keyboard,
)

BOT_TOKEN = "123456:ABC-DEF"
USER_ID = 42


def _sign(fields: dict[str, str], token: str = BOT_TOKEN) -> str:
    check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret_key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    digest = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": digest})


def _valid_init_data(*, auth_date: int | None = None, user_id: int = USER_ID) -> str:
    user = json.dumps({"id": user_id, "username": "owner"}, separators=(",", ":"))
    fields = {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "user": user,
    }
    return _sign(fields)


def test_accepts_valid_init_data() -> None:
    identity = validate_webapp_init_data(
        _valid_init_data(),
        BOT_TOKEN,
        allowed_user_ids=frozenset({USER_ID}),
    )
    assert identity.user_id == USER_ID
    assert identity.username == "owner"


def test_rejects_bad_hash() -> None:
    raw = _valid_init_data() + "tamper"
    with pytest.raises(TelegramWebAppError, match="signature"):
        validate_webapp_init_data(raw, BOT_TOKEN, allowed_user_ids=frozenset({USER_ID}))


def test_rejects_expired_auth_date() -> None:
    raw = _valid_init_data(auth_date=int(time.time()) - 10_000)
    with pytest.raises(TelegramWebAppError, match="expired"):
        validate_webapp_init_data(raw, BOT_TOKEN, allowed_user_ids=frozenset({USER_ID}))


def test_rejects_non_allowlisted_user() -> None:
    raw = _valid_init_data(user_id=99)
    with pytest.raises(TelegramWebAppError, match="not linked"):
        validate_webapp_init_data(raw, BOT_TOKEN, allowed_user_ids=frozenset({USER_ID}))


def test_rejects_empty_token() -> None:
    with pytest.raises(TelegramWebAppError, match="token"):
        validate_webapp_init_data(_valid_init_data(), "", allowed_user_ids=frozenset({USER_ID}))


def test_approval_keyboard_includes_open_app_when_url_set() -> None:
    markup = approval_inline_keyboard("apr-1", miniapp_url="https://app.example.com")
    rows = markup["inline_keyboard"]
    assert len(rows) == 2
    assert rows[1][0]["web_app"]["url"] == "https://app.example.com/inbox?approval=apr-1"


def test_open_app_keyboard_none_without_url() -> None:
    assert open_app_keyboard("") is None
    kb = open_app_keyboard("https://app.example.com/", start_path="/")
    assert kb is not None
    assert kb["inline_keyboard"][0][0]["web_app"]["url"] == "https://app.example.com/"
