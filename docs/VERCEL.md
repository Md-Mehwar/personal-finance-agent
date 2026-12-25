# V4.1 on Vercel and Neon

Use `feature/vercel-serverless`, based on V4 commit `db30651be534d7cbd44b3e779e9944aa1ae4d0c2`. The [public demo](https://personal-finance-agent-bice.vercel.app/) uses this branch. This configuration is for a personal, non-commercial portfolio with fictional records. The [Render fallback](DEPLOYMENT.md) uses the separate `feature/production-deployment` branch.

## Architecture

```mermaid
flowchart LR
    Browser -->|HTTPS| Static[Vercel static React build]
    Browser -->|Same-origin API| Function[FastAPI in Singapore]
    Function -->|Pooled TLS| Neon[(Existing Neon PostgreSQL)]
    Function --> Planner[Simulated assistant]
    Terminal[Manual Alembic migration] -->|Direct TLS| Neon
```

The repository root uses the Other preset. Vite produces static files in `frontend/dist`. The root [Vercel configuration](../vercel.json) routes API paths to [one Python ASGI function](../api/finance.py) before the SPA fallback. Keeping the API on the frontend origin preserves the browser’s cookie and CSRF flow. A second project would require the authenticated proxy used by the Render fallback. The Python function has no persistent server, scheduled jobs or migration side effects. [Python runtime](https://vercel.com/docs/functions/runtimes/python) · [Routing](https://vercel.com/docs/routing/rewrites)

## Prepare the existing Neon database

1. Use the existing Singapore project. In **Connect** select its intended branch, database and schema-owning role. Turn **Connection pooling** off for the direct connection. Keep the TLS query parameters and URL-encoded password. Copy only the PostgreSQL URI from the connection dialog. The migration prompt hides input and rejects pooled endpoints.
2. In a private terminal, use a clean checkout of this branch. Run these commands from the repository root. The last command prompts for the direct URI with input hidden. The command validates the destination before opening a connection. It runs Alembic under a transaction advisory lock and checks the schema, foreign keys and indexes. It never reads a database URL from a developer environment as a fallback.

```bash
python3.13 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-production.txt
cd backend
.venv/bin/python -m app.migrate
```

3. Confirm `Database ready at revision 0008.` The current database stays in place. For existing data, check the restore window and back up first. For V4.1 the migration is additive and safe to repeat. Never import the local ledger or use the hosted database for regression fixtures.
4. In the same Neon project and database, turn **Connection pooling** on. Use this second URI only in the Vercel Production environment. It must contain `-pooler` in its hostname. The application upgrades the standard Neon URI to Psycopg with `sslmode=verify-full`, Certifi’s public CA bundle and required channel binding. It disables automatic prepared statements, checks connections before reuse and allows one warm connection plus one overflow per function instance. The pool wait is five seconds, connection timeout eight seconds and recycling interval two minutes. Sessions close after each request. [Neon TLS](https://neon.com/docs/connect/connect-securely) · [Neon pooling](https://neon.com/docs/connect/connection-pooling)

## Vercel setup

Sign up with GitHub for **Hobby** and authorize the personal repository `Md-Mehwar/personal-finance-agent`. Stay on the free plan. If the account asks for payment details, stop before entering them. [Account setup](https://vercel.com/docs/accounts/create-an-account) · [Hobby terms](https://vercel.com/legal/terms)

| Setting | Value |
| --- | --- |
| Production branch | `feature/vercel-serverless` |
| Framework preset | Other |
| Root directory | Repository root, shown as `./` |
| Install command | `npm ci --prefix frontend` |
| Build command | `npm run build --prefix frontend` |
| Output directory | `frontend/dist` |
| Node.js | 24.x |
| Python | 3.14 via `.python-version` |
| Function region | Singapore `sin1` |
| Fluid compute | Enabled |
| Function duration | 90 seconds |
| Domain | Default production `vercel.app` address |
| System environment variables | Enabled |

Vercel defaults to `main` when it exists. If the import screen offers a branch picker, choose the V4.1 branch. Otherwise create a project from a clean checkout of the V4.1 branch with `npx vercel@latest link` and connect the repository with `npx vercel@latest git connect`. Use the same project throughout. In **Settings → Environments → Production → Branch Tracking**, select `feature/vercel-serverless` and save. Under **Deployments → Create Deployment**, enter the branch or verified commit. Check the source commit before testing. [Git integration and branch tracking](https://vercel.com/docs/git) · [CLI linking](https://vercel.com/docs/cli/link)

Set these variables in **Settings → Environment Variables** for **Production** only. Mark `DATABASE_URL` sensitive and paste the pooled URI directly into the dashboard. Keep the direct connection and all provider credentials out of the frontend and Git.

```dotenv
APP_ENV=production
PFA_DEPLOYMENT=vercel
COOKIE_SECURE=true
APP_TIMEZONE=Asia/Kolkata
AI_PROVIDER=mock
AI_ENABLED=true
AGENT_USER_DAILY_CALLS=12
AGENT_GLOBAL_DAILY_CALLS=60
AGENT_MAX_CONCURRENT=1
AGENT_MAX_CALLS=6
AGENT_MAX_ITERATIONS=6
AGENT_TIMEOUT_SECONDS=40
AGENT_MAX_RETRIES=0
AGENT_INPUT_TOKENS=24000
AGENT_OUTPUT_TOKENS=1024
```

The function derives its exact HTTPS origin from `VERCEL_PROJECT_PRODUCTION_URL`. If you choose a different canonical hostname, set `FRONTEND_ORIGIN` to that one HTTPS origin without a trailing slash and redeploy. The API accepts production deployments only. Leave `BACKEND_URL`, `PFA_PROXY_SECRET`, `GEMINI_API_KEY` and `OPENAI_API_KEY` unset. Never prefix a credential with `VITE_`. [System variables](https://vercel.com/docs/environment-variables/system-environment-variables)

## Security and demo behavior

The function checks the canonical host, HTTPS and the Vercel-provided visitor address. Browser writes require the exact origin and a session-bound CSRF token. Session and CSRF cookies are host-only, Secure, HttpOnly, SameSite Strict and scoped to `/`. Login rotates both cookies. Password changes revoke other sessions. Login and registration counters persist in PostgreSQL. Production API responses use private no-store caching. [Vercel request headers](https://vercel.com/docs/headers/request-headers)

The public assistant is explicitly simulated. It recognizes supported prompts, uses real financial tools and stores conversation history. It requires explicit approval for each proposed change. Atomic transactions and the approval status check prevent duplicate writes. Account and global call caps reset at midnight UTC. Execution leases expire after the agent deadline plus 15 seconds. A lost response can be checked in the saved conversation before retrying.

Google’s unpaid Gemini service restricts personal, sensitive and confidential input, and requires paid services for API clients offered in the EEA, Switzerland or the UK. The worldwide free demo uses no external AI provider. Keep live Gemini limited to a separately eligible environment with synthetic data, explicit consent and a restricted key. [Gemini terms](https://aistudio.google.com/docs/terms) · [Model pricing](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite#pricing)

## Limits and hosted checks

- [Vercel Hobby](https://vercel.com/docs/plans/hobby) lists 100 GB fast data transfer, 10 GB origin transfer, one million function invocations, four active CPU hours and 360 GB-hours of provisioned memory. Hobby supports one function region. Fluid compute allows 300 seconds and 2 GB memory. The app uses a 90-second function limit and 40-second agent deadline. The Python bundle limit is 500 MB uncompressed. [Function limits](https://vercel.com/docs/functions/limitations)
- The default request and buffered response ceiling is 4.5 MB. The app limits ordinary writes to 64 KiB, CSV uploads to 1 MiB and 1,000 rows, and downloads to 4,000,000 bytes. PDF reports use the bundled font and in-memory output. For a large export, choose a month or transaction type.
- [Neon Free](https://neon.com/docs/introduction/plans) lists 100 CU-hours per project, 1 GB storage, 5 GB transfer, a five-minute idle suspension and up to six hours of instant restore. Cold starts can delay the first request. The target is zero recurring charges within plan limits. Check actual usage in both dashboards.
- [Pillow CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) currently has no published patched version. ReportLab depends on Pillow. The app accepts CSV and uses a bundled font for PDF rendering. It has no image upload or ImageMath execution route.

Verify `/api/health` returns `{"status":"ok"}` and `/api/ready` also reports revision `0008`. Use two synthetic accounts to verify secure cookies, CSRF, login, logout, password changes, refresh and persistence after idle time. Test sample data, manual ledger edits, budgets, goals, analytics, recurring payments, PDF and CSV transfers. Test the simulated assistant’s history, rejected and approved proposals, and replay one approval. Check account isolation and mobile layouts. Record only sanitized results, then remove the test accounts. Check both public GET probes from a browser link as well as from the application. Cross-site requests to private routes must return 403.

## Maintenance

Use **Deployments** to redeploy a verified commit after changes to environment variables. Check **Settings → Environments** before updating production. The production branch automatically deploys new commits. Keep secrets scoped to Production.

For database changes, test on disposable PostgreSQL, check backup availability and run the direct migration command once before deployment. For a failed release, roll back to a schema-compatible build. A Vercel rollback changes code only. Verify Neon’s restore window independently. Rotate the Neon password in its dashboard, replace the pooled URI on Vercel and redeploy. Disable all assistant features with `AI_ENABLED=false`.

The migration command reports a safe error class, a recognized cause and the PostgreSQL SQLSTATE when available. It omits raw driver text, SQL parameters, role names and connection strings. For TLS failures, check the installed Certifi bundle and the original Neon hostname. For permission errors, check the schema owner and the writable branch. For lock timeouts, allow the concurrent migration to finish. For revision errors, check the selected database and checkout before retrying.

A 403 usually calls for checking the canonical domain, production environment, origin, cookies and CSRF header. A 503 on readiness calls for checking the pooled URL, role, TLS and revision. Use request IDs and sanitized runtime logs. Never include passwords, connection strings, session cookies or financial records in reports.
