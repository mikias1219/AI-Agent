# Compass — Telegram Mini App

**Date:** 2026-12-03  
**Status:** Accepted  
**Related:** INT-TG-01..03 (bot channel), ADR 0038

## Goal

Open the full Compass dashboard inside Telegram as a Mini App. Keep the website for desktop and the bot for push notifications with an Open App deep link. One FastAPI backend, one Next.js UI, Telegram `initData` login that issues the existing dashboard session cookie.

## Decisions

1. Adapt the existing Next.js app (no second frontend).
2. Full UI: Today, Chat, Inbox, Tasks, Memory, Automations, Connections, Activity, Settings.
3. Auth: server validates WebApp `initData` (HMAC), allowlists `user.id` against `TELEGRAM_ALLOWED_CHAT_IDS`, sets `personal_agent_session`.
4. Production cookies: `SameSite=None; Secure` when `TELEGRAM_MINIAPP_URL` / Mini App cross-origin is in use (Vercel UI ↔ Render API).
5. Agent runs from the Mini App use origin `telegram_miniapp` (via `X-Compass-Origin`).
6. Bot remains allowlisted chat + inline Approve/Deny; notifications add a Web App button.

## Architecture

- Owner opens Menu Button → Next.js (HTTPS) → `POST /api/auth/telegram` → cookie → same `/api/*` as website.
- Bot delivers briefings/reminders/approvals with Open App (`web_app` / `startapp`).
- Website password login unchanged.

## Components

| Layer | Change |
| --- | --- |
| Backend | `validate_webapp_init_data`, `POST /api/auth/telegram`, settings `telegram_miniapp_url`, cookie/CORS, `setChatMenuButton`, Open App markup |
| Frontend | Telegram WebApp provider, auth-gate login, Telegram bottom nav (Today / Chat / Inbox / Tasks / More), `start_param` routing, origin header |
| Docs | This spec, ADR 0038, feature capability `telegram_miniapp` |

## Security

- Never trust client identity without HMAC verify and fresh `auth_date` (~5 minutes).
- Non-allowlisted users get 403 with a clear message.
- Hard ceilings and ToolRegistry unchanged.
- Google OAuth may leave the WebView; Connections copy documents the browser handoff.

## Out of scope

- Separate Mini App codebase; removing website or bot chat; public multi-tenant Mini App; INT-TG-04 voice.

## Acceptance

- Open from bot menu → auto-login → Today / Chat / approve work.
- Notification deep link opens the right screen.
- Unit tests cover initData accept/reject/expired/wrong user offline.
