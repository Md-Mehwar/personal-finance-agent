# Personal Finance Agent

Personal Finance Agent helps people record everyday expenses in Indian rupees and understand what they spent without sorting through individual receipts. It provides a private account, a monthly dashboard, and an assistant that answers with figures calculated from saved transactions.

## Features

- Register, sign in, restore a session across page refreshes, and sign out.
- Save expenses with a date, description, amount, and one of ten categories. Review or override a category suggestion before saving.
- View monthly totals, expense counts, category breakdowns, and recent transactions.
- Ask **Ask My Spending** about a monthly total, expense count, category, or breakdown. Reply when it asks for a specific month.

React and TypeScript render the interface with Vite, Tailwind CSS, and Recharts. FastAPI validates requests with Pydantic and accesses PostgreSQL through SQLAlchemy and Psycopg. Alembic manages the schema. The browser calls one same-origin API through the Vite proxy, and the API resolves the signed-in user before accessing any expense or spending summary.

| Table | Data and constraints |
| --- | --- |
| `users` | UUID, name, normalized unique email, Argon2id password hash, creation timestamp |
| `sessions` | UUID, user foreign key, unique token hash, CSRF token hash, creation and expiration timestamps |
| `expenses` | UUID, user foreign key, description, integer paise, expense date, category, creation timestamp, per-user idempotency key and request hash |

## Prerequisites

- Python 3.13 was used for verification. Use its `venv` module to isolate dependencies.
- Node.js 20.19+ on the Node 20 line, or Node.js 22.12+. Use the npm bundled with Node.
- PostgreSQL 17 was used for verification. Use a local installation, with `psql` and `pg_isready` on your PATH. For the macOS installer, those tools may be under `/Library/PostgreSQL/17/bin`.

## Local setup

From the repository root, create the virtual environment, install dependencies, and copy the example settings.

```bash
python3.13 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
cp -n .env.example backend/.env
```

Start your PostgreSQL installation and verify it is listening. Open `psql` with your installation's admin role. The example below uses `postgres` as the admin role. A Homebrew cluster may use your macOS username instead.

```bash
pg_isready -h 127.0.0.1 -p 5432
psql -h 127.0.0.1 -U postgres -d postgres
```

Run these once in `psql`. The `\password` command prompts for the new password.

```sql
CREATE ROLE finance LOGIN;
\password finance
CREATE DATABASE personal_finance OWNER finance;
\q
```

Edit `backend/.env` and replace `replace-me` in `DATABASE_URL` with the app role password. URL-encode password characters such as `@`, `/`, and `#` in the connection URL. For optional SQLite development, use `DATABASE_URL=sqlite:///./finance.db`.

From the repository root, start the backend in one terminal.

```bash
cd backend
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

From the repository root, start the frontend in another terminal.

```bash
cd frontend
npm run dev
```

- Application at [http://127.0.0.1:5173](http://127.0.0.1:5173/).
- Swagger UI at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
- Database-backed health check at [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health).

The backend reads `backend/.env` when started from `backend/`. `APP_TIMEZONE` controls the default month, future-date validation, and relative dates in chat. On local HTTP, keep `COOKIE_SECURE=false`. Set `APP_ENV=production` and `COOKIE_SECURE=true` when serving over HTTPS. For deployment, serve the built frontend and route `/api` to FastAPI under the same site.

## API

| Method and path | Behavior |
| --- | --- |
| `GET /api/health` | Check the database connection |
| `GET /api/auth/csrf` | Get a CSRF token and the application timezone |
| `POST /api/auth/register` | Create an account and session |
| `POST /api/auth/login` | Verify credentials and issue a fresh session |
| `POST /api/auth/logout` | Revoke the current session |
| `GET /api/auth/me` | Return the signed-in account |
| `POST /api/expenses` | Save an expense. Send `Idempotency-Key` and the rupee amount as a decimal string |
| `GET /api/expenses` | List the signed-in account's recent expenses |
| `POST /api/expenses/suggest-category` | Suggest a supported category for a description |
| `GET /api/stats/monthly?month=YYYY-MM` | Return monthly expenditure, count, and category totals in paise |
| `POST /api/chat` | Answer a spending question or request clarification. Send `message` and optional `context` |

For a direct API or Swagger session, start with `GET /api/auth/csrf`. Send the returned token as `X-CSRF-Token` on POST requests and keep cookies enabled. Sign-in and registration rotate the token. Read the replacement from the response header or fetch it again. Application errors use an `error` object with `code` and `message`, plus validation issues where applicable.

## AI configuration

The mock provider is the default. To enable OpenAI, set `AI_PROVIDER=openai`, `OPENAI_API_KEY` to your project's key, and `OPENAI_MODEL` to a model your project can access that supports Structured Outputs and function calling in the Responses API. Restart FastAPI after editing the settings. The key is used only by the backend. [OpenAI quickstart](https://developers.openai.com/api/docs/quickstart)

OpenAI receives the description during a category suggestion, or the question and any clarification during a chat request. The chat tool is read-only and takes a month, a view, and a category when required. The backend validates its arguments and formats answers from the signed-in user's totals. It keeps expense records and tool results local. Upstream failures leave manual entry and the dashboard available. [Function calling](https://developers.openai.com/api/docs/guides/function-calling) · [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

## Verification commands

From the repository root, run Pytest. To check schema parity, first apply the migrations to the database configured in `backend/.env`.

```bash
cd backend
.venv/bin/pytest
.venv/bin/alembic check
```

From the repository root, install Chromium and run the browser tests and production build.

```bash
cd frontend
npx playwright install chromium
npm run e2e
npm run build
```

`PLAYWRIGHT_CHANNEL=chrome npm run e2e` uses local Chrome. Browser tests boot the API and Vite on ports 8011 and 4179. Use a separate checkout if you have a Vite server running for this checkout. The browser tests apply the migrations to a temporary SQLite database by default. To verify PostgreSQL, use a dedicated test database and export `PFA_E2E_DATABASE_URL` for Playwright. Set `PFA_TEST_POSTGRES_URL` when running Pytest to run its API tests using fresh PostgreSQL schemas. Keep both settings pointed at test databases.

See the [architecture](docs/ARCHITECTURE.md), [test case matrix](docs/TEST_CASE_MATRIX.md), [bug log](docs/BUG_LOG.md), and [browser walkthrough](docs/WALKTHROUGH.md).

The walkthrough screenshots show synthetic test accounts and transactions. Keep real credentials in your ignored `backend/.env` and keep local databases out of the repository.

## Known limitations and AI tooling disclosure

- The assistant handles one calendar month per question. The mock uses keyword and month rules. Bare month names refer to the most recent occurrence, and an otherwise clear question with no date defaults to the current month.
- Rate limiting is in memory and scoped to a single API process. The dashboard shows a recent subset of the account's transactions.
- OpenAI was exercised through a mocked HTTP transport. Live API operation requires a configured key and model and remains unverified.
- The Technical Assignment PDF was unavailable. The supplied master prompt defined the acceptance criteria.
- OpenAI Codex assisted with implementation, test authoring and execution, and documentation. The application uses the OpenAI SDK only in its optional live provider.
