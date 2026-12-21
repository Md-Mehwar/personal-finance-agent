# V3 financial assistant

V2.1 classified expenses and interpreted one monthly spending request. V3 retains those entry points and adds **Financial Assistant**. Gemini selects typed tools, reads their results, and decides what to ask or do next. The browser displays the assistant's explanation alongside the figures and activity recorded by the backend.

## Local setup

Use the existing Python 3.13 virtual environment, Node, and PostgreSQL or SQLite setup in the [README](../README.md). Apply revision `0006` to the existing database with `cd backend && .venv/bin/alembic upgrade head`. Keep the current `DATABASE_URL`. The migration adds agent tables and keeps accounts, sessions and ledger records intact.

Run these commands in separate terminals from the repository root.

```bash
cd backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

```bash
cd frontend
npm run dev
```

For offline use choose `AI_PROVIDER=mock` in the ignored `backend/.env`. For Gemini set `AI_PROVIDER=gemini`, configure `GEMINI_MODEL` and the locally stored `GEMINI_API_KEY`, and restart FastAPI. In **Financial Assistant → AI settings**, enable the assistant after reading the privacy notice. `AI_ENABLED=false` disables AI across the server. Account settings can disable or reset the V3 assistant separately. The legacy OpenAI configuration is independent.

## Tool inventory

| Tool | Backend result or action |
| --- | --- |
| `financial_summary` | Calendar month, year or bounded custom-period income, expenses, net savings, savings rate and per-category amounts |
| `compare_periods` | Two summaries, absolute spending/savings deltas and spending percentage change |
| `find_transactions` | Account-scoped rows filtered by description, income/expense, date, amount or category, with a cap and a match count |
| `monthly_trend` | Monthly income, expenses, net savings and savings rates |
| `budget_utilization` | Overall and category limits, spending, remaining amounts and utilization |
| `savings_goals` | Target, saved and remaining amounts, progress and suggested contributions |
| `recurring_payments` | Schedules or active due and upcoming payments within a date window |
| `unusual_expenses` | Recent-period samples above twice their category median when at least three values are available |
| `forecast_expenses` | Estimated month-end expenses and baseline future monthly expenses and savings |
| `financial_plan` | Historical averages, capacity, proposed limits and required savings contributions |
| `prepare_report` | An authenticated custom-period ReportLab download from the existing reports route |
| `prepare_changes` | An approval card for a validated batch of up to eight actions |
| `finish` | A brief explanation or clarification |

The proposal tool supports creating, editing and deleting income/expenses, creating and updating budgets, creating savings goals, recording contributions, creating and editing schedules, and confirming due recurring payments. Existing targets use temporary aliases derived from account-scoped tools. A filtered transaction must resolve to one exact row before editing or deleting. A transaction edit can specify just the changed fields. Confirmation of a recurring occurrence records a ledger entry.

## Approval and history

1. An approved account sends a message with its session and CSRF token. The orchestrator reserves a conversation lease, loads recent redacted questions and period references, and starts a bounded tool loop.
2. Read tools call existing account-filtered services. The application displays local results, and passes only a reduced version to Gemini. The proposing tool validates each change and records the current fingerprint of affected rows. A proposal expires after 15 minutes by default.
3. Accept or reject in the approval card. For deletions, also select the explicit deletion confirmation. The server atomically claims the pending proposal, locks relevant rows, compares saved fingerprints, validates the stored actions again and executes them in one transaction. It verifies the saved fields, returned totals, or deletion before committing. A replay returns the stored result.
4. History and activity are scoped to the account. Conversations can be created, renamed or deleted. Deleting a conversation removes messages and approvals for that conversation. Financial records created by completed approvals remain in the ledger. Approval activity stays visible in the conversation and activity dialog.

## HTTP endpoints

All routes below are under `/api` and require authentication. Writes also require the existing CSRF token.

| Method and route | Response |
| --- | --- |
| `GET /agent/conversations` · `POST /agent/conversations` | List conversations or create one |
| `GET /agent/conversations/{id}` | Messages, approvals and current tool activity. Use `before` to page backward by message ID |
| `PATCH /agent/conversations/{id}` · `DELETE /agent/conversations/{id}` | Rename or delete an owned conversation |
| `POST /agent/conversations/{id}/messages` | Run one assistant turn |
| `POST /agent/conversations/{id}/cancel` | Cancel the identified run and prevent a late proposal from being stored |
| `POST /agent/approvals/{id}/decision` | Approve or reject the immutable proposal |
| `GET /agent/preferences` · `PUT /agent/preferences` · `DELETE /agent/preferences` | Read, update or reset assistant preferences |
| `GET /agent/activity` | Read a paginated account activity list |
| `GET /insights` | Deterministic dashboard insights for the selected month |
| `GET /reports/pdf` | Generate the report for the authenticated account at download time |

## Privacy, limits and financial methods

Gemini receives the prompt, a bounded set of redacted recent questions and period labels, and selected structured tool results. The assistant favors aggregate data. Raw ledger descriptions, goal names, account IDs, emails and notes are omitted from retrieved tool results sent to Gemini. Record aliases are local to one turn. Typed API keys, recognizable credentials, email addresses and long account-number patterns are redacted. Automatic function execution and continuation are disabled. Gemini's protocol metadata lives in memory during the current call sequence. Conversation records contain no hidden reasoning or raw provider payloads. [Google Gemini data terms](https://aistudio.google.com/docs/terms)

`AGENT_MAX_CALLS` and `AGENT_MAX_ITERATIONS` bound execution. `AGENT_TIMEOUT_SECONDS` limits the loop, with each SDK request bounded by the remaining time and a 12-second limit. Input context is limited locally using a conservative UTF-8 size bound. `AGENT_OUTPUT_TOKENS` limits provider output per call. The per-user and global call budgets persist in PostgreSQL and reset at midnight UTC. Retryable failures use bounded exponential backoff. Quota failures return immediately. The assistant uses the configured model and tracks provider token counts when supplied. [Gemini rate limits](https://aistudio.google.com/docs/rate-limits)

Financial amounts remain integer paise. Historical averages include empty completed months and need at least two observed months for a personalized forecast or plan. Month-end pace is an estimate and requires at least seven elapsed calendar days with recorded data. Budget scenarios treat user-supplied one-time income separately. Savings contributions are allocations tracked by the ledger. Analytics describe observed changes without attributing an unsupported cause.

## Operational limits

- Chat text appears after the turn completes. The interface polls server tool activity while waiting. An in-flight provider request can finish after cancellation; the server discards its late result.
- Conversation context is a rolling window of redacted questions and recent periods. Older answers remain available in history and may require restating the context in a new message.
- Outlier detection examines the configured recent-record sample. Estimates are sensitive to incomplete ledgers and seasonal spending.
- Insights are calculated on dashboard and notification refreshes. Account event keys deduplicate notifications. No background scheduler or financial action runs automatically.
- The mock has deterministic workflow coverage. The Gemini provider handles the flexible natural-language workflow. A complex request may need clarification or smaller steps.
- Reports are regenerated from the signed-in ledger when downloaded. The report link represents a period, not a stored historical snapshot.
- The daily AI quotas persist across worker restarts. The existing burst limit for authentication remains process-local.

## Deployment preparation

The intended deployment is Vercel for the React build, Render for FastAPI and Alembic, and Neon for PostgreSQL. Configure Vercel to proxy `/api/:path*` to Render before the SPA index fallback. Use relative `/api` requests so cookies and CSRF remain same-origin in the browser. Verify that the proxy forwards `Set-Cookie`, `X-CSRF-Token` and all request methods, preserves `Cache-Control: no-store`, and sustains the configured agent timeout. Keep third-party origins outside the authenticated API's CORS policy. [Vercel rewrites](https://vercel.com/docs/rewrites)

Use `APP_ENV=production` and `COOKIE_SECURE=true` on Render. Store the Neon Psycopg URL and Gemini key in the backend environment. Do not add either value to the Vercel build environment. Use a least-privilege PostgreSQL application role and the database provider's TLS connection settings. Apply `alembic upgrade head` as a release step before switching traffic. Use `/api/health` to check database connectivity. Keep proxy headers disabled unless the deployment can identify and trust the actual forwarding proxy. Verify client-IP rate limiting through the deployed route before scaling. [Render FastAPI deployment](https://render.com/docs/deploy-fastapi) · [Neon connection settings](https://neon.com/docs/connect/connect-from-any-app)

No hosting accounts, billing changes, or deployments are part of this branch.

Use `frontend` as the Vercel project root and `dist` as the build output. Build with `npm ci` followed by `npm run build`. Keep the proxy target in the deployment configuration for that environment. For a Render service rooted at `backend`, install from `requirements.txt` and use this start command.

```bash
uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --no-proxy-headers
```

The Neon database URL should use the `postgresql+psycopg` dialect and a provider-recommended TLS configuration. The Vercel proxy and Render runtime still need an environment-specific smoke test before serving real accounts.
