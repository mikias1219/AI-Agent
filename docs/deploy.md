# Cloud deploy (Vercel + Render + Supabase)

Production layout for **Compass Personal AI Agent**:

- **Frontend** → Vercel (`frontend/`) — Next.js App Router
- **Backend** → Render Docker (`backend/Dockerfile`, `render.yaml`) — control plane
- **Database** → Supabase Postgres (pooler URL)
- **Model** → Production uses `PERSONAL_AGENT_PROVIDER=openai` (free Groq/OpenRouter via `HERMES_*` or `OPENAI_COMPAT_*` secrets). Locally use Ollama/Hermes.
- **Secrets** → GitHub Environment `production`; Actions sync them to Render/Vercel

Production chat answers come from the OpenAI-compatible cloud endpoint. Without `HERMES_API_KEY` / `OPENAI_COMPAT_API_KEY`, deploy falls back to `fake`. Local Ollama remains available via `personal-agent dashboard`.

## One-time platform setup

### 1. Supabase

1. Create a project at [supabase.com](https://supabase.com).
2. Copy the **pooler** connection string → GitHub secret `DATABASE_URL`.
3. Alembic migrations (accounts, Google connections, …) run in CI and on container start.

### 2. Render

> **Free plan:** the service sleeps when idle. `.github/workflows/tick.yml` wakes it every 5 minutes (repository secrets `AURA_API_BASE_URL` and `INTERNAL_TICK_SECRET`), so reminders and briefings can be a few minutes late and the first load after a sleep takes 30-60 s. Switch the Render service to Starter for always-on behaviour.

1. Connect the GitHub repo; web service from `render.yaml` (Docker).
2. Note service id → `RENDER_SERVICE_ID`; API key → `RENDER_API_KEY`.
3. Put the service URL into [`frontend/vercel.json`](../frontend/vercel.json) as the `/api/:path*` rewrite target.

### 3. Vercel (Next.js)

1. Import the repo; **Root Directory** = `frontend`.
2. Framework Preset = **Next.js** with an empty Output Directory.
3. From `frontend/`: `npx vercel link` → store `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` in GitHub Environment `production`.
4. Set `FRONTEND_ORIGIN` (and optionally `TELEGRAM_MINIAPP_URL`) to your production origin, e.g.
   `https://personal-ai-agent-lyart.vercel.app`
   (comma-separated if you use several). Production also accepts
   `https://personal-ai-agent*.vercel.app` deploy URLs automatically.
5. Leave `NEXT_PUBLIC_API_BASE_URL` empty so the app uses same-origin `/api` (rewritten to Render by `vercel.json`).
6. Remove any leftover `VITE_API_BASE_URL` project env vars from before the Next.js migration (CI also removes them).

### 4. Dashboard + integrations

| Secret | Purpose |
| --- | --- |
| `DASHBOARD_SECRET_KEY` | Session signing (≥ 32 chars) |
| `INTERNAL_TICK_SECRET` | Header secret for `POST /internal/tick`. Set it as a **repository** secret (with `AURA_API_BASE_URL`) so both `tick.yml` and the deploy job can read it; the deploy syncs it to Render. Use a value different from `DASHBOARD_SECRET_KEY`. In production the endpoint rejects every call until this is set |
| `MCP_ALLOW_STDIO` (Render env, optional) | Set to `1` only if you want MCP servers that run a local command on the API host. Off by default in production; HTTP MCP servers on public addresses always work |
| `DASHBOARD_PASSWORD_HASH` | Dashboard login hash (synced to Render) |
| `HERMES_API_KEY` (+ optional `HERMES_BASE_URL` / `HERMES_MODEL` / `HERMES_CONTEXT_TOKENS`) | Free cloud inference (Groq/OpenRouter). Or use `OPENAI_COMPAT_*` |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_ALLOWED_CHAT_IDS` | Optional Telegram |
| `TELEGRAM_MINIAPP_URL` | HTTPS Mini App URL (usually same as `FRONTEND_ORIGIN`); synced to Render for menu button / Open App |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REDIRECT_URI` | Google OAuth (prod redirect URI in GitHub/Render) |

For Google OAuth (Connections → Google):

1. Google Cloud Console → APIs & Services → Credentials → Create OAuth client ID (Web application).
2. Authorized redirect URI (**local fallback**): `http://127.0.0.1:8000/api/google/callback`
3. Authorized redirect URI (**production**): `https://personal-agent-api-gy14.onrender.com/api/google/callback`
4. Register **both** URIs on the same Web client so local and production can share the client.
5. Enable **Gmail API**, **Google Calendar API**, and **Google Drive API** for the project.
6. Local `backend/.env`: set `GOOGLE_*` with the local redirect. GitHub Environment `production`: same client id/secret with the production `GOOGLE_REDIRECT_URI` (synced to Render by CI).
7. After connect, the dashboard stores sealed tokens server-side and serves `GET /api/google/gmail|calendar|drive`.

### 5. GitHub Environment `production`

Add the secrets listed in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).  
Also add repository secret `DATABASE_URL` for [`.github/workflows/keep-supabase-awake.yml`](../.github/workflows/keep-supabase-awake.yml).

## Pipeline

On `main` (and `workflow_dispatch`):

1. Backend ruff + pytest; frontend Prettier + Next.js build (scans `.next/`); feature-status check
2. `alembic upgrade head` against `DATABASE_URL`
3. [`scripts/deploy-render.sh`](../scripts/deploy-render.sh) upserts env (`openai` when a free API key is present) and deploys Render
4. Vercel production build (`framework: nextjs`) with same-origin `/api`
5. Smoke `GET /api/health` on Render

PRs run checks only.

## Smoke test after deploy

1. Open the Vercel URL → register / sign in.
2. Confirm Overview shell + Connections (Telegram and Google live; no LinkedIn/Facebook).
3. Open **Chat** — `/api/status` should show `provider: openai` and real answers (not “Okay.”).
4. Google: Connect Google stores tokens and fills Gmail/Calendar/Drive (local `.env` or production `GOOGLE_*` secrets synced to Render).

## Local vs production

| | Local | Production |
| --- | --- | --- |
| UI | Next.js `:3000` (`npm run dev` in `frontend/`) | Vercel (Next.js) |
| API | `127.0.0.1:8000` (Next rewrite) | Render (Vercel `/api` rewrite) |
| `ENVIRONMENT` | `local` | `production` |
| Model | Ollama / Hermes | `openai` (free cloud key) |
| DB | SQLite | Supabase Postgres |
| Google | `GOOGLE_*` in `backend/.env` | GitHub Environment `production` → Render via `deploy-render.sh` |
