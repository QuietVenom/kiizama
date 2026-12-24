## 1. Workflow

- [x] 1.1 Create `.github/workflows/deploy.yml` with the `main` push trigger, path filter, manual launch, minimum permissions and non-cancelling concurrency group.
- [x] 1.2 Add the `verify` job: wait for the six required checks, fail on a failed or missing check, and stop when a newer deployment run exists.
- [x] 1.3 Add the backend job with its own token, private output and a public health check.
- [x] 1.4 Add the frontend job, dependent on the backend, with its own token, private output and checks for `www` and `app`.
- [x] 1.5 Show a short result per app and, on failure, the command to read the private Fly logs.

## 2. Documentation

- [x] 2.1 Update `deployment.md` with the automated flow, one-time setup, token renewal, manual launch, rollback and local fallback, and remove the statement that no deployment workflow exists.
- [x] 2.2 State that merging deployable changes, including Dependabot updates, releases to production.

## 3. Local verification

- [x] 3.1 Run `actionlint` v1.7.11 on the workflow.
- [x] 3.2 Test the check-waiting logic against real commits, and simulate failed, missing and outdated cases without deploying.
- [x] 3.3 Confirm that a simulated deployment failure does not print the captured output.

## 4. Owner setup (Fly.io and GitHub)

- [x] 4.1 Confirm in the Fly dashboard that its GitHub integration is off for both apps.
- [x] 4.2 Create one deploy token per app and save them as `FLY_API_TOKEN_BACKEND` and `FLY_API_TOKEN_FRONTEND` in the `production` environment.
- [x] 4.3 Restrict the `production` environment to the `main` branch.

## 5. First release

- [ ] 5.1 Merge to `main`, watch the first deployment, and confirm the new release of both apps and their public addresses.
- [ ] 5.2 Launch the workflow manually once and confirm that it finishes correctly.
