Before starting each phase, update this change with the findings of the previous one. Tasks marked **(owner)** are done by the project owner.

## 1. Actor evaluation (temporary, outside the application)

- [x] 1.1 Run the actors proposed by the owner with the 4 real creators and one invented username, with a spending cap per run.
- [x] 1.2 Compare followers, following, total likes, total plays, video metrics, cost and time.
- [x] 1.3 Test private and empty accounts, batches of 10, simultaneous runs and runs cut short.
- [x] 1.4 Record the results and the recommendation in `design.md`.
- [x] 1.5 **(owner)** Confirm the main actor (`socialscrapers/tiktok-profile-scraper`) and the backup (`clockworks/tiktok-profile-scraper`).

## 2. Shared base, without changing Instagram

- [x] 2.1 Extract the actor run (time limits, wait, abort, reading items) and the resolution by username with its second run.
- [x] 2.2 Make the Instagram adapter provide only its actor id, input and item mapping.
- [x] 2.3 Extract the common OpenAI call so each platform provides its prompt and data.
- [x] 2.4 Extract the job runner and the batch rules (which usernames to refresh, and the outcome of each one). The executor stays with Instagram until task 5.1, when TikTok gives it a second real use.
- [x] 2.5 Run the full backend suite and confirm that Instagram tests pass without changing their expectations.

## 3. TikTok retrieval and data

- [x] 3.1 **(owner)** Confirm the engagement formula, the save rate, and the 24-hour expiration based on `updated_at`.
- [x] 3.2 Add the TikTok adapter with the confirmed actors, 12 videos per profile and no pinned videos.
- [x] 3.3 Treat false zeros as unresolved, and report nonexistent only with explicit confirmation, which comes from the backup actor.
- [x] 3.4 Create the models and one Alembic migration that only adds the five TikTok tables, with 64-bit totals.
- [x] 3.5 Save profiles, videos, metrics and snapshots, and apply the expiration rule.
- [x] 3.6 Add tests for complete, partial, private, empty and nonexistent profiles, false zeros, pinned videos and metrics.
- [x] 3.7 Test the migration forward and backward only inside the Compose or test database. Alembic run directly on the computer uses the Supabase URL in `.env`.

## 4. Supabase and Fly (manual, before the merge)

- [x] 4.1 Add this procedure to `deployment.md`, without storing connection strings or secret values.
- [x] 4.2 **(owner)** With the PROD `DATABASE_URL` active, confirm that it is the **session pooler** (host `*.pooler.supabase.com`, port `5432`, not `6543`) and run `bash ../scripts/backup-database.sh` from `backend/`. Continue only if it ends with `Backup ready`.
- [x] 4.3 **(owner)** **DEV:** with the DEV `DATABASE_URL` active in the root `.env`, run from `backend/`: `.venv/bin/alembic current`, which must show `20260511_0001`, review `.venv/bin/alembic upgrade 20260511_0001:head --sql`, and apply `.venv/bin/alembic upgrade head`. The SQL must only create TikTok tables and indexes and schedule the hourly cleanup of expired rows in `tiktok_scrape_jobs`, besides updating the Alembic version.
- [x] 4.4 Check in DEV that the five tables exist in `private`, and test an Instagram and a TikTok retrieval against that database.
- [x] 4.5 **(owner)** **PROD, only after 4.4:** activate the PROD `DATABASE_URL`, confirm that the reference in its username matches the PROD project in the Supabase dashboard, and repeat the three commands of 4.3 once. Then **activate the DEV URL again**.
- [ ] 4.6 **(owner)** In Supabase PROD, confirm that the five tables exist in `private` and that this schema is not exposed in the Data API.
- [x] 4.7 List the variables added since the last release. Put the ones that are not secret in `fly.backend.toml`, and document the secret ones in `deployment.md` and `.env.example` without values.
- [ ] 4.8 **(owner)** Compare that list with `fly secrets list -a kiizama-backend`. If any is missing, add it with `fly secrets import --stage -a kiizama-backend`, which reads `NAME=value` from the terminal and applies it in the next deployment.
- [ ] 4.9 Merge after 4.6 and 4.8 and before any other release, because `main` does not know the revision already applied to PROD, and confirm that the Fly release step finds no pending migrations.

## 5. Jobs, credits and AI

- [ ] 5.1 Add the TikTok queue, job routes and runner on top of `BackgroundJobRunner`, share the executor steps that turn out to be equal, and use a concurrency that respects the Apify limit shared with Instagram. Accept up to 10 usernames per job and reject more.
- [ ] 5.2 Reserve and settle TikTok profiles against the shared credit balance.
- [ ] 5.3 Add the TikTok prompt and its data, keeping previous categories when the analysis fails.
- [ ] 5.4 Emit completion events for TikTok jobs and include these jobs in account deletion.
- [ ] 5.5 Add integration tests for a partial job, shared balance, insufficient credits and failed analysis.
- [ ] 5.6 **(owner)** Decide on the Apify plan before opening the feature to users.
- [ ] 5.7 Repeat 4.7 and 4.8 before publishing this phase, and before any later phase that adds variables or migrations.

## 6. Search and profile detail

- [ ] 6.1 Add platform selection, and recognize TikTok usernames and URLs.
- [ ] 6.2 Show TikTok results and detail with their own metrics, and identify the platform in the history and jobs.
- [ ] 6.3 Add texts in the 3 languages, regenerate the API client, and add component tests plus one browser flow.

## 7. Reports with both platforms

- [ ] 7.1 Agree with the owner on the first report to extend and its layout.
- [ ] 7.2 Let the user choose Instagram and TikTok profiles for the same report.
- [ ] 7.3 Show each platform with its own metrics, and give the AI the platform of each profile.
- [ ] 7.4 Accept TikTok profile pictures in the reports.
- [ ] 7.5 Add tests for Instagram only, TikTok only and both.
