# Frontend/backend feature verification — 2026-12-20

The most recent full authenticated browser walkthrough remains the
13-check Playwright suite in `docs/runbooks/10-final-e2e-testing.md`
(2026-12-15). This round re-verified what's possible **without** reading
the dashboard's own HTTP Basic Auth credential out of `.env` — doing
that to drive an authenticated test was refused by this session's own
permission policy, the same restriction hit in the prior audit round
(see `docs/runbooks/15-final-status-2026-12-15.md`). Rather than skip
verification entirely or fabricate a result, here is exactly what was
checked for real this round, and what remains only as current as
2026-12-15's suite.

## Verified this round (no credentials needed)

- `GET /api/health` → `200` (unauthenticated, as designed).
- Every authenticated router rejects a request with no credentials:
  `/api/overview/database`, `/api/backups/history`,
  `/api/storage/coverage`, `/api/dr-lab/scenarios` → all `401`.
- A request with **wrong** credentials also gets a clean `401`, not a
  `500` or a crash — confirms `require_auth` fails closed rather than
  erroring through.
- The frontend root (`GET http://127.0.0.1:3000/`) serves `200` and
  renders an "unauthorized" state client-side rather than crashing when
  the backend rejects its own unauthenticated API calls.
- `npm run build` (production, Next.js 16 + Turbopack): compiles
  successfully, TypeScript passes, all 5 routes (`/`, `/backups`,
  `/dr-lab`, `/storage`, `/_not-found`) prerender as static content with
  no errors.
- `npx tsc --noEmit`: clean (also run as part of `make test`).
- Real backend↔database connectivity confirmed via `make test`'s
  "real SELECT through the monitor account" check and via
  `make backup-check` actually returning live RMAN retention data.

## Not independently re-verified this round (still resting on 2026-12-15's suite)

- Logging in with real credentials and clicking through
  Overview/Backups/Storage/DR Lab as an authenticated user.
- Triggering a real backup job from the dashboard UI (vs. direct script
  invocation, which was exercised this round via `make backup-check`
  and the Mode B setup run).
- Visual/responsive layout checks, loading/empty-state rendering for an
  authenticated session, accessibility checks.

If you want this round's gap closed, the fastest honest path is for you
(not an AI assistant, per the README's own existing guidance) to run
`make credentials` to confirm what's set, then open
`http://127.0.0.1:3000` yourself and log in — or hand a Claude Code
session the credential directly in a prompt if you're comfortable with
that, which is a different trust decision than this session reading it
out of a file unprompted.
