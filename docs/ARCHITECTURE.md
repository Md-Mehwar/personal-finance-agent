# Architecture

```mermaid
flowchart LR
    UI[React dashboard and sign-in] -->|Same-origin HTTP| Proxy[Vite proxy]
    Proxy --> API[FastAPI routes]
    API --> Auth[Session and CSRF checks]
    Auth --> DB[(PostgreSQL)]
    API --> Data[Expense queries and monthly aggregation]
    Data --> DB
    API --> Provider[Category and spending intents]
    Provider --> Mock[Deterministic mock]
    Provider --> OpenAI[Optional OpenAI Responses API]
    Alembic --> DB
```

The frontend keeps session and chat state in memory. Its API client obtains a CSRF token and timezone on startup and calls `/api/auth/me` to restore the account. `Dashboard` loads monthly aggregates and recent expenses concurrently. A completed request only updates the active view. Recharts renders the server-calculated category amounts, and `Intl.NumberFormat` applies Indian currency formatting. Logging out unmounts the private dashboard and chat state.

The backend separates routes, Pydantic schemas, SQLAlchemy models, shared services, and AI providers. `users` owns many `sessions` and `expenses` through foreign keys. An expense's `(user_id, idempotency_key)` identifies a unique write. The initial Alembic migration creates the tables. The second revision drops the redundant email index and preserves the email uniqueness constraint and existing rows.

## Authentication and expense creation

```mermaid
sequenceDiagram
    actor User
    participant UI as Browser
    participant API as FastAPI
    participant DB as PostgreSQL
    UI->>API: GET auth/csrf
    API-->>UI: CSRF cookie, header value in body, timezone
    User->>UI: Submit registration or login
    UI->>API: Credentials and CSRF header
    API->>DB: Verify credentials or insert account, rotate session
    API-->>UI: HttpOnly session cookie and rotated CSRF token
    User->>UI: Save an expense
    UI->>API: Expense, session cookie, CSRF header, idempotency key
    API->>DB: Resolve account, then insert or replay matching expense
    API-->>UI: Saved expense in paise
    UI->>API: Refresh monthly summary and recent expenses
```

Auth uses Argon2id password hashes and random session tokens. Only session token hashes are persisted, and server-side expiry is seven days. Session cookies are HttpOnly and SameSite Strict. The API requires secure cookies in production mode. The CSRF cookie and header must match, and the token hash must match the authenticated session. Signing in replaces the prior session presented by that browser. Logging out revokes the active session.

Pydantic validates the description, decimal amount, ISO date and supported category. The server checks the date against the configured timezone, converts the amount to integer paise, and takes the owner from the resolved session. Safety on retry comes from the unique index and a request hash. After a concurrent insert conflicts, the API rolls back, reloads that account's expense for the request key, and returns the saved row if the payload matches.

## Category suggestion and spending assistant

A suggestion sends the description to the selected provider. The backend validates its structured category against the same list used to validate expense creation. The user can accept the suggestion or choose any supported category before submitting the form.

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI chat route
    participant Provider as Intent provider
    participant Service as Monthly spending service
    participant DB as PostgreSQL
    User->>API: Question with session and CSRF token
    API->>DB: Resolve authenticated account
    API->>Provider: Question and optional clarification
    Provider-->>API: Validated tool arguments or clarification intent
    alt Needs clarification
        API-->>User: Ask a focused follow-up
    else Valid monthly question
        API->>Service: Use the server-resolved account and month
        Service->>DB: Aggregate filtered amounts and counts by category
        DB-->>Service: Grouped integer amounts and counts
        Service-->>API: Reconciled monthly result
        API-->>User: Deterministically formatted answer with month
    end
```

Both the stats route and the assistant use `get_monthly_spending`. One grouped SQL query reads counts and amounts for the authenticated account and a calendar month's inclusive bounds, so returned totals reconcile with the category amounts even during another write. Chat resolves common relative dates in `APP_TIMEZONE` before asking the provider to interpret the question. The OpenAI provider can request `get_monthly_spending` with a month, view, and optional category. The API validates the tool name, arguments, and explicit month and formats the answer using the database result. Expense descriptions, account identifiers, and aggregate results stay out of the chat provider request.

## Account isolation and security

- All expense and summary queries filter on the server-resolved user ID. API schemas reject extra fields, including attempted owner overrides.
- SQLAlchemy sends values as parameters. React renders descriptions and assistant messages as text. Validation responses omit supplied field values, and API responses carry `Cache-Control: no-store`.
- The Vite proxy uses same-origin requests. API credentialed CORS is unnecessary for this architecture. Authentication limits apply by client IP and AI limits by account in a single worker.
- The backend reads secrets from its environment. It hides SQL parameter values and returns sanitized database and provider errors. Error handling leaves the rest of the app operational when the provider fails.
