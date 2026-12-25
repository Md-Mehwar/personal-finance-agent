# Personal Finance Agent

[Open the V4.1 demo](https://personal-finance-agent-bice.vercel.app/) · [Local setup](#local-setup) · [Vercel and Neon setup](#vercel-and-neon-setup)

Track income, expenses, budgets, savings goals and recurring payments in Indian rupees. The public demo uses a simulated financial assistant with real calculations on each account’s ledger. Use fictional data only. In a new account, choose **Load sample data** to try a salary, three expenses, a budget and a savings goal.

## Financial Assistant

Ask “I spent ₹350 on lunch and ₹120 on transport. Add both and tell me my remaining budget.” The assistant checks your budget and drafts two expenses. Review the amounts, dates and categories before approving the batch. The backend verifies the changes and saves them in one transaction.

- **Explore your finances** with transaction search, period comparisons, spending trends, budget usage, upcoming payments and unusual expense detection.
- **Plan ahead** with savings targets, expense forecasts and suggested budget limits. Download a PDF report for the period you choose.
- **Review activity** in persistent conversations. Follow tool calls, cancel a request, or approve or reject a proposal. Deletions require explicit confirmation.

These V3 screenshots show the assistant on desktop and mobile with synthetic transactions.

<img src="docs/screenshots/v3-assistant-desktop.png" alt="Desktop assistant showing budget usage and a two-expense approval" width="720">
<img src="docs/screenshots/v3-assistant-mobile.png" alt="Mobile assistant showing a quarterly financial report" width="195">

[Assistant guide and privacy controls](docs/V3_AGENT.md) · [Screenshot walkthrough](docs/WALKTHROUGH.md) · [Local setup](#local-setup)

## Architecture

Vercel serves the React build and routes `/api/*` on the same origin to one FastAPI function in Singapore. The function connects to pooled Neon PostgreSQL with certificate and hostname verification. Secure, HttpOnly, SameSite Strict cookies identify the session. Writes require the canonical origin and a session-bound CSRF token.

The demo planner runs inside the function. Account-scoped services calculate amounts in integer paise. The approval executor revalidates each proposed change against the current ledger before committing it. In an eligible local environment, Gemini can receive selected results after explicit consent.

```mermaid
flowchart LR
    UI[React on Vercel] -->|Same-origin API| API[FastAPI on Vercel]
    API --> Agent[Tool orchestration]
    Agent --> Demo[Simulated planner]
    Agent <-->|Optional with consent| Gemini[Gemini]
    Agent --> Tools[Account-scoped finance services]
    Agent --> Proposals[Stored proposals]
    UI -->|Approve or reject| API
    API --> Approval[Approval executor]
    Proposals --> Approval
    Approval --> Tools
    Tools --> DB[(Neon PostgreSQL)]
    Agent -->|Conversations and quotas| DB
    Proposals --> DB
```

[Architecture and database schema](docs/ARCHITECTURE.md)

## Features

- Account registration, secure sign-in, session restoration, and password changes.
- Dark, light, and system themes with a collapsible sidebar and mobile navigation.
- Income and expense editing and deletion, unified search, filters, sorting, and server-side pagination.
- Overall monthly budgets and separate category budgets with live usage calculations.
- Monthly, yearly, and custom-period analytics, net savings, category and spending trends, and rule-based insights.
- Savings goals with contribution history, and recurring schedules that record a transaction when the user confirms it.
- In-app budget, savings, and recurring notifications with account-level preferences.
- CSV preview, import and filtered export, plus downloadable PDF statements.
- Existing AI category suggestions and Ask My Spending. The mock provider remains the default.

React, TypeScript, Vite, Tailwind CSS, React Router, Lucide, and Recharts power the UI. FastAPI, Pydantic, SQLAlchemy, Psycopg, PostgreSQL, and Alembic power the API and data layer. ReportLab generates PDF reports. Pytest and Playwright verify the application.

## Vercel and Neon setup

1. Use `feature/vercel-serverless` and an existing Neon database in Singapore. From `backend/`, run `.venv/bin/python -m app.migrate` with the production dependencies installed. Enter the direct URI at the hidden prompt and confirm revision `0008`.
2. Import the repository into a single Vercel Hobby project. Select the repository root, the Other preset, Node 24.x and the production branch `feature/vercel-serverless`. The Python runtime uses `.python-version`. Run `npm ci --prefix frontend` to install and `npm run build --prefix frontend` to build `frontend/dist`.
3. Enable Vercel system variables. Set the [production environment variables](docs/VERCEL.md#vercel-setup), including `PFA_DEPLOYMENT=vercel`, `AI_PROVIDER=mock` and the pooled Neon URI as the sensitive `DATABASE_URL`. The function derives its origin from `VERCEL_PROJECT_PRODUCTION_URL`.
4. After deployment, check [health](https://personal-finance-agent-bice.vercel.app/api/health) and [readiness](https://personal-finance-agent-bice.vercel.app/api/ready). Both should return `ok`. Readiness also checks the database revision. These public GET endpoints accept direct browser navigation. Private API routes require the application’s same-origin flow.

### Demo limits

- The assistant handles supported prompts with a daily limit of 12 planner calls per account and 60 across the demo. A single prompt can take several calls. Forecasts are estimates. Recurring payments require confirmation.
- CSV imports accept up to 1 MiB and 1,000 rows. Downloads are capped at 4,000,000 bytes. Filter larger exports by month or transaction type.
- The personal demo uses [Vercel Hobby](https://vercel.com/docs/plans/hobby) and [Neon Free](https://neon.com/docs/introduction/plans). Neon can suspend after five idle minutes, so the first request may take longer. Check project usage and recovery options in the [deployment guide](docs/VERCEL.md#limits-and-hosted-checks).

## Local setup

Use Python 3.13, Node 24, and a local PostgreSQL installation. PostgreSQL 17 was used for verification. On macOS, PostgreSQL installer binaries may be under `/Library/PostgreSQL/17/bin`.

Run these setup commands from the repository root.

```bash
python3.13 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
cp -n .env.example backend/.env
```

For a **new** PostgreSQL database, connect as your local PostgreSQL admin and run the following commands.

```sql
CREATE ROLE finance LOGIN;
\password finance
CREATE DATABASE personal_finance OWNER finance;
\q
```

Set `DATABASE_URL` in `backend/.env` to the database you intend to use. The example uses PostgreSQL over loopback with a placeholder password. URL-encode special characters in the password. For SQLite development use `DATABASE_URL=sqlite:///./finance.db`.

For an **upgrade from an earlier release**, keep the existing `DATABASE_URL` and back up the database. Run `alembic upgrade head` from `backend/` before starting the API. Revisions `0007` and `0008` add external AI consent, execution leases, authentication limits and a one-time sample ledger marker. Existing accounts must opt in again before sending information to an external AI provider.

Start the backend and frontend in separate terminals from the repository root.

```bash
cd backend
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

```bash
cd frontend
npm run dev
```

Open the [application](http://127.0.0.1:5173/), [Swagger API reference](http://127.0.0.1:8000/docs), or [database-backed health endpoint](http://127.0.0.1:8000/api/health). For production use the [single-project Vercel and Neon guide](docs/VERCEL.md).

### Configuration and calculation rules

The app uses INR and defaults to the Asia/Kolkata timezone. Dark is the initial theme. Light and System preferences are saved locally and applied before React mounts. The dashboard's initial month and notification preferences are saved with the account.

Income and expenses are stored as integer paise. Net savings is income minus expenses, and savings rate is net savings divided by income, multiplied by 100. When income is zero, the rate is unavailable. Budget statuses use exact thresholds of 80%, 100%, and above 100%. Budget usage is calculated from saved expenses. Goal contributions represent allocations and do not reduce spending or net savings. Monthly comparisons use matching elapsed days for an in-progress month, and percentage changes are unavailable when the comparison value is zero.

Recurring schedules record only the next due occurrence, on confirmation. A late confirmation uses the original due date. Monthly, quarterly, and yearly schedules keep their start-date anchor and clamp it when a month is shorter.

### CSV and PDF

The CSV template uses UTF-8 and columns `description,type,category,amount,date` in that order. Use `income` or `expense`, a category for that type, a decimal amount in INR, and a date in `YYYY-MM-DD` format. Preview reports each invalid or duplicate row. Invalid rows prevent import. Duplicates are skipped, and a confirmed file can be retried without adding it twice. Default limits are 1 MiB and 1,000 rows, configured by `CSV_MAX_BYTES` and `CSV_MAX_ROWS`.

Use **Reports** for monthly, yearly, or custom-period PDF statements. PDFs include totals, categories, budget performance, and up to 100 recent transactions in the period. The embedded Noto Sans font has the INR glyph and is distributed with its notice. [Noto Sans upstream](https://github.com/notofonts/noto-fonts/blob/main/hinted/ttf/NotoSans/NotoSans-Regular.ttf) · [Font license](backend/app/assets/fonts/OFL.txt)

### AI configuration

The default mock provider needs no key. To use Gemini, set these values in the ignored `backend/.env`, fill in `GEMINI_API_KEY` locally with a Gemini Developer API key, and restart FastAPI.

```dotenv
AI_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
```

Google lists Gemini 3.5 Flash-Lite as a stable model with structured outputs, function calling, and free-tier input and output. Availability and quota depend on the Google project. Google may use free-tier prompts to improve its products. [Gemini 3.5 Flash-Lite and pricing](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite#pricing)

Gemini receives the description selected for categorization or the spending question and any clarification. Category suggestions use a validated JSON schema. Ask My Spending accepts one validated request for a monthly expense summary or clarification. The server resolves the account, retrieves the records, calculates totals, and formats the reply locally. It sends Gemini no stored transactions, account or session IDs, spending totals, or tool results. Avoid including identifying information in prompts.

Enable external AI in **Financial Assistant → AI settings** after reviewing the privacy notice. The same consent controls category suggestions, spending chat and the assistant. It sends Gemini selected structured results, usually aggregates, so the model can choose the next tool. All model-initiated changes are saved as proposals and need approval in the interface. `AI_ENABLED=false` disables AI. Configure the agent's daily quotas and execution limits through the variables listed in `.env.example`. [V3 workflow, tools and privacy](docs/V3_AGENT.md)

For OpenAI, set `AI_PROVIDER=openai`, `OPENAI_API_KEY`, and `OPENAI_MODEL` to a model with Structured Outputs and Responses API function calling. Keep both providers’ keys in backend configuration. The regression suite uses mock or intercepted API responses and needs no provider credentials. [OpenAI quickstart](https://developers.openai.com/api/docs/quickstart)

### API at a glance

| Area | Endpoints under `/api` |
| --- | --- |
| Financial Assistant | `GET/POST /agent/conversations` · `POST /agent/conversations/{id}/messages` · `POST /agent/approvals/{id}/decision` · `GET /agent/activity` · `GET/PUT /agent/preferences` |
| Ledger | `GET /transactions` · `GET /income` · `POST /income` · `GET/PUT/DELETE /income/{id}` · `PUT/DELETE /expenses/{id}` |
| Budgets and analysis | `GET/POST /budgets` · `PUT/DELETE /budgets/{id}` · `GET /overview` · `GET /analytics` |
| Goals | `GET/POST /goals` · `PUT/DELETE /goals/{id}` · `GET/POST /goals/{id}/contributions` · `PUT/DELETE /goals/{id}/contributions/{id}` |
| Recurring | `GET/POST /recurring` · `PUT/DELETE /recurring/{id}` · `PATCH /recurring/{id}/status` · `POST /recurring/{id}/confirm` |
| Transfers and reports | `GET /transactions/export` · `GET /transactions/import/template` · `POST /transactions/import/preview` · `POST /transactions/import/{id}/confirm` · `GET /reports/pdf` |
| Account tools | `POST /settings/sample` · `DELETE /settings/account` · `GET /settings` · `PATCH /settings/profile` · `PUT /settings/preferences` · `POST /settings/password` · `GET /notifications` · `POST /notifications/{id}/read` · `POST /notifications/read-all` |

V1 authentication, expense creation and listing, monthly stats, AI category suggestion, and chat endpoints are still available. Local Swagger exposes the request and response schemas. Direct clients should retain cookies, obtain `X-CSRF-Token` from `GET /api/auth/csrf`, and use the rotated header after login or registration. Create operations for transactions, goals, contributions, and recurring schedules also require an `Idempotency-Key`.

## Verification

From the repository root run the following commands.

```bash
cd backend
.venv/bin/pytest
.venv/bin/alembic check
```

Run `alembic check` after applying migrations to the configured database. To run Pytest on PostgreSQL, set `PFA_TEST_POSTGRES_URL` to a dedicated Psycopg test URL. The fixtures create and remove only their temporary schemas.

From the repository root run the following commands.

```bash
cd frontend
npx playwright install chromium
node --test tests/proxy.test.mjs
npm run e2e
npm run build
```

Set `PLAYWRIGHT_CHANNEL=chrome` to use installed Chrome. Playwright runs Uvicorn and Vite on ports 8011 and 4179 and uses temporary SQLite by default. Set `PFA_E2E_DATABASE_URL` to use a separate PostgreSQL test database. Set `PFA_CAPTURE_AGENT_SCREENSHOTS=1` to capture V3 screenshots or `PFA_CAPTURE_V2_SCREENSHOTS=1` to capture V2 screenshots.

Live Gemini checks are opt-in and use a disposable synthetic ledger. With the Gemini key already configured locally, run `cd backend && PFA_LIVE_GEMINI=1 .venv/bin/python -m tests.live_agent_smoke`. Use `--scenario analysis`, `--scenario approval`, or `--scenario planning` for an individual workflow. These commands consume the configured project's API quota.

## Scope and documentation

Recurring transactions require explicit confirmation. Notifications are in-app and generated on refresh. Production registration and login limits, daily AI quotas and concurrent execution leases persist in PostgreSQL. The account owner can delete individual conversations or use **Settings → Delete account** with their password to remove the entire account. Theme preferences are browser-local. CSV and PDF transfers are user-initiated and the app uses one currency.

- [Architecture and schema](docs/ARCHITECTURE.md)
- [Financial assistant guide and API](docs/V3_AGENT.md)
- [Vercel deployment, privacy, quotas and recovery](docs/VERCEL.md)
- [Render fallback](docs/DEPLOYMENT.md)
- [Interview preparation](docs/INTERVIEW_PREP.md)
- [QA matrix and verification results](docs/TEST_CASE_MATRIX.md)
- [Bug log](docs/BUG_LOG.md)
- [Screenshot walkthrough](docs/WALKTHROUGH.md)
