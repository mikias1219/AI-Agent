# ADR 0039 — Allow Telegram to frame the Mini App

## Status

Accepted

## Context

Compass Mini App opened as a black/blank screen inside Telegram. Production Next.js headers from
ADR 0030 set `X-Frame-Options: DENY` and CSP `frame-ancestors 'none'`. Several Telegram clients
embed Mini Apps in a WebView/iframe; those headers block the document, so the user sees an empty
black sheet. CSP also blocked `https://telegram.org/js/telegram-web-app.js`.

## Decision

- Drop `X-Frame-Options` (no multi-origin allowlist).
- Set CSP `frame-ancestors` to `'self'` plus Telegram origins (`web.telegram.org`, `telegram.org`,
  `*.telegram.org`, `t.me`).
- Allow `script-src` / `connect-src` for `telegram.org` so the official WebApp script can load.

## Consequences

Clickjacking protection is narrower: only Telegram-related ancestors (and self) may embed the app.
Desktop website behaviour is unchanged. Mini App must stay on HTTPS.
