## Context

Production has two Fly apps, `kiizama-backend` and `kiizama-frontend`, deployed from one repository. Today the owner deploys them with `fly deploy . --config fly.backend.toml` and `fly deploy ./frontend --config ../fly.frontend.toml`. The backend runs `scripts/prestart.sh` as its release command, which applies migrations before replacing Machines.

Verified on 2026-12-23:

- `main` requires a pull request, one approval and six checks: `lint-backend`, `test-backend`, `test-docker-compose`, `test-playwright`, `actionlint` and `test-frontend`. All of them also run after each merge; the slowest took about 5 minutes on the last one.
- The repository is public, so its Actions logs are public too.
- A `production` environment exists without protection rules or branch restrictions. Its two deployments, from May 2, 2026, were created by Fly's own GitHub integration.
- `https://api.kiizama.com/api/v1/health-check/`, `https://www.kiizama.com/` and `https://app.kiizama.com/login` return 200.
- Backend: release v6 from October 27, 2026, on 2 Machines. Frontend: release v10 from November 7, 2026, on 1 Machine. All of them pass their checks.
- The live configuration of both apps matches their `fly.*.toml` files, so deploying from the repository does not overwrite manual changes.
- Neither app has deploy tokens yet.

## Goals / Non-Goals

**Goals:** a merge to `main` is enough to release; only verified code reaches production; a failure leaves a clear state and a simple way to retry.

**Non-Goals:** staging, preview apps, automatic rollback, zero-downtime guarantees, and changing Machine count or deployment strategy.

## Decisions

### 1. GitHub Actions with `flyctl`

Use Fly's documented approach: `setup-flyctl` and `flyctl deploy --remote-only`, with the same paths and configuration files used locally.

Alternative: Fly's GitHub integration. Rejected because the repository would not control the wait for checks, the backend-to-frontend order or the verification. It must be off to avoid deploying twice.

### 2. One workflow with three sequential jobs

`verify` → `backend` → `frontend`. `verify` has no Fly token. It polls the check runs of the commit, allows up to 30 minutes, and stops if a newer run of this workflow exists. The six names are listed in the script; a missing one fails the run.

Each deploy job repeats the newer-run check, because GitHub can rerun a failed job without rerunning `verify`. Comparing runs instead of comparing the commit with the tip of `main` matters: a documentation-only merge moves `main` without starting a run, and a tip comparison would leave the previous commit undeployed.

The logic lives in `scripts/deploy-production.sh`, so it can be tested locally.

The branch rules already protect a normal merge, but an administrator can bypass them, so the workflow confirms the checks itself.

Alternative: `workflow_run`. Rejected because it starts once per completed workflow and would still need to join six results.

### 3. Always deploy both apps

A path filter on the trigger decides whether to release: `backend/**`, `packages/**`, `frontend/**`, `fly.backend.toml`, `fly.frontend.toml`, `.dockerignore`, the workflow and its script. When it starts, it deploys both apps.

Alternative: deploy only the app changed by each push. Rejected because it can leave production behind: if a backend deployment fails or its pending run is replaced, the next frontend-only push would not include it. Avoiding that needs a record of what each app has deployed. Merges happen about once a month and usually change both apps, so redeploying an unchanged app is cheaper than maintaining that record.

### 4. Shared concurrency group without cancellation

One `production` group with `cancel-in-progress: false`. GitHub keeps only the newest pending run, which is correct here because each run deploys the complete state of `main`. The `queue` option is not needed, and `actionlint` v1.7.11, a required check, rejects it.

### 5. Environment secrets, one token per app

Store `FLY_API_TOKEN_BACKEND` and `FLY_API_TOKEN_FRONTEND` in `production`, restricted to the selected branch `main`. Each job reads only its own token. Create app-scoped deploy tokens with a one-year expiration and document how to renew them.

The workflow does not run on pull requests. Pin the third-party `setup-flyctl` action to a commit SHA and limit `GITHUB_TOKEN` to reading contents and checks.

### 6. Private deployment output

`flyctl deploy` prints the release command logs. `backend_pre_start.py` logs connection errors, and a failed migration can print SQL and stored values. GitHub masks its own secrets, not that data. Capture the output on the runner without printing or uploading it, and show only the app, result, commit and the command to read Fly logs.

Alternative: print everything. Rejected while the repository is public.

### 7. Verification and recovery

Fly already waits for its health checks. The workflow also checks the public addresses, which covers DNS, certificates and routing.

- Temporary failure: launch the workflow manually on `main`.
- Faulty release: revert the change through a pull request, which deploys the reverted version. In an emergency, deploy the previous image locally with `fly deploy --image`.
- Migrations are not reverted automatically. A release with a destructive migration needs its own recovery plan.

## Risks / Trade-offs

- [Every merge with deployable changes reaches production, including Dependabot] → Checks are required, and the documentation states that merging means releasing. A required reviewer can be added to the environment later without changing the workflow.
- [A frontend-only change also restarts the backend] → Accepted given the release frequency. The backend has 2 Machines and Fly replaces them progressively. Interrupted Instagram jobs are recovered through their existing lease mechanism.
- [Backend and frontend differ for a few minutes] → Same as today; API changes should remain compatible with the previous frontend.
- [Backend succeeds and frontend fails] → The run fails visibly and can be launched again; the backend redeploys without pending migrations.
- [An expired token stops deployments] → The run fails before changing production; document the renewal.
- [Hidden output makes diagnosis slower] → Read `fly logs` or the Fly dashboard with the owner's session.
- [A required check is renamed] → Deployment stops until the workflow list is updated, which is the safe failure.

## Migration Plan

1. The owner signs in to Fly, confirms in the Fly dashboard that its GitHub integration is off.
2. The owner creates both tokens, saves them in `production` and restricts the environment to `main`.
3. Merge the workflow. That merge changes the workflow file, so it is also the first automatic deployment. Without the tokens it fails before changing production; choose a moment when it can be watched.
4. Confirm in Fly that both apps have a new release and check the public addresses.

To go back, disable the workflow in GitHub and use the local commands, which remain valid.

## References

- https://fly.io/docs/launch/continuous-deployment-with-github-actions/
- https://fly.io/docs/launch/monorepo/
- https://fly.io/docs/security/tokens/
- https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency
- https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments
