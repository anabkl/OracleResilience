# Urgent disk-space finding — 2026-12-20

## This machine is now critically low on disk space

Free space dropped from ~6 GB (session start) to **1.5 GB** during this
session's work (`df -h /`). This is below safe operating margin — some
operations (Docker pulls, `npm install`, even normal logging) can start
failing outright below this level. No OracleResilience operation that
ran during this session deleted anything; this reflects normal usage
accumulation on an already-tight machine.

## The dominant cause is NOT OracleResilience

```
docker system df
TYPE            TOTAL     ACTIVE    SIZE      RECLAIMABLE
Images          30        20        45.31GB   38.93GB (85%)
Containers      22        8         16.77GB   12.73MB (0%)
Local Volumes   11        9         7.937GB   7.418GB (93%)
Build Cache     207       0         11.62GB   3.774GB
```

Docker Desktop's own VM disk
(`~/Library/Containers/com.docker.docker`) is using **52 GB** on this
machine, with roughly **38.9 GB of unused images + 7.4 GB of unused
volumes + 3.8 GB of stale build cache — about 50 GB reclaimable** —
spread across your *other*, unrelated projects (confirmed via
`docker images`/`docker ps -a` earlier this session: `neuralforex-*`,
`startagain-*`, `fpk-express-*`, `supabase_*`, `lahraoui-neuralforex-pro-*`,
most `Exited` weeks to months ago). This dwarfs OracleResilience's own
~21 GB of real backup data.

## Why nothing was reclaimed automatically

Both this session's standing rules and your own explicit instruction
say: never run `docker system prune --volumes`, `docker volume prune`,
or any indiscriminate cleanup — those commands are untargeted and would
affect your other projects' containers/images/volumes, not just this
one. That is exactly what would happen here: most of the 50 GB
reclaimable belongs to Docker resources this project has no connection
to and no authority to judge as safe to remove.

## What you can safely do yourself (your call, not run automatically)

**Option 1 — review and remove specific old images** (most precise,
recommended first):
```bash
docker images --format '{{.Repository}}:{{.Tag}}\t{{.Size}}\t{{.CreatedSince}}'
# then, for ones you recognize as dead/unused:
docker rmi <repository:tag>
```

**Option 2 — broad image/cache cleanup, excluding volumes** (reclaims
most of the 38.9 GB + 3.8 GB without touching any project's data):
```bash
docker image prune -a    # removes every image not used by a running container
docker builder prune     # clears build cache
```
This does **not** touch volumes, so no project's database/data is at
risk — but it will require re-pulling any image you stop/start later for
a project you're not actively running (including, if you ever stop it,
`oracle-free` itself — re-pulling `gvenzl/oracle-free` is a multi-GB,
multi-minute operation, so don't run `docker image prune -a` while
`oracle-free` is stopped, only while it's running, so its image counts
as "in use").

**Option 3 — volumes** (7.4 GB reclaimable, but this is real data for
whichever stopped containers own those volumes — e.g. the various
`Exited` containers from other projects): review
`docker volume ls` and `docker ps -a` together yourself before removing
any specific volume; this is the one category where "reclaimable"
literally means "a stopped container's actual data," not disposable
cache.

## Update — free space recovered on its own (no deletion by this session)

Checked again at `2026-12-20T14:01Z`: `df -h /` now shows **5.2 GB free**
(up from 1.5 GB). `docker system df` is unchanged (still ~45.4 GB images,
~39 GB reclaimable, same volumes/build-cache) — Docker did not shrink.
Nothing was deleted by this session or reported as deleted by the user
in between. The most likely explanation is macOS's own automatic
purgeable-space reclaim (APFS frees space it was holding for Time
Machine local snapshots, caches, etc. once real pressure appears) —
this is normal OS behavior, not a fix, and the underlying ~50 GB of
reclaimable Docker resources from other projects is still sitting there
unchanged. Free space can drop back under pressure again at any time;
treat 5.2 GB as still tight, not resolved.

Re-checked again at `2026-12-20T14:33Z`, during the Cron/RPO
verification round: **5.9 GB free** (`df -h /`), `docker system df`
essentially unchanged (43.68 GB images / 37.3 GB reclaimable, 7.94 GB
local volumes / 7.42 GB reclaimable, 11.62 GB build cache / 3.77 GB
reclaimable) — still the same other-project Docker bloat identified
earlier, nothing from OracleResilience, nothing deleted, nothing
pruned. Stable in the 5-6 GB band for the last hour of real backup
activity (three real RMAN jobs ran in that window and did not visibly
move this number).

## What this session did NOT do, to stay safe given low free disk

Paused/skipped further disk-intensive verification (a second
fresh-clone test, further `npm install`/`pip install` runs) for the
remainder of this round once this was discovered, to avoid pushing an
already-critical disk situation further. See
`docs/runbooks/18-fresh-clone-reproducibility-2026-12-20.md`-equivalent
notes in the final handover report for what was and wasn't
re-independently verified as a result.
