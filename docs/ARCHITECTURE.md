# Personal Finance Agent architecture

## Ledger and dashboard

```mermaid
flowchart LR
    Browser[React Router, themes, charts and forms] -->|Same origin, session cookie and CSRF| API[FastAPI routers]
    API --> Auth[Argon2id and account verification]
    API --> Services[Ledger, analytics, planning, notifications and transfers]
    Auth --> Store[(PostgreSQL or SQLite)]
    Services --> Store
    Services --> PDF[ReportLab PDF output]
    API --> AI[Mock, Gemini or OpenAI for expense assistance]
    AI --> Services
    Alembic --> Store
```

The SPA uses React Router for overview, ledger, income, budget, analytics, savings, recurring, reports, existing AI chat, and settings routes. FastAPI authorizes requests from the HttpOnly session. React applies the selected theme via CSS custom properties, which cover form controls and chart styles. The same-origin theme script applies the saved browser preference before first paint. The theme selection is independent of the stored account preference for the initial dashboard month.

## Database

| Table | Purpose and key constraints |
| --- | --- |
| `users`, `sessions` | Existing account and session data. Emails are unique and session tokens are hashed. |
| `expenses`, `incomes` | Independent ledgers keyed by account. Integer paise, dates, categories, unique per-account write keys, and account/date indexes. V1 expense rows keep their original IDs. |
| `budgets` | One amount for each account, month, and scope. Overall is a reserved scope stored separately from expense categories. |
| `savings_goals`, `savings_contributions` | A target and an initial allocation with separate contribution history. Contributions reference a goal and its account. |
| `recurring_schedules`, `recurring_occurrences` | Frequency and next due date, plus a unique schedule/date receipt for each confirmation. The ledger transaction survives schedule deletion. |
| `notifications` | Account-scoped event key, destination, message, and read timestamp. An event key can appear once per account. |
| `user_preferences` | One per account, storing default dashboard month and notification switches. |
| `import_batches` | Per-account file hash and confirmation counts. No CSV contents are persisted in the import receipt. |

Revisions `0003`, `0004`, and `0005` add the V2 tables. Revision `0003` adds a nullable update timestamp and account/date index to the existing expense table. A seeded V1 migration test verifies that the original account, session, and expense values are retained and that the schema matches SQLAlchemy metadata.

## Financial data flow

The unified ledger projects expense and income rows through an account-filtered SQL union. Filters, order, and pagination execute in the database. The finance service groups rows by date, category, and type. It derives net savings, savings rate, averages, historical trends, and displayed figures once on the backend. All aggregate monetary amounts remain integer paise. Percentages use decimal arithmetic rounded to two places. A zero denominator yields an unavailable comparison or savings rate.

Budget usage is derived from expenses when requested. Comparison and report charts consume these backend results. Current-month comparisons use matching elapsed days. Category spend and the overall budget describe different scopes. Goal contribution totals are calculated separately from income and expense totals, and suggested monthly allocations are rounded up to the next paise. Past-due unfinished goals have no suggested amount.

## Write flows

```mermaid
sequenceDiagram
    actor User
    participant Browser
    participant API
    participant DB
    User->>Browser: Confirm a due recurring occurrence
    Browser->>API: Schedule ID, due date, and CSRF token
    API->>DB: Resolve account and read prior confirmation
    alt Confirmation exists
        DB-->>API: Original occurrence receipt
    else Due date is still current
        API->>DB: Compare and advance schedule, write ledger row and receipt
        DB-->>API: Commit all changes together
    end
    API-->>Browser: Confirmation receipt
```

Weekly recurrence uses seven-day intervals. Monthly, quarterly, and yearly recurrence calculates dates from the original anchor, preserving intent across short months and leap years. The scheduler exposes the oldest unconfirmed occurrence and advances only on confirmation. It uses an atomic conditional update and a database uniqueness constraint.

CSV preview validates the header and rows, checks duplicates, and records a receipt for the file hash. Confirmation compares the uploaded bytes to the receipt, validates again, and serializes imports for the same account before inserting all accepted rows in one transaction. A successful retry returns the same result. Exports protect formula-like text. Local and Render exports stream account-filtered rows. Vercel bounds the UTF-8 output before returning the download. PDF reports use the same aggregate service and render data in memory.

The notification center materializes in-app events when it is read. Keys distinguish budget scope and threshold, recurring occurrence and due status, and goal milestones. Unique constraints and conflict handling prevent duplicates, including concurrent refreshes. Read actions run under account ownership and CSRF validation.

## Access and privacy

All V2 queries and mutations get the authenticated account from the server. Record IDs are checked within that account and unknown or differently owned resources return 404. Mutations use CSRF tokens and server-side validation. Sessions are HttpOnly and SameSite Strict. Password changes require the current password, update the Argon2id hash, and revoke all other sessions. Sign-in serializes session issuance with password changes. Ordinary API write bodies and CSV files are separately bounded.

The V1 AI provider continues to handle expense categorization and interpretation of spending questions. The server owns its account-scoped SQL query and answer formatting. Deterministic V2 calculations do not call the provider.

## V3 assistant architecture

```mermaid
flowchart LR
    Browser[React financial assistant] -->|HTTPS, session and CSRF| API[FastAPI]
    API --> Agent[Bounded tool orchestration]
    Agent -->|Typed requests, reduced results| Gemini[Google Gemini]
    Gemini -->|Requested calls| Agent
    Agent --> Tools[Allowlisted financial tools]
    Tools --> Services[Deterministic finance services]
    Agent --> Memory[Conversations, run leases and quotas]
    Agent --> Draft[Stored approval proposal]
    Browser -->|Explicit decision| API
    API --> Approval[Atomic approval executor]
    Draft --> Approval
    Approval --> Services
    Services --> Database[(PostgreSQL)]
    Memory --> Database
    Draft --> Database
    Services --> PDF[Authenticated PDF endpoint]
```

Revision `0006` adds `agent_conversations` with account ownership and a run lease, `agent_messages` with message text and bounded structured results, `agent_approvals` with a conversation/account foreign key and exact action snapshots, `agent_preferences` with consent and planning controls, and `agent_usage` with daily provider call and token counts. The V2 finance tables and their account ownership remain in place.

V4.1 routes the browser directly to a single FastAPI function at the canonical Vercel origin. The function validates the host, HTTPS, edge-provided client address and request origin. A small pool reuses warm connections to Neon. The separate migration command uses a direct connection. [Vercel deployment](VERCEL.md)

The V4 fallback uses a Vercel proxy and a fixed HTTPS backend origin. The proxy forwards only selected session, CSRF and request headers. Render authenticates the proxy separately from the user. Production browser writes require the exact frontend origin and the session-bound CSRF token. Sessions survive process restarts because PostgreSQL stores their hashes and expiry.

Revision `0007` adds external consent, persistent authentication counters and time-limited AI execution leases. Revision `0008` adds the per-account sample ledger marker. Sample creation claims the marker and inserts records in one transaction. Account deletion checks the password and removes the account and its data through foreign-key cascades. [Production routing and recovery](DEPLOYMENT.md)

A request can run sequential or grouped Gemini tool calls. Tool updates are visible in the browser. The model prepares proposals only. Approval execution runs under an outer database transaction with savepoints around the existing finance write handlers. Record fingerprints, a pending-to-executing compare-and-set and verified results protect retries and concurrent decisions. [V3 tool inventory, API and privacy design](V3_AGENT.md)
