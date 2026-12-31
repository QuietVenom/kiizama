# Kiizama - Deployment

Kiizama no longer documents or supports self-hosted deployment with Docker Compose ingress. The supported deployment target is Fly.io.

CI is handled with GitHub Actions workflows in `.github/workflows`.

## Shared environment variables

Most deployments need the same core settings:

- `ENVIRONMENT=production`
- `PROJECT_NAME`
- `FRONTEND_HOST`
- `BACKEND_CORS_ORIGINS`
- `SECRET_KEY`
- `SECRET_KEY_IG_CREDENTIALS`
- `FIRST_SUPERUSER`
- `FIRST_SUPERUSER_PASSWORD`
- `SYSTEM_ADMIN_EMAIL` / `SYSTEM_ADMIN_PASSWORD` when internal worker callbacks are enabled
- `RESEND_API_KEY`
- `EMAILS_FROM_EMAIL`
- `EMAILS_FROM_NAME`
- `DATABASE_URL` or `DATABASE_URL_PRODUCTION_INTERNAL`
- `REDIS_URL`
- `OPENAI_API_KEY`
- `STRIPE_SECRET_KEY`
- `STRIPE_WEBHOOK_SECRET`
- `STRIPE_BASE_PRICE_ID`
- `BILLING_TRIAL_DAYS`
- `SENTRY_DSN` if used

For production links and CORS, keep the current public model:

- backend: `https://api.kiizama.com`
- authenticated frontend: `https://app.kiizama.com`
- marketing frontend: `https://www.kiizama.com`

## Fly.io

This repository includes:

- [fly.backend.toml](./fly.backend.toml)
- [fly.frontend.toml](./fly.frontend.toml)
- [fly.scrape-worker.toml](./fly.scrape-worker.toml)

### Backend

Deploy from repository root:

```bash
fly deploy . --config fly.backend.toml
```

The backend app serves `https://api.kiizama.com` and expects:

- production database and Redis settings
- SMTP provider credentials
- app/user/admin secrets
- Stripe billing secrets and price configuration
- `APIFY_API_TOKEN` when the Apify scrape job flow is enabled (`IG_SCRAPER_APIFY_JOBS_ENABLED`, default `true`)

Stripe billing values live only in the backend app. Do not put Stripe secret or
webhook variables in the frontend Fly app.

Production billing webhook endpoint:

- `https://api.kiizama.com/api/v1/billing/webhooks/stripe`

Current billing webhook event set:

- `checkout.session.completed`
- `customer.subscription.created`
- `customer.subscription.updated`
- `customer.subscription.deleted`
- `customer.subscription.paused`
- `customer.subscription.resumed`
- `customer.subscription.trial_will_end`
- `invoice.paid`
- `invoice.payment_failed`
- `invoice.upcoming`
- `refund.created`
- `refund.updated`
- `refund.failed`
- `charge.refunded` as temporary compatibility during webhook migration

### Frontend

Deploy from `frontend/`:

```bash
fly deploy ./frontend --config ../fly.frontend.toml
```

The frontend build uses:

- `VITE_API_URL=https://api.kiizama.com`

