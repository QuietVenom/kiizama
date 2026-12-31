## Why

Releasing Kiizama requires running Fly.io commands by hand from one computer after every merge to `main`. This makes a release depend on that computer and its Fly session, and nothing guarantees that production matches `main` or that the released commit passed its checks.

## What Changes

- Deploy the backend and then the frontend to Fly.io from GitHub Actions when a merge to `main` changes deployable files.
- Deploy only a commit whose required checks passed and that has not been superseded by a newer deployment run.
- Stop before the frontend when the backend or its database migrations fail.
- Verify that the public backend and frontend respond after each deployment.
- Allow a manual launch from GitHub for the current state of `main`.
- Use one Fly token per app, available only to the `production` environment and the `main` branch.
- Keep detailed Fly output out of the workflow logs, because the repository and its logs are public.
- Document the automated flow, its setup, recovery steps and the local fallback.

Out of scope: staging or preview environments, automatic rollback, approval before each deployment, and changes to Fly app settings or secrets.

## Capabilities

### New Capabilities

- `production-deployment`: When and how `main` reaches production, its safety conditions, credentials, verification and recovery.

### Modified Capabilities

None.

## Impact

- New workflow `.github/workflows/deploy.yml`, its script `scripts/deploy-production.sh`, and updates to `deployment.md`.
- No changes to application code, Dockerfiles, `fly.*.toml`, database or environment variables.
- GitHub: two secrets and a branch restriction in the existing `production` environment. The repository owner configures them.
- Fly.io: two app-scoped deploy tokens created by the owner. Application secrets stay in Fly.
- Merging any pull request that changes deployable files, including Dependabot updates, becomes a production release.
