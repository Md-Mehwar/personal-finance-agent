# V4 portfolio deployment

The branch is `feature/production-deployment`. The stable release is `v3.0.0` at `a28630f`. Keep the production branch pinned in both dashboards and use manual deploys until hosted verification is complete. This setup is for a personal, non-commercial demo with fictional records. The public URL is pending.

## 1. Existing Neon project

Use the fresh Singapore database. In **Connect**, choose the production branch and database, then turn **Connection pooling** off. Copy the direct PostgreSQL URI privately to Render. The service accepts Neon’s standard `postgresql` URI with `sslmode=require` and upgrades it to Psycopg with certificate and hostname verification, Certifi’s public CA bundle and required channel binding. Keep the password URL-encoded. A hostname containing `-pooler` fails the startup check.

Use a dedicated login that owns the application schema and can create tables, indexes and constraints there. For this single-service free plan the same role runs migrations and serves requests. Restrict its access to this database. The application uses three pooled connections, one overflow, a five-second pool wait and an eight-second connection timeout. It recycles idle connections and checks them before reuse.

Use the existing empty database. Never import local data, run regression fixtures or copy a developer environment into production.

## 2. Render Web Service

| Field | Value |
| --- | --- |
| Repository | `Md-Mehwar/personal-finance-agent` |
| Name | `personal-finance-agent-api` or another available name |
| Language | Python 3 |
| Branch | `feature/production-deployment` |
| Region | Singapore |
| Root directory | `backend` |
| Plan | Free |
| Build | `python -m pip install -r requirements-production.txt` |
| Start | `python -m app.deploy` |
| Health check | `/api/health` |
| Auto-Deploy | Off |

Enter the following in **Environment**. Use the dashboard secret field for `DATABASE_URL`. Render supplies `PORT` and `RENDER_EXTERNAL_URL`. The latter supplies the exact allowed backend host.

```dotenv
PYTHON_VERSION=3.13.18
APP_ENV=production
APP_TIMEZONE=Asia/Kolkata
COOKIE_SECURE=true
HEALTH_ONLY=true
AI_ENABLED=false
AI_PROVIDER=gemini
GEMINI_MODEL=gemini-3.5-flash-lite
LOG_LEVEL=info
AGENT_USER_DAILY_CALLS=12
AGENT_GLOBAL_DAILY_CALLS=60
AGENT_MAX_CONCURRENT=1
AGENT_MAX_CALLS=6
AGENT_MAX_ITERATIONS=6
AGENT_TIMEOUT_SECONDS=40
AGENT_INPUT_TOKENS=24000
AGENT_OUTPUT_TOKENS=1024
AGENT_MAX_RETRIES=0
```

The initial deployment exposes only `GET /api/health` and `GET /api/ready`. Leave `FRONTEND_ORIGIN`, `PFA_PROXY_SECRET` and `GEMINI_API_KEY` unset for this stage. Health-only mode protects the service until the Vercel domain is known.

Render Free has no pre-deploy command. The start module validates configuration, upgrades to Alembic head under a PostgreSQL transaction advisory lock and checks tables, foreign keys and indexes. It starts a single Uvicorn worker on `0.0.0.0:$PORT` after success. A failed migration aborts startup. The worker ignores forwarded proxy headers and has access logging disabled.

Check the commit in **Events** and confirm the startup log says `Database ready at revision 0008.` Open the two probes and expect `{"status":"ok"}` on both. Liveness avoids waking Neon during periodic probes. Readiness checks the database and migration table. The direct `/api/auth/csrf` route should return 403. Use the Neon SQL editor for a read-only schema check.

```sql
SELECT version_num FROM alembic_version;
SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;
SELECT conname, contype FROM pg_constraint WHERE conrelid = 'agent_approvals'::regclass;
```

## 3. Vercel Hobby

Import the same repository into a personal Hobby project. Set **Production Branch** to `feature/production-deployment`, **Root Directory** to `frontend`, **Framework** to Vite, **Node.js** to 24.x, **Install** to `npm ci`, **Build** to `npm run build`, and **Output** to `dist`. Keep Fluid compute enabled. Verify the branch and commit before promoting the build. The default Git integration can deploy pushes to the production branch automatically. Preview deployments have no production secrets and the proxy rejects them.

After the project has its canonical HTTPS domain, enter the following for **Production** only. Use bare HTTPS origins with no trailing slash.

| Name | Value |
| --- | --- |
| `BACKEND_URL` | Render’s issued HTTPS origin |
| `FRONTEND_ORIGIN` | The canonical Vercel HTTPS origin |
| `PFA_PROXY_SECRET` | A new random 64-character hexadecimal value, generated privately with `openssl rand -hex 32` |

Enter the identical `FRONTEND_ORIGIN` and `PFA_PROXY_SECRET` in Render and change `HEALTH_ONLY=false`. Save and redeploy Render, then redeploy Vercel to apply its environment. The proxy secret belongs in the server-side function environment. Keep all secrets out of `VITE_` variables and the browser. Only Render needs the database and Gemini credentials.

The Vercel function sends the trusted visitor IP and a private proxy header to Render. Only the trusted frontend can forward authenticated requests. The backend checks the origin on writes, requires CSRF, and issues host-only, Secure, HttpOnly, SameSite Strict cookies. No cross-origin browser access is needed. The SPA serves nested routes through the index fallback. The function has a 90-second limit and an 85-second upstream timeout. A cold start can require a retry.

## 4. External AI and privacy

