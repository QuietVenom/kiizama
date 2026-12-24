#! /usr/bin/env bash

# Steps of .github/workflows/deploy.yml. Not meant for local deployments:
# see deployment.md for the manual `fly deploy` commands.

set -Eeuo pipefail

WORKFLOW_FILE="deploy.yml"
# Keep in sync with the required status checks of the main branch ruleset.
REQUIRED_CHECKS=(
  lint-backend
  test-backend
  test-docker-compose
  test-playwright
  actionlint
  test-frontend
)
CHECKS_TIMEOUT_SECONDS="${CHECKS_TIMEOUT_SECONDS:-1800}"
CHECKS_POLL_SECONDS="${CHECKS_POLL_SECONDS:-15}"
URL_ATTEMPTS="${URL_ATTEMPTS:-10}"
URL_RETRY_SECONDS="${URL_RETRY_SECONDS:-6}"

usage() {
  echo "Usage: bash scripts/deploy-production.sh verify|backend|frontend" >&2
  exit 2
}

github_api() {
  curl --fail --silent --show-error --max-time 30 --retry 3 \
    --header "Accept: application/vnd.github+json" \
    --header "Authorization: Bearer ${GH_TOKEN}" \
    "${GITHUB_API_URL}/repos/${GITHUB_REPOSITORY}/$1"
}

# A newer run of this workflow deploys everything this one would. Comparing runs
# instead of commits keeps documentation-only merges, which start no run, from
# leaving the previous commit undeployed.
exit_if_superseded() {
  local newest_run
  newest_run="$(github_api "actions/workflows/${WORKFLOW_FILE}/runs?branch=main&per_page=1" |
    jq --raw-output '.workflow_runs[0].run_number // 0')"
  if ((newest_run > GITHUB_RUN_NUMBER)); then
    echo "::notice::Nothing deployed: run #${newest_run} deploys a newer version of main."
    exit 0
  fi
}

# Prints "success", "pending" or the failed conclusion of the newest check run.
check_state() {
  jq --raw-output --arg name "$2" '
    [.check_runs[] | select(.name == $name and .app.slug == "github-actions")]
    | sort_by(.id) | last
    | if . == null or .status != "completed" then "pending" else .conclusion end
  ' <<<"$1"
}

verify() {
  local deadline=$((SECONDS + CHECKS_TIMEOUT_SECONDS))
  local check_runs name state pending

  while true; do
    exit_if_superseded

    pending=()
    if check_runs="$(github_api "commits/${GITHUB_SHA}/check-runs?per_page=100")"; then
      for name in "${REQUIRED_CHECKS[@]}"; do
        state="$(check_state "${check_runs}" "${name}")"
        case "${state}" in
          success) ;;
          pending) pending+=("${name}") ;;
          *)
            echo "::error::Nothing deployed: required check ${name} ended as ${state}."
            exit 1
            ;;
        esac
      done
    else
      pending=("GitHub API")
    fi

    if ((${#pending[@]} == 0)); then
      echo "All required checks passed for ${GITHUB_SHA}."
      return
    fi
    if ((SECONDS >= deadline)); then
      echo "::error::Nothing deployed: timed out waiting for ${pending[*]}."
      exit 1
    fi
    echo "Waiting for: ${pending[*]}"
    sleep "${CHECKS_POLL_SECONDS}"
  done
}

check_url() {
  local url="$1" attempt status
  for ((attempt = 1; attempt <= URL_ATTEMPTS; attempt++)); do
    status="$(curl --silent --output /dev/null --max-time 15 --write-out '%{http_code}' "${url}" || true)"
    if [[ "${status}" == "200" ]]; then
      echo "${url} responded 200."
      return 0
    fi
    echo "${url} responded ${status} (attempt ${attempt}/${URL_ATTEMPTS})."
    sleep "${URL_RETRY_SECONDS}"
  done
  return 1
}

# deploy_app <app> <build context> <config relative to the context> <public url>...
deploy_app() {
  local app="$1" context="$2" config="$3" output status=0 url
  shift 3

  if [[ -z "${FLY_API_TOKEN:-}" ]]; then
    echo "::error::${app} not deployed: its Fly token is missing in the production environment."
    exit 1
  fi
  exit_if_superseded

  # This repository and its logs are public. The Fly output includes migration
  # logs, which can contain stored values, so it is never printed.
  output="$(mktemp)"
  # shellcheck disable=SC2064 # Expand now: the variable is local.
  trap "rm -f '${output}'" EXIT

  echo "Deploying ${app} from ${GITHUB_SHA}..."
  flyctl deploy "${context}" --config "${config}" --remote-only >"${output}" 2>&1 || status=$?
  if ((status != 0)); then
    echo "::error::${app} deployment failed (exit code ${status}). Read the private logs with: fly logs -a ${app}"
    exit 1
  fi

  for url in "$@"; do
    if ! check_url "${url}"; then
      echo "::error::${app} was deployed but ${url} does not respond correctly. Read the private logs with: fly logs -a ${app}"
      exit 1
    fi
  done
  echo "::notice::${app} deployed from ${GITHUB_SHA}."
}

case "${1:-}" in
  verify)
    verify
    ;;
  backend)
    deploy_app kiizama-backend . fly.backend.toml \
      https://api.kiizama.com/api/v1/health-check/
    ;;
  frontend)
    deploy_app kiizama-frontend ./frontend ../fly.frontend.toml \
      https://www.kiizama.com/ \
      https://app.kiizama.com/login
    ;;
  *)
    usage
    ;;
esac
