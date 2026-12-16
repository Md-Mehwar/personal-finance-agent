# Browser walkthrough

These screenshots were captured by Playwright in Chrome on 16 December 2026. They show synthetic accounts in an isolated PostgreSQL test database with `AI_PROVIDER=mock`.

## Register and sign in

Start at **Sign in to your account**. Choose **Create an account**, enter a name, email and password, and submit. Registration opens the dashboard. Sign out and sign back in to check the credentials and restore the account.

![Sign-in page with email and password fields](screenshots/01-sign-in.png)

![Account registration page with name, email and password fields](screenshots/02-registration.png)

## Save an expense with a category override

Under **Add an expense**, enter `Lunch at restaurant` and `125.50`. Keep the current date. **Suggest category** displays **Food and Dining**. Choose **Use suggestion** to apply it, then choose **Groceries** from the category menu and save. The stored row shows Groceries and ₹125.50.

![Expense form showing Food and Dining suggested with Groceries selected manually](screenshots/03-category-override.png)

## Open the monthly dashboard

Add a ₹240.00 Metro pass in Transportation and a ₹399.00 Netflix subscription in Entertainment. The dashboard shows ₹764.50 across three expenses. The donut and legend show their three categories. Change the viewing period to an empty month, then return to the current month and reload to see the saved figures again.

![Monthly dashboard with a three-category chart, three transactions and total spending of ₹764.50](screenshots/04-dashboard.png)

## Ask My Spending

Select **How much did I spend this month?**. The reply names the month and gives the same ₹764.50 as the dashboard. Ask **How much did I spend last year?** to see a clarification. Reply with **December 2026** to see the matching total again.

![Spending assistant showing the monthly total and a follow-up clarification](screenshots/05-spending-assistant.png)

## Verify account isolation

Open a separate browser session and register the second test user. Its dashboard starts empty. Save a Design course under Education for ₹89.20. That account sees only its course and its assistant answers ₹89.20. The first account still sees its own three expenses and ₹764.50. Sign out and reload to confirm the private dashboard requires authentication.

![Second account with only Education spending and a total of ₹89.20](screenshots/06-account-isolation.png)

To regenerate the screenshots, run `PFA_CAPTURE_SCREENSHOTS=1 npm run e2e` from `frontend/` after installing the Playwright browser. Set `PLAYWRIGHT_CHANNEL=chrome` to use an installed Chrome and `PFA_E2E_DATABASE_URL` to use a dedicated PostgreSQL database.
