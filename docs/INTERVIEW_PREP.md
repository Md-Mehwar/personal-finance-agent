# Personal Finance Agent V3 interview preparation

## 30-second introduction

I built a personal finance dashboard that tracks income, expenses, budgets, goals and recurring payments. V3 adds a Gemini assistant that can examine several parts of the ledger in one conversation, explain the results and prepare changes for review. The backend computes the figures, checks account ownership and executes approved changes atomically.

## Two-minute explanation

The app has a React and TypeScript frontend, a FastAPI backend, and PostgreSQL. A signed-in user can ask an ordinary question like “Compare my spending across the last three months and prepare a report.” Gemini selects from a set of typed backend tools. It might retrieve spending by month, use those results to investigate a category, and then prepare a PDF download. The app runs each tool, returns a small structured result, and lets Gemini decide what to do next. The final response includes numbers from our own calculation services and the activity recorded on the server.

Financial writes use a different path. If the user asks to record two expenses and check the budget, the assistant can stage both expenses and show the exact amounts, dates and categories. A person approves or rejects the whole batch. FastAPI checks the account, the stored proposal and any affected rows again. Either both expenses are verified and committed or the changes roll back together.

Conversation history, approvals and daily AI quota counters are stored in the database. The model gets recent redacted context and the minimum tool data needed. The agent has explicit call, iteration and time limits. The mock planner makes tests deterministic, and synthetic live checks exercise the configured Gemini API separately.

## Architecture and security questions

| Question | Short answer |
| --- | --- |
| 1. Why does this qualify as an agent? | It chooses tools at runtime and can use a returned result to select the next tool before responding. |
| 2. How does Gemini function calling work? | The API receives tool declarations and returns a name plus arguments. Python validates and executes approved calls from the registry. |
| 3. How does sequential execution work? | The driver appends the model call and backend observation to the turn, then requests another model step. |
| 4. What does a tool result contain? | A structured object with account-scoped, deterministic figures or a bounded set of record fields. The browser can show more local fields than the provider needs. |
| 5. Why keep the numeric calculations in Python and SQL? | The same ledger drives the dashboard, reports and assistant. This makes totals consistent and testable. |
| 6. How is money represented? | Ledger rows store integer paise. Calculations that require division use explicit rounding. |
| 7. How do monthly comparisons work? | The analytics service compares recorded periods and can use matching elapsed days for the current month. |
| 8. How do forecasts work? | The service uses recorded daily pace for month-end and completed calendar-month averages for future periods. |
| 9. How do you flag an unusual expense? | In a bounded sample, a value above twice its category median is flagged when that category has at least three entries. |
| 10. What if the ledger is incomplete? | Return the observed data and label unavailable estimates or assumptions in the result. |
| 11. How does the budget planner use one-time income? | It shows a separate hypothetical monthly scenario and bases recurring limits on recorded historical cash flow. |
| 12. How are savings contributions counted? | They update progress separately from expenses and net savings. |
| 13. What authorizes the account? | The backend resolves the user from the session cookie and applies that user's ID to every query. |
| 14. Can an account ID be supplied by the model? | Tool schemas omit user IDs. Existing records are referenced with short, turn-scoped aliases. |
| 15. How is a new mutation proposed? | The tool validates actions and stores exact changes with an expiry, target fingerprints and a human-readable preview. |
| 16. How do approvals prevent duplicates? | A pending proposal is claimed by a conditional database update. Subsequent attempts return the stored decision and result. |
| 17. What happens if a record changes before approval? | A fresh row is locked and fingerprinted. A stale approval fails and the entire batch rolls back. |
| 18. How are multi-action writes atomic? | The approval executor keeps existing write handlers inside a shared transaction and savepoints, then verifies results before committing. |
| 19. How is deletion confirmed? | The user reviews the affected row and explicitly confirms deletions in addition to submitting the approval. |
| 20. How does conversation memory work? | Messages are account-scoped in PostgreSQL. The model receives a bounded recent window of redacted questions and period references. |
| 21. Why are previous model answers excluded from financial facts? | A follow-up must refresh its figures from the ledger, which may have changed since the earlier answer. |
| 22. What limits prompt injection? | Retrieved descriptions stay local, the model has an allowlist, arguments are validated, and the approval endpoint is outside the model's reach. |
| 23. What controls API use? | Per-user and global daily call counters, token and context bounds, repeated-call detection, lease checks, and capped retries. |
| 24. What happens if Gemini times out or is rate limited? | The assistant returns a safe error, releases the lease and preserves the normal finance flows. |
| 25. How is report access secured? | The report service uses the authenticated account on every download, with an allowlisted same-origin link. |
| 26. How are chats rendered safely? | React renders text and a limited Markdown subset. Provider text cannot inject HTML or a clickable URL. |
| 27. How do you test real versus mocked behavior? | Pytest and Playwright use synthetic deterministic fixtures. A separate live script uses a temporary database and the configured API key. |
| 28. What are the main implementation challenges? | Preserving the Gemini tool protocol, keeping strict backend validation within the provider's schema limits, and making old write handlers safe inside an atomic batch. |
| 29. What would change for public deployment? | Verify same-origin proxy cookies and timeouts, deploy Neon migrations as a release step and configure authentication rate limiting for the worker topology. |
