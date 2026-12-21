# V2 test case matrix

All test accounts, transactions, and reports used synthetic fixtures. PostgreSQL integration tests created isolated schemas, and the Chrome PostgreSQL run used a dedicated database. The migration fixture seeded V1 accounts, sessions, and expenses before upgrading.

| Verification | V1 baseline | V2 result |
| --- | --- | --- |
| Pytest on SQLite | 33 passed | 56 passed, 1 PostgreSQL-only concurrency test skipped |
| Pytest on PostgreSQL | 33 passed | 57 passed, including concurrent recurring confirmation |
| Chrome on SQLite | 2 passed | 3 passed |
| Chrome on PostgreSQL | Not part of this baseline rerun | 3 passed |
| Production frontend build | Passed | Passed |
| Seeded migration and schema parity | V1 schema applied in browser startup | Passed on SQLite and PostgreSQL |

| Area | Scenario | Verified result |
| --- | --- | --- |
| V1 authentication | Register, normalize email, log in, restore and expire sessions, and log out | Existing authentication and CSRF behavior held on both databases. |
| V1 AI | Suggest a category, override it, and ask a spending question | The mock provider still classified the description and returned the same totals as the dashboard. |
| Themes and navigation | Default Dark, select Light, refresh, choose System, and use mobile navigation | Theme preference persisted and followed the emulated system theme. The mobile drawer closed on navigation and the page stayed within the viewport. |
| Income | Create, retry, filter, edit, delete, and submit an unsupported category | Paise were exact, matching create retries returned the same ID, invalid categories received 422, and cross-account IDs received 404. |
| Unified transactions | Filter descriptions, amounts and category, paginate, sort, edit or delete expenses | Results were account-scoped, literal search characters remained literal, and dashboard spending updated. |
| Budgets | Save separate overall and category budgets, cross 80% and 100%, delete an expense | Status boundaries used integer comparisons. Usage followed the saved ledger and duplicate budgets returned 409. |
| Analytics | Year and custom range queries, daily averages, reporting totals, zero income and matched prior months | Totals and category splits reconciled, invalid ranges were rejected, and zero denominators produced unavailable percentages. |
| Savings goals | Seed, add, edit, delete, and replay contributions, mark a goal completed | Saved, remaining, and completion figures updated without creating expenses. Foreign contribution IDs were rejected. |
| Recurring payments | Pause, resume, confirm an overdue payment, retry and run concurrent confirmations | Leap-year and anchor-date rules held. Concurrent PostgreSQL confirmations returned one receipt and one transaction. |
| Notifications | Compare budget milestones and goal and recurring alerts, mark one or all as read | Events were deduplicated and the unread count reflected read state. Another account could not mark an event as read. |
| CSV | Preview, reject invalid headers and rows, confirm, retry, export selected records | Preview created no transactions, retries did not duplicate rows, malformed and oversized files were rejected, and exports guarded formula-leading text. |
| PDF | Generate monthly, yearly, and custom statements | The extracted rupee amounts matched the ledger and excluded another account’s expenses. Signed-out downloads were denied. |
| Account settings | Change display name, choose the previous month and reload, try the wrong password, then change it | The selected dashboard month persisted. The active session still worked and the other session was revoked. The old password was rejected. |
| V1 migration | Seed an old schema, upgrade, and compare metadata | Existing account email, session ownership, and expense amount remained intact. Alembic reported schema parity. |

## Verification commands

Run Pytest from `backend/` using `.venv/bin/pytest`. To run the same tests on dedicated PostgreSQL, point `PFA_TEST_POSTGRES_URL` at the test database first. The concurrency case intentionally skips on SQLite.

Run Playwright from `frontend/` using `npm run e2e`. Its three cases cover the existing end-to-end expense flow, the mobile layout, and the full V2 workflow. Use `PLAYWRIGHT_CHANNEL=chrome` for installed Chrome and `PFA_E2E_DATABASE_URL` for the dedicated PostgreSQL run. Run `npm run build` for the production build.

## V3 financial assistant

| Area | Exercised behavior |
| --- | --- |
| Mock tool orchestration | Sequential execution, disallowed tools, malformed arguments, repeated-call detection, bounded iterations and quota enforcement |
| Gemini SDK interception | Tool selection from prior results, preservation of function-call signatures, rejection of malformed responses, timeouts with bounded retry, rejected credentials and quota failure |
| Privacy and isolation | Opt-in before Gemini use, CSRF on writes, account-scoped conversations and decisions, record aliases and omission of retrieved private descriptions |
| Approvals | Exact two-expense proposal, rejection with no records, expiration, explicit deletion confirmation, stale target detection, partial edits, rollback after a later action fails, and idempotent replay |
| Concurrent approval | A PostgreSQL-only test submits two approvals and verifies one result and one expense |
| Analytics | Deterministic forecast values, savings capacity and one-time income assumptions, and authenticated PDF output |
| Conversation lifecycle | Save, contextual follow-up, rename, delete, cancel before acquisition, and visible activity |
| Browser | Create and reopen conversations, inspect actual tool activity, reject or approve, verify updated dashboard, download reports, recover from errors, cancel a request and use desktop, mobile and light and dark themes |
| Migration | Seed V1 and V2.1 databases, upgrade to `0006`, verify existing rows and run `alembic check`. The isolated PostgreSQL and SQLite runs exercise the same migrations. |

### Live Gemini

Live verification used disposable SQLite and synthetic accounts. The initial declaration was rejected because its structured-output grammar was too complex. The narrower wire declaration enabled successful live checks while Pydantic retained full action validation. Across the synthetic runs Gemini selected multiple tools for spending review, resolved a follow-up from conversation context, prepared a two-expense proposal, and left the ledger intact after rejection. An approved batch saved exactly two expenses and a replay returned the same result. A savings plan used calculated historical data. The combined salary and budget workflow selected the trend and planning tools, produced a batch and verified the resulting income and budget. Transient provider unavailability occurred and a bounded retry recovered in the final combined workflow.

### Regression totals

| Check | Result |
| --- | --- |
| V2.1 baseline, SQLite | 87 passed and one PostgreSQL-only test skipped |
| V3 Pytest, SQLite | 110 passed and two PostgreSQL-only tests skipped |
| V3 Pytest, PostgreSQL | 112 passed |
| Chrome test suite, SQLite | 6 passed |
| Chrome test suite, PostgreSQL | 6 passed |
| Frontend production build | Passed |
| Alembic schema checks | Passed on SQLite and PostgreSQL after seeded upgrades |

The browser suite uses separate synthetic login fixtures for the V3 screens so the legacy registration cases exercise the production rate limit. Run the [opt-in live script](../backend/tests/live_agent_smoke.py) separately from local regressions. Its three scenario groups can be run individually when Gemini is intermittently unavailable.
