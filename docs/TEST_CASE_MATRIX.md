# Test case matrix

Verification ran on 16 December 2026 with Python 3.13, Node 24.14.0, PostgreSQL 17.11, and Chrome controlled by Playwright. The browser used an isolated PostgreSQL database. Pytest used in-memory SQLite and separate PostgreSQL schemas. The accounts and transactions were synthetic.

| ID | Use case | Scenario and inputs | Expected result | Actual result | Status |
| --- | --- | --- | --- | --- | --- |
| TC-01 | UC-01 | Register, sign out, sign back in, reload, sign out again | Session restores on refresh and logout revokes access | Chrome restored the signed-in account and returned to sign-in after logout and reload | Pass |
| TC-02 | UC-01 | Re-register the same email with different capitalization | One account and `409` | Normalized email resolved to the existing account and returned `409` | Pass |
| TC-03 | UC-01 | Sign in with a wrong password, then restore an expired session | `401` in both cases | Both returned `401`; expired session reported `session_expired` | Pass |
| TC-04 | UC-01 | Sign in again, submit the old CSRF token and then the old session cookie | Fresh token works, old token gives `403`, old session gives `401` | Rotated token authenticated chat; both old values were rejected | Pass |
| TC-05 | UC-02 | Save ₹125.50 and reload; check persisted total after API restart | `12550` paise in storage and ₹125.50 in the transaction table | API stored `12550`; Chrome showed ₹125.50 after reload; PostgreSQL retained earlier test accounts' totals after API restart | Pass |
| TC-06 | UC-02 | Submit blank description, zero or negative amounts, three decimals, unsupported category, malformed or future dates | `422` on invalid inputs | API returned `422`; valid leap date `2024-02-29` was accepted | Pass |
| TC-07 | UC-02 | Replay the same request and key, then change the amount or description with that same key | Same record on replay; `409` on conflicting payload | API returned the same ID, rejected the change, and retained one row | Pass |
| TC-08 | UC-02 | Add ₹0.01 on a 390 px viewport | Save succeeds, date is available, and the page fits the viewport | Chrome showed ₹0.01 and the Date column without document overflow | Pass |
| TC-09 | UC-03 | Suggest a category for `Lunch at restaurant`, accept it, override it with Groceries, and save | Food and Dining suggested, Groceries stored | Browser showed the suggestion and saved the manually selected Groceries category | Pass |
| TC-10 | UC-03 | Exercise the five example descriptions and an unsupported model category | Expected supported categories; `503` for invalid model output | All five matched; unsupported output was rejected | Pass |
| TC-11 | UC-03 | Remove live credentials; simulate upstream `401`, `429`, timeout and network error | Helpful AI error; manual entry still available | Missing configuration returned `503` and manual save worked. Mock HTTP tests verified upstream error handling | Pass |
| TC-12 | UC-04 | Add ₹125.50, ₹240.00, and ₹399.00, then select another month | ₹764.50 and count 3 with matching categories; empty month shows zero | Chrome rendered three chart slices and showed ₹0.00 for January 2000. API category amounts reconciled exactly | Pass |
| TC-13 | UC-04 | Verify leap February, December rollover, adjacent months, and invalid year zero | Correct month bounds and `422` for invalid query | Unit and API outcomes matched, including no December amount in November totals | Pass |
| TC-14 | UC-05 | Ask for the total, food spending, top category, and count | Figures match backend aggregates and name the month | Chrome and API answers matched the selected month and stored figures | Pass |
| TC-15 | UC-05 | Ask about last year, then reply with a month. Resolve `last month` across New Year in Asia/Kolkata | Ask which month, answer the follow-up, resolve December from January | Browser and API accepted the clarification. A fixed-clock unit test resolved December 2026 correctly | Pass |
| TC-16 | UC-05 | Simulate the live adapter with the wrong tool, another account field, invalid category, and a changed explicit month | Backend rejects all invalid tool requests | Mock HTTP tests verified argument validation using the real OpenAI SDK | Pass |
| TC-17 | UC-06 | Register two users, each with distinct expense records; compare lists, category totals, and chat | Each account sees its own rows and figures | Browser and API tests showed different totals and separate categories and answers | Pass |
| TC-18 | UC-06 | Call a private route signed out, send a missing CSRF token, or inject a `user_id` field | `401`, `403`, and `422`, respectively | All three attempts were denied and no account records were returned | Pass |
| TC-19 | UC-03, UC-05 | Run real OpenAI category and spending requests with a configured model and account | Live Responses API requests succeed | Mock transport tested. No authorized key or model was provided for a live run | Not run |

The final Pytest run passed 33 tests on SQLite and 33 on PostgreSQL. Playwright passed both Chrome tests against PostgreSQL. Alembic reached `0002_remove_email_index` and reported schema parity on SQLite and PostgreSQL. The TypeScript and Vite production build succeeded.
