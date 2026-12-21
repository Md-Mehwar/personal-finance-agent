# Bug log

## Email uniqueness index differed from the model

| Field | Record |
| --- | --- |
| Reproduction | Apply the initial migration and run `alembic check`. |
| Expected | The migrated schema and SQLAlchemy metadata agree. |
| Actual | Alembic reported `ix_users_email` changing from non-unique to unique. |
| Root cause | The first migration created a unique constraint plus a redundant non-unique index. The model declared a unique index. |
| Fix | Keep the existing unique constraint. A follow-up migration removes the redundant index and the model now declares the constraint. |
| Verification | `alembic check` passed on both SQLite and PostgreSQL. Duplicate registration still returned `409`. |

## Validation test matched ordinary error wording

| Field | Record |
| --- | --- |
| Reproduction | Run the original `test_expense_future_date_and_extra_payload_are_rejected`. |
| Expected | Owner tampering returns `422` without echoing the supplied value or including an `input` field. |
| Actual | The test failed when it matched the word “input” inside the validation message. The private value was already omitted. |
| Root cause | The assertion searched the entire serialized response for a substring instead of checking the response fields. |
| Fix | Check the rejected value and each validation issue's keys. |
| Verification | The corrected API test passed on both databases. |

## Donut chart could be captured before its slices appeared

| Field | Record |
| --- | --- |
| Reproduction | Reload a populated dashboard and capture it as soon as the total and categories appear. |
| Expected | The screenshot shows the category distribution and its legend. |
| Actual | The first screenshot showed the center total and legend with a blank ring. |
| Root cause | Recharts animates the pie's geometry in JavaScript. Disabling CSS animations for the screenshot did not finish that animation. |
| Fix | Render the pie without the entrance animation and assert that all three slice paths exist before capture. |
| Verification | The final Chrome run passed the chart assertion and produced the rendered [dashboard screenshot](screenshots/04-dashboard.png). |

## Local browser test timed out on cold startup and a later logout step

| Field | Record |
| --- | --- |
| Reproduction | Start the first Playwright run against an empty PostgreSQL test database, then run the full scenario with screenshot capture. |
| Expected | The API and Vite become healthy and Chrome completes logout after testing the second account. |
| Actual | The cold run reached the default server readiness timeout. A later run reached the final logout step after the test budget expired. |
| Root cause | The first server run included migration and cold startup. Browser capture and a second browser context consumed time in the longer workflow. |
| Fix | Expose server startup logs, allow more time for the full workflow, set separate action timeouts, and focus the first page before its final logout. |
| Verification | The final desktop and mobile tests passed against PostgreSQL. |

## V2 verification

| Issue | Reproduction and observed result | Fix and verification |
| --- | --- | --- |
| Existing Chrome assertions matched two tables | Saving an expense on the V2 overview displayed the same record in Recent transactions and Largest expenses. The V1 locator was ambiguous. | Scoped the existing assertions to Recent transactions and navigated to the dedicated assistant route. The V1 desktop and mobile workflows passed. |
| CSV template could not stream | Downloading the template passed string dates to an encoder that calls `isoformat()`. Streaming raised an attribute error. | The fixture rows now pass date objects. The template and exported ledger rows use the same encoder, and the template test passed. |
| Selected-month CSV export returned 422 | FastAPI handled the strict filter model separately from the month parameter, so the filter rejected the supplied month. | Moved the month parameter into the export query schema. Tests verified selected-month and type filters and CSV content in Swagger. |
| Reports pulled chart dependencies into the startup bundle | The production build reported an 807 kB entry chunk and an ineffective dynamic import after Reports imported its period picker from Analytics. | Moved the picker to a shared component. Vite split the charts again and the production build completed without that warning. |

## V3 issues found during verification

| Reproduction | Root cause | Fix and verification |
| --- | --- | --- |
| Live Gemini rejected the original action declaration with `INVALID_ARGUMENT`. | A nested discriminated union with numeric, regular-expression and array constraints exceeded Gemini's grammar complexity limit. | Send a compact wire schema, and validate it against the full typed union in the backend. Live analysis and approval requests reached the tools afterward. |
| A partial expense update showed the right preview but failed during execution. | The existing expense input expects an ISO date string, and the executor supplied a Python date. | Serialize the resolved payload using Pydantic JSON mode before revalidation. A regression verifies the changed amount and untouched fields. |
| A formerly passing Playwright registration hit HTTP 429 when all browser scenarios shared one server. | New synthetic registrations and the legacy suite used the same loopback IP. | Seed dedicated, disposable login fixtures for the agent tests and retain the existing live-registration tests and production rate limit. The complete browser suite passed on SQLite after this fix. |
| Gemini intermittently returned HTTP 503 during synthetic runs. | The upstream service reported it was unavailable. | Retry only transient errors with a short bounded backoff. Track failed runs when the provider still cannot complete the request. A later live run completed the combined workflow after a transient 503. |
