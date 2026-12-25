#!/usr/bin/env bash
# autopush.sh — consistently commit + push the MonoClaw repo.
# Added 2026-12-24. Runs from the autopush.timer every 30m (and can be run by hand).
# Safe-by-design: only commits if there are real changes, rebases before pushing to
# avoid divergence, never force-pushes, logs everything, and respects .gitignore
# (which now excludes *.sqlite / credentials / keys / migration backups).
set -uo pipefail

REPO="${AUTOPUSH_REPO:-/root/MonoClaw}"
BRANCH="${AUTOPUSH_BRANCH:-main}"
REMOTE="${AUTOPUSH_REMOTE:-origin}"
LOG="${AUTOPUSH_LOG:-$REPO/scripts/autopush.log}"

log() { echo "$(date -u '+%Y-%m-%dT%H:%M:%SZ') $*" | tee -a "$LOG"; }

cd "$REPO" 2>/dev/null || { log "ERROR: repo $REPO missing"; exit 1; }

# off-switch
if [ "${AUTOPUSH_ENABLED:-1}" = "0" ]; then log "disabled via AUTOPUSH_ENABLED=0"; exit 0; fi

# don't commit Night Sweep's half-finished edits before its doctor gate has checked them
if pgrep -f '^(/usr/bin/env )?bash .*nightsweep/nightsweep\.sh' >/dev/null 2>&1; then log "skip: night sweep in progress"; exit 0; fi

# only act on the expected branch (don't auto-push a detached/feature state)
cur="$(git branch --show-current 2>/dev/null)"
if [ "$cur" != "$BRANCH" ]; then
  log "skip: on '$cur', expected '$BRANCH'"; exit 0
fi

# nothing to do locally? (we STILL fetch+rebase below so peer commits pull in — bidirectional sync)
if [ -z "$(git status --porcelain 2>/dev/null)" ]; then
  ahead="$(git rev-list --count "@{u}..HEAD" 2>/dev/null || echo 0)"
  if [ "${ahead:-0}" -gt 0 ]; then
    log "no working changes; $ahead unpushed commit(s) — will push after pulling"
  else
    log "clean working tree — pulling peer changes"
  fi
else
  n="$(git status --porcelain | wc -l | tr -d ' ')"
  git add -A
  # commit message: summarise top-level dirs touched
  dirs="$(git diff --cached --name-only | awk -F/ '{print $1}' | sort -u | head -8 | paste -sd, -)"
  msg="chore(autopush): $n change(s) [$dirs]"
  if git commit -q -m "$msg" 2>>"$LOG"; then
    log "committed: $msg"
  else
    log "commit produced nothing (all ignored?)"
  fi
fi

# integrate remote first (never clobber), then push
GIT_TERMINAL_PROMPT=0 git fetch -q "$REMOTE" "$BRANCH" 2>>"$LOG" || log "WARN: fetch failed"
# Guard: stash any stray unstaged changes (e.g. transient files) so rebase can't refuse.
STASHED=0
if ! git diff --quiet || ! git diff --cached --quiet; then
  if git stash push -q -u -m autopush-prerebase 2>>"$LOG"; then STASHED=1; fi
fi
if ! GIT_TERMINAL_PROMPT=0 git rebase -q "$REMOTE/$BRANCH" 2>>"$LOG"; then
  log "WARN: rebase conflict — aborting rebase, leaving commits local for human review"
  git rebase --abort 2>/dev/null
  [ "$STASHED" = 1 ] && git stash pop -q 2>/dev/null
  exit 2
fi
[ "$STASHED" = 1 ] && git stash pop -q 2>/dev/null

# Only push if we actually have commits ahead of the remote (avoids noisy failures on pure-pull runs)
ahead_now="$(git rev-list --count "@{u}..HEAD" 2>/dev/null || echo 0)"
if [ "${ahead_now:-0}" -gt 0 ]; then
  if GIT_TERMINAL_PROMPT=0 git push -q "$REMOTE" "$BRANCH" 2>>"$LOG"; then
    log "pushed to $REMOTE/$BRANCH ($(git rev-parse --short HEAD))"
  else
    log "ERROR: push failed"; exit 3
  fi
else
  log "in sync with $REMOTE/$BRANCH ($(git rev-parse --short HEAD)); nothing to push"
fi