The frontend app does not need `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, or
`STRIPE_BASE_PRICE_ID`.

Keep both `www` and `app` routed to the frontend app so Nginx can apply the redirect rules correctly.

### Scrape Worker

Deploy from repository root:

```bash
fly deploy . --config fly.scrape-worker.toml
```

The worker stays private by design and runs:

```bash
python -m scrape_worker.main
```

Required worker-focused vars:

- `IG_SCRAPE_WORKER_DATABASE_URL` (the worker persists scrape results directly to Postgres)
- `IG_SCRAPE_WORKER_REDIS_URL`
- `IG_SCRAPE_WORKER_BACKEND_BASE_URL`
- `IG_SCRAPE_WORKER_SECRET_KEY_IG_CREDENTIALS`
- `IG_SCRAPE_WORKER_OPENAI_API_KEY`
- `IG_SCRAPE_WORKER_SYSTEM_ADMIN_EMAIL`
- `IG_SCRAPE_WORKER_SYSTEM_ADMIN_PASSWORD`
- `IG_SCRAPER_V2_ISP_PROXY_URLS` — in `ENVIRONMENT=production` scraper v2 always uses ISP proxy mode and fails job config creation without it

Optional tuning vars:

- `IG_SCRAPE_WORKER_ID`
- `IG_SCRAPE_WORKER_POLL_SECONDS`
- `IG_SCRAPE_WORKER_HEARTBEAT_SECONDS`
- `IG_SCRAPE_WORKER_LEASE_SECONDS`
- `IG_SCRAPE_WORKER_MAX_ATTEMPTS`
- `IG_SCRAPE_WORKER_ERROR_MAX_LEN`

Fallback compatibility remains available through shared vars such as `REDIS_URL`, `OPENAI_API_KEY`, and `SYSTEM_ADMIN_EMAIL`.

## GitHub Actions secrets

Current repository-level GitHub Actions secrets:

- `SMOKESHOW_AUTH_KEY`

Secrets of the `production` environment, used only by the deployment workflow:

- `FLY_API_TOKEN_BACKEND`
- `FLY_API_TOKEN_FRONTEND`

`GITHUB_TOKEN` is provided automatically by GitHub Actions.

## Generate secret keys

Some values in `.env.example` are insecure placeholders such as `changethis` and `ChangeThis1!`. Generate secure replacements with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Database migrations on Supabase

The Fly release step runs `alembic upgrade head`, so every merge to `main` applies pending migrations by itself. When a release adds a migration, apply it by hand first, in this order:

1. Apply it to Supabase DEV and test it there.
2. Open the pull request to `main` and wait until it is approved and its checks pass.
3. Apply it to PROD.
4. Merge right away. Fly will find nothing pending.

Between steps 3 and 4 the database is ahead of the code in `main`, so any other release fails with `Can't locate revision`. The version already in production keeps running and can restart. Do not merge anything else in between.

This order is only safe when the version in production keeps working after the migration, for example when it only adds tables. A migration that changes or removes something in use needs its own plan.

**Alembic run on your computer uses the active `DATABASE_URL` of the root `.env`, which is a real Supabase project.** Test new migrations and downgrades in Docker first.

### Connection

Use the **session pooler**: host `*.pooler.supabase.com`, port `5432`. Do not migrate through port `6543` (transaction mode), which loses session state and does not support prepared statements. Never paste the connection string in chats, issues or screenshots.

### Apply to DEV

Run everything from `backend/`, on the branch that contains the migration, with the DEV `DATABASE_URL` active.

**1. Confirm the target.** This prints the user, host and port without the password. The user is `postgres.<project reference>`; the reference must match the one in the project's URL in the Supabase dashboard:

```bash
.venv/bin/python -c "from sqlalchemy.engine import make_url; from app.core.config import settings; u = make_url(settings.SQLALCHEMY_DATABASE_URI); print(u.username, u.host, u.port)"
```

**2. See the current revision.** It must be the one before the new migration. If it is another one, or nothing is printed, stop:

```bash
.venv/bin/alembic current
```

**3. Review the SQL.** This only prints it. Replace `<current>` with the revision of the previous step:

```bash
.venv/bin/alembic upgrade <current>:head --sql
```

**4. Apply it:**

```bash
.venv/bin/alembic upgrade head
```

**5. Confirm.** `alembic current` must now show the new revision followed by `(head)`. Check the new tables in the Supabase dashboard and test the application against DEV.

Each run is one transaction: if a statement fails, nothing is applied. Keep the error and find its cause before trying again.

### Apply to PROD

Only when the DEV test passed and the pull request is ready to merge, with Docker running:

1. In the root `.env`, comment out the DEV `DATABASE_URL` and uncomment the PROD one. Do not start the backend or run tests while PROD is active.
2. Confirm the target with step 1 above. It must show the PROD reference.
3. Back up the database. Projects on the Supabase Free plan have no automatic backups:

   ```bash
   bash ../scripts/backup-database.sh
   ```

   It only reads from the database, saves the `private` and `public` schemas in `~/kiizama-backups`, and restores the file in a temporary local database to prove that it works. Continue only if it ends with `Backup ready`. The file contains user data: never add it to this public repository or share it.
4. Repeat steps 2 to 5 above, except the application test.
5. **Activate the DEV `DATABASE_URL` again** and repeat step 1 to confirm it.
6. In **Integrations > Data API > Settings**, confirm that `private` is not among the exposed schemas.

