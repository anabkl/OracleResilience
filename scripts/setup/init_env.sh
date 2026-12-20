#!/usr/bin/env bash
# OracleResilience — secure, repeatable .env initialization ("make setup"
# calls this first).
#
# Never overwrites an existing .env (idempotent — re-running after .env
# already exists is always a safe no-op) unless --force is passed
# explicitly. Every `changeme_...` placeholder from .env.example is
# replaced with a real, strong, locally-generated random value — nothing
# here is ever a fixed/default credential, and nothing is printed to
# stdout/logs (openssl writes straight into the file via sed, not through
# an echoed shell variable).
#
# Usage:
#   scripts/setup/init_env.sh            # create .env if missing
#   scripts/setup/init_env.sh --force    # regenerate .env from the template (destructive to current credentials — see warning)
set -Eeuo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${REPO_ROOT}/.env"
TEMPLATE_FILE="${REPO_ROOT}/.env.example"

if [ ! -f "${TEMPLATE_FILE}" ]; then
  echo "[init-env] Missing ${TEMPLATE_FILE} — cannot initialize." >&2
  exit 1
fi

if [ -f "${ENV_FILE}" ] && [ "${1:-}" != "--force" ]; then
  echo "[init-env] ${ENV_FILE} already exists — leaving it untouched."
  echo "[init-env] Pass --force to regenerate it from the template (this rotates every"
  echo "[init-env] locally-generated credential; anything already created in the"
  echo "[init-env] database with the OLD password will stop authenticating until you"
  echo "[init-env] also update it there — this is a deliberate, rarely-needed escape"
  echo "[init-env] hatch, not the normal path)."
  exit 0
fi

if [ -f "${ENV_FILE}" ]; then
  BACKUP_PATH="${ENV_FILE}.bak.$(date -u +%Y%m%dT%H%M%SZ)"
  cp "${ENV_FILE}" "${BACKUP_PATH}"
  echo "[init-env] --force: backed up the existing .env to ${BACKUP_PATH} first."
fi

cp "${TEMPLATE_FILE}" "${ENV_FILE}"

random_secret() {
  # URL-safe, no shell-special characters — safe to embed directly in a
  # connection string or a KEY=value line without further quoting.
  openssl rand -hex 24
}

# Every line in .env.example that still holds the literal placeholder
# gets a fresh, strong, locally-generated secret. Order-independent:
# matches on the placeholder text itself, not line position, so this
# keeps working even if .env.example's field order changes later.
TMP_FILE="$(mktemp)"
trap 'rm -f "${TMP_FILE}"' EXIT
cp "${ENV_FILE}" "${TMP_FILE}"

replace_placeholder() {
  local placeholder="$1"
  while grep -q "${placeholder}" "${TMP_FILE}"; do
    local secret
    secret="$(random_secret)"
    # Replace only the first remaining occurrence per iteration, so two
    # different lines sharing the same placeholder text each get their
    # own independently-generated secret rather than the same one twice.
    awk -v ph="${placeholder}" -v val="${secret}" '
      BEGIN { done = 0 }
      !done && index($0, ph) { sub(ph, val); done = 1 }
      { print }
    ' "${TMP_FILE}" > "${TMP_FILE}.next"
    mv "${TMP_FILE}.next" "${TMP_FILE}"
  done
}

replace_placeholder "changeme_use_a_strong_random_password"
replace_placeholder "changeme_generate_with_openssl_rand_hex_32"

mv "${TMP_FILE}" "${ENV_FILE}"
trap - EXIT
chmod 600 "${ENV_FILE}"

echo "[init-env] Generated ${ENV_FILE} with fresh, locally-generated credentials (not printed here)."
echo "[init-env] File permissions set to 600 (owner read/write only)."
echo "[init-env] Review it once (it never leaves your machine): \$EDITOR ${ENV_FILE}"
echo "[init-env] Next: scripts/setup/setup.sh"
