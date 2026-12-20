#!/usr/bin/env bash
# Rebuild the web console as static files (backend/console/), served by the FastAPI backend.
# Needs Node.js + npm on the build machine only; the machine that runs the console does not.
set -euo pipefail
cd "$(dirname "$0")/../frontend"
[ -d node_modules ] || npm ci --no-audit --no-fund
rm -rf out
STATIC_EXPORT=1 NEXT_PUBLIC_API_BASE_URL="" node node_modules/next/dist/bin/next build
rm -rf ../backend/console && cp -r out ../backend/console
echo "console built -> backend/console/"