Keep `AI_ENABLED=false` until the operator has checked Google’s current terms, region eligibility and model quota for the actual project. Google’s unpaid terms prohibit sensitive, confidential or personal input, require adult users, and require paid services for API clients offered in the EEA, Switzerland or the UK. A public worldwide demo should keep Gemini off on this free setup. The app’s synthetic-data confirmation relies on the visitor’s declaration and cannot establish age, location or data provenance.

For an eligible synthetic-data test, create a separate restricted key in Google AI Studio and enter it privately under `GEMINI_API_KEY` on Render. Confirm the project has free access to the reviewed model before changing `AI_ENABLED=true`. The app has no model fallback. Revoke the key and disable AI after the test. [Google terms](https://aistudio.google.com/docs/terms) · [Model pricing](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite#pricing) · [Rate limits](https://aistudio.google.com/docs/rate-limits)

Users must enable the assistant and explicitly consent in **AI settings** before external AI receives prompts, expense descriptions, conversation context or selected results. Google can use unpaid content for product improvement. Paid API content has different handling and limited safety logging. Redaction reduces accidental disclosure. Use fictional inputs. Disabling the preference stops new calls. A call already sent may finish.

Each provider call, including a retry, consumes a daily allowance. The counters reset at midnight UTC. A single turn may consume several calls. Execution slots expire after the configured deadline plus 15 seconds. The agent bounds input using a conservative UTF-8 estimate, limits output per response and requires explicit approval for mutations. Manual finance workflows continue during outages.

## 5. Hosted verification

1. Verify both deployments show the intended Git commit. Open the canonical site in a fresh desktop browser and on mobile. Check the favicon, title, dark default, Light and System themes, and nested-route refresh.
2. Register two independent fictional accounts. Inspect both cookie flags and no-store headers without copying token values. Check login, logout, password change, expiry, refresh, and persistence after a Render restart. Confirm writes without CSRF are rejected and direct backend access fails.
3. Load sample records once. Add and edit income and expenses, check budgets, goals, analytics and recurring payments. Confirm CSV preview, import and export, then download a PDF. Check the other account cannot see any of these records, conversations, pending approvals, activity or reports.
4. For an eligible AI test, check opt-in, category suggestions, multi-step analysis, a follow-up, a rejected proposal and an approved proposal. Replay the decision and verify one mutation. Test plans and PDF downloads. Simulate provider failures using mocks and avoid exhausting actual quota.
5. Delete test accounts using Settings. Record only sanitized outcomes and synthetic screenshots. Publish the verified URL after the hosted checks.

## Free-tier limits and recovery

- [Render Free](https://render.com/docs/free) offers 750 instance hours per workspace per month and spins down after 15 idle minutes. Waking can take about a minute. The [free instance](https://render.com/docs/compute-plans) has 0.1 CPU and 512 MB RAM. The filesystem is ephemeral. Monitor bandwidth and build usage. Avoid adding paid resources or payment details.
- [Neon Free](https://neon.com/docs/introduction/plans) lists 100 CU-hours per project per month, 1 GB storage per project, 5 GB transfer and scale-to-zero after five minutes. Instant restore covers up to six hours. Check the dashboard for the available restore window before maintenance. Keep a separate encrypted backup when needed.
- [Vercel Hobby](https://vercel.com/docs/plans/hobby) includes 100 GB fast data transfer, 10 GB origin transfer and one million function invocations monthly. Check CPU and memory usage as well. [Hobby terms](https://vercel.com/legal/terms) restrict use to personal or non-commercial projects. The [function payload limit](https://vercel.com/docs/functions/limitations) is 4.5 MB. Keep CSV inputs at the default 1 MiB and use shorter export ranges if large reports exceed platform limits.
- The target is zero recurring charges for this demo within plan limits. Verify actual usage in each dashboard. Availability, backups and performance are limited. If a quota is exhausted, pause traffic and wait for the free allocation to renew.

## Operations

- **Redeploy** from the intended commit. In Render choose **Manual Deploy** and inspect the migration log. In Vercel select the verified production deployment and redeploy after environment changes. Keep unrelated branches away from production. Independent frontend or backend updates must preserve their API contract.
- **Migrate** by testing the new revision against disposable PostgreSQL first. Check restore availability, then deploy the backend. Prefer additive, backward-compatible changes. For a failed release, restore the previous compatible application commit. Check the actual database revision before rollback. Application rollbacks do not reverse schema changes. Avoid automatic downgrade or database reset.
- **Rotate credentials** by replacing the Render Gemini key, redeploying and revoking the old key. Rotate the Neon role password, replace the direct URI on Render, redeploy and check readiness. Rotate the proxy secret with health-only mode enabled until both services use the new value.
- **Investigate** via Render logs, the request ID and dashboard metrics. A failed readiness check calls for inspection of Neon availability, TLS, role permissions and the migration revision. For a 403 check the browser origin, both proxy settings, the CSRF header and host-only cookies. Sign in again for an expired session. Keep secrets and private records out of logs and support requests.
- **Limit AI** by setting `AI_ENABLED=false` or reducing the daily call caps on Render, then redeploying. Check project quotas before re-enabling. For an AI error, users can continue manual entry.
- **Dependency review** found [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) in Pillow 13.0.0 via ReportLab. The advisory lists no fixed release. This app accepts CSV and generates PDFs using bundled fonts. It has no user image upload or Pillow ImageMath execution path. Recheck the advisory before dependency updates.
