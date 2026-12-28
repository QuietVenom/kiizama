## Why

An Apify run that does not finish makes Kiizama tell users that real Instagram profiles do not exist: a batch of 10 cut short returned 8 profiles and the other 2 were reported as nonexistent. In addition, a failed AI call erases stored categories, hidden like counts are stored as negative numbers, and OpenAI shuts down the classification model in use (`gpt-5.4-nano`) on April 1, 2027.

## What Changes

- Decide the outcome of each username individually, using both the run status and the items returned. Report "does not exist" only when Apify says so explicitly.
- Launch one second run containing only the usernames without a definitive result. Keep everything the first run returned.
- Bound each Apify run to 120 seconds instead of the actor default of 30,000 seconds.
- Do not retry permanent errors such as an invalid token, exhausted balance or invalid input.
- Keep a profile's stored categories and roles when a new AI analysis is not available, and bound the AI call to 60 seconds with one retry.
- Classify profiles with `gpt-6-luna` and reasoning effort `none`.
- Treat hidden likes as "not available": exclude them from totals, averages and engagement rates, and show them as such in the profile detail and the Instagram report.

Out of scope: post dates, post views, reels, pinned-post handling, snapshot history, and other OpenAI models in the application.

## Capabilities

### New Capabilities

- `instagram-profile-retrieval`: How a batch of usernames is resolved through Apify, including run validation, the second run, time limits and per-username outcomes.
- `instagram-profile-analysis`: AI classification of profiles into categories and roles, its model and limits, and what happens when it fails.
- `instagram-engagement-metrics`: How likes, comments and engagement are calculated and shown when an account hides its likes.

### Modified Capabilities

None.

## Impact

- `packages/scrape_core`: Apify adapter, profile analysis, metrics calculation and persistence. The Playwright worker shares the last three, so it gets the same behavior.
- `backend`: Instagram analysis request template and Instagram report generator/template.
- `frontend`: creator snapshot detail dialog.
- External services: a second Apify run only when profiles are missing. Apify charges about $0.0026 USD per item written on the current plan, including "not found" items.
- No database migration, API contract change, new dependency or new environment variable. Billing rules do not change: only successful profiles are charged to the user.
