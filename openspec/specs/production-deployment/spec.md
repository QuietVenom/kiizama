# production-deployment Specification

## Purpose
Release the backend and frontend to Fly.io automatically from `main`, only after the required checks pass, without exposing credentials or private output in this public repository.
## Requirements
### Requirement: Merges to main are released automatically
The system SHALL start a production deployment when a push to `main` changes files used by the backend or frontend. Changes limited to other files, such as documentation or specs, MUST NOT start one.

#### Scenario: Application change
- **WHEN** a pull request that changes backend, shared package or frontend files is merged to `main`
- **THEN** a deployment of the backend and frontend starts without local commands

#### Scenario: Documentation change
- **WHEN** a merge to `main` changes only documentation or OpenSpec files
- **THEN** no deployment starts

#### Scenario: Work outside main
- **WHEN** a commit is pushed to another branch or a pull request is opened
- **THEN** no deployment starts and no Fly token is available to that run

### Requirement: Only verified and current commits are released
The system SHALL wait until every required check of the commit succeeds before deploying it. It MUST stop without deploying when a check fails, is missing or does not finish within the time limit, or when a newer deployment run of `main` exists.

#### Scenario: Checks pass
- **WHEN** all required checks succeed and there is no newer deployment run
- **THEN** the deployment continues

#### Scenario: A check fails or never appears
- **WHEN** a required check fails, is cancelled, or is still missing at the time limit
- **THEN** nothing is deployed and the run is marked as failed

#### Scenario: A newer deployable change arrives
- **WHEN** a merge starts another deployment run before the current one deploys an app
- **THEN** the current run stops without deploying that app and the newer run deploys both

#### Scenario: A documentation change arrives
- **WHEN** a documentation-only merge reaches `main` while a deployment is waiting for its checks
- **THEN** the waiting deployment continues

#### Scenario: Old run is launched again
- **WHEN** someone reruns the deployment of a commit after a newer deployment run exists
- **THEN** nothing is deployed

### Requirement: Backend is released before the frontend
The system SHALL deploy the backend first, including its database migrations, and deploy the frontend only after the backend deployment and verification succeed.

#### Scenario: Migration fails
- **WHEN** the backend release step fails
- **THEN** the backend version in production is kept and the frontend is not deployed

#### Scenario: Backend succeeds
- **WHEN** the backend is deployed and responds correctly
- **THEN** the frontend deployment starts

### Requirement: Deployments do not overlap
The system SHALL run at most one production deployment at a time and MUST NOT cancel one that is in progress.

#### Scenario: Merge during a deployment
- **WHEN** a merge reaches `main` while a deployment is in progress
- **THEN** the current deployment finishes and the latest pending commit is processed afterwards

### Requirement: Production is verified after each deployment
The system SHALL check the public backend health address and the public frontend addresses after deploying each app, with a limited number of attempts. The run MUST be marked as failed when they do not respond correctly.

#### Scenario: App does not respond
- **WHEN** a public address does not respond correctly after all attempts
- **THEN** the run is marked as failed and identifies the affected app

### Requirement: Deployments can be launched manually
The system SHALL allow an authorized collaborator to launch the deployment of the latest commit on `main` from GitHub, under the same conditions as an automatic one.

#### Scenario: Retry after a temporary failure
- **WHEN** a collaborator launches the workflow manually on `main`
- **THEN** its latest commit is verified and deployed

#### Scenario: Launch from another branch
- **WHEN** the workflow is launched on a branch other than `main`
- **THEN** nothing is deployed

### Requirement: Credentials have minimum access
Each deployment job SHALL use a Fly token limited to its own app, stored as a secret of the `production` environment. That environment MUST accept deployments only from `main`. Application secrets MUST NOT be copied to GitHub.

#### Scenario: Backend deployment
- **WHEN** the backend job runs
- **THEN** it receives only the backend token

### Requirement: Public logs do not reveal production details
The workflow SHALL NOT publish the detailed output of Fly deployments or migrations. On failure it MUST show the affected app and where the owner can read the private logs.

#### Scenario: Migration error includes data
- **WHEN** a migration fails with an error that contains stored values or connection details
- **THEN** the public log shows the failed app and how to read the Fly logs, without that error text