Then merge the pull request, before any other release.

## Continuous Deployment (CD)

[deploy.yml](./.github/workflows/deploy.yml) releases `main` to Fly.io. **Merging a change to the backend, frontend or shared packages is a production release**, including Dependabot pull requests. Merges that change only other files, such as documentation, do not start it.

1. Wait for the required checks of the commit. A failed or missing check stops the release.
2. Deploy the backend, including any [pending migration](#database-migrations-on-supabase), and check `https://api.kiizama.com/api/v1/health-check/`.
3. Deploy the frontend and check `https://www.kiizama.com/` and `https://app.kiizama.com/login`.

Both apps are always deployed, one release at a time. If a newer run is waiting, the older one stops and the newer one deploys everything.

If the required checks of `main` change, update `REQUIRED_CHECKS` in [deploy-production.sh](./scripts/deploy-production.sh).

### One-time setup

Do this once per environment, before merging the workflow. Never paste the tokens in chats, issues or screenshots.

**1. Turn off Fly's own GitHub deployments.** Otherwise each merge can be deployed twice. For [kiizama-backend](https://fly.io/apps/kiizama-backend) and [kiizama-frontend](https://fly.io/apps/kiizama-frontend):

1. In the app's left menu, open **Settings**.
2. Under **GitHub repository**, confirm that **Deploy on push** is off. If it is on, turn it off and select **Save**.

The repository can stay linked; **Unlink** is optional. Do not use **Deploy app** on the Overview page, because it can start a deployment.

**2. Create one deploy token per app.** Each token can only manage its own app and expires after one year. Copy each full value, including the `FlyV1` prefix:

```bash
fly tokens create deploy -a kiizama-backend --name github-actions --expiry 8760h
```

```bash
fly tokens create deploy -a kiizama-frontend --name github-actions --expiry 8760h
```

**3. Save the tokens in GitHub.** Open the repository's **Settings > Environments > production** (create the environment if it does not exist). Under **Environment secrets**, select **Add environment secret** for each one:

| Name | Value |
| --- | --- |
| `FLY_API_TOKEN_BACKEND` | Token of `kiizama-backend` |
| `FLY_API_TOKEN_FRONTEND` | Token of `kiizama-frontend` |

Use environment secrets, not repository secrets: only jobs that run in `production` can read them.

**4. Allow only `main` to deploy.** On the same page, under **Deployment branches and tags**:

1. Change **No restriction** to **Selected branches and tags**.
2. Select **Add deployment branch or tag rule**.
3. Choose **Branch** as the ref type, enter `main` as the name pattern, and select **Add rule**.

The page must show **1 branch and 0 tags allowed**, with `main` as the only rule.

**5. Confirm the tokens.** Each app must list a `github-actions` token that is not revoked:

```bash
fly tokens list -a kiizama-backend
```

```bash
fly tokens list -a kiizama-frontend
```

### Renew the tokens

An expired token makes the release fail without affecting the version in production. Before the date shown in `fly tokens list`, create a new token, replace the value of its environment secret, launch a release to confirm it works, and revoke the old one with `fly tokens revoke <id>`.

### Launch or retry a release

In GitHub, open **Actions > Deploy Production > Run workflow** and keep the `main` branch selected.

### When a release fails

This repository and its Actions logs are public, so the workflow never prints the Fly output. Read it privately:

```bash
fly logs -a kiizama-backend
```

If the image fails to build, there is nothing in `fly logs`; run the manual command of that app to see the error.

- Migration or backend failure: the frontend is not deployed.
- Frontend failure: the new backend stays in production. Fix the cause and launch the workflow again.

### Roll back

Revert the change through a pull request; its merge deploys the reverted version. In an emergency, find the previous image and deploy it from your computer:

```bash
fly releases -a kiizama-backend --image
```

```bash
fly deploy . --config fly.backend.toml --image <previous image>
```

Migrations are not reverted. When reverting a pull request that added a migration already applied, keep the migration file; without it, the release fails with `Can't locate revision`. Check that the previous version works with the current database before rolling back.

### Manual deployment

The `fly deploy` commands in the Fly.io section above still work and do not depend on GitHub Actions. They do not wait for the checks, so use them only when the workflow is unavailable.
