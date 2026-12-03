# ADR 0038 — Telegram Mini App via existing Next.js + initData session

## Status

Accepted

## Context

Compass already has a Telegram bot (INT-TG-01..03) and a Next.js dashboard on a different origin from the API. The owner wants the full product inside Telegram without maintaining a second frontend. Telegram WebViews are cross-site to the API, so the current production cookie `SameSite=Lax` will not attach on `fetch` from the Mini App.

## Decision

1. Point BotFather / `setChatMenuButton` at the existing HTTPS frontend URL (`TELEGRAM_MINIAPP_URL`, typically the same as `FRONTEND_ORIGIN`).
2. Authenticate with Telegram WebApp `initData`: verify HMAC-SHA-256 per Telegram docs, enforce allowlist, mint the existing dashboard session cookie.
3. When `TELEGRAM_MINIAPP_URL` is set (or production Mini App mode), use `SameSite=None; Secure` for the session cookie so the WebView can call the API with credentials.
4. Label agent runs from the Mini App with origin `telegram_miniapp` using the `X-Compass-Origin` request header (allowed values only).
5. Keep bot push + inline Approve/Deny; add Web App Open App buttons for deep links.

## Consequences

- One UI serves website and Mini App; Telegram shell tweaks (bottom nav, theme) are detection-gated.
- Cross-site cookies require Secure HTTPS and correct CORS credentials (already used for Vercel↔Render).
- Spoofed `initData` cannot mint a session without the bot token; non-allowlisted Telegram users stay out.
