# V2 walkthrough

These screenshots were captured by Playwright in Chrome from the completed V2 browser workflow. The account and financial records are synthetic. All four images show the same account and backend-calculated totals.

## Desktop

The overview shows ₹5,000.00 in income and ₹305.00 in expenses. Net savings is ₹4,695.00 and the savings rate is 93.9%. The budget warning, upcoming schedule, goal progress, and ledger panels use that account’s saved records.

**Dark theme**

![Dark desktop V2 dashboard with sidebar, totals, charts, budgets and recent transactions](screenshots/v2-dark-desktop.png)

**Light theme**

![Light desktop V2 dashboard with the same financial data and charts](screenshots/v2-light-desktop.png)

## Mobile

The menu button opens the separate navigation drawer. The theme control persists the selected preference when the page is refreshed.

| Dark theme | Light theme |
| --- | --- |
| ![Dark mobile overview with income, expenses, savings and budget figures](screenshots/v2-dark-mobile.png) | ![Light mobile overview displaying the same summary](screenshots/v2-light-mobile.png) |

## Try the workflow

1. Register a test account. Switch between Dark, Light, and System in the navigation bar.
2. Add salary on **Income** and an expense on **Transactions**. Edit a record, filter the ledger, and confirm a deletion.
3. Set a limit in **Budgets**. Return to **Overview** to see actual spending and warnings.
4. Create a target on **Savings Goals** and record a contribution. Mark a goal completed in its edit form if appropriate.
5. Create a schedule in **Recurring Payments**. A due occurrence appears in the due group. Use **Confirm payment** to record it and advance the schedule.
6. Open **Reports**, download the sample CSV, preview rows, review any invalid or duplicate entries, and confirm import. Download filtered transactions from **Transactions** or a PDF from **Reports**.
7. Open the notification bell and mark messages as read. Change your display name, initial dashboard month, or password under **Settings**.
8. Use **Ask My Spending** for the existing expense assistant. With the mock provider, compare a monthly expense answer directly to the overview.

Regenerate the four images from `frontend/` with `PFA_CAPTURE_V2_SCREENSHOTS=1 npm run e2e`. Use `PLAYWRIGHT_CHANNEL=chrome` for installed Chrome. The test server defaults to temporary SQLite and the mock AI provider.

## V3 financial assistant

The screenshots below use synthetic Playwright accounts and the mock planner. The desktop view shows a two-expense approval with actual tool activity. The mobile view shows an account history and a financial report workflow.

![Financial Assistant on desktop with tool activity and two proposed expenses](screenshots/v3-assistant-desktop.png)

![Financial Assistant on mobile with a conversation and report workflow](screenshots/v3-assistant-mobile.png)

Open **Financial Assistant**, create a conversation, and ask “I spent ₹350 on lunch and ₹120 on transport. Add both and tell me my remaining budget.” The pending card shows the exact ledger changes. Reject to keep the ledger as it is. Approve to save and verify both expenses together. Open **Overview** to check the updated total. Try “Compare my last three months” or “Generate a financial report for the previous quarter” in another conversation.

Regenerate these two images from `frontend/` using `PFA_CAPTURE_AGENT_SCREENSHOTS=1 PLAYWRIGHT_CHANNEL=chrome npm run e2e -- e2e/agent.spec.ts` with an isolated test database.
