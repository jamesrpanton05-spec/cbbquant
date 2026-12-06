#!/usr/bin/env bash
# Push the current commit to main, surviving concurrent pushes from other jobs.
# Up to 10 attempts with jittered backoff; rebase conflicts are aborted and retried on a fresh pull.
# Exits non-zero only if every attempt failed, so the watchdog can retry the whole job.
set -u
for i in $(seq 1 10); do
  if git pull -q --rebase --autostash origin main 2>/tmp/pull.err; then
    git push -q origin HEAD:main 2>/tmp/push.err && { echo "pushed (attempt $i)"; exit 0; }
  else
    git rebase --abort 2>/dev/null || true
    echo "rebase failed (attempt $i): $(head -c 300 /tmp/pull.err)"
  fi
  sleep $(( (RANDOM % 15) + 5 * i ))
done
echo "::error::push failed after 10 attempts: $(head -c 300 /tmp/push.err 2>/dev/null)"
exit 1
