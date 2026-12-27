#!/usr/bin/env bash
# One publisher pass every 5 minutes for up to LOOP_MIN minutes.
# GitHub silently drops scheduled runs under load (it did repeatedly on 2026-12-06),
# so a single run now stays alive and keeps checking instead of relying on cron cadence.
set -u
LOOP_MIN=${LOOP_MIN:-50}; STEP=${STEP:-300}; DRY=${DRY:-}
git config user.name "cbbquant-bot"; git config user.email "business@cbbquant.com"
end=$(( $(date +%s) + LOOP_MIN*60 )); rendered=${RENDERER_READY:-0}; : > /tmp/all.jsonl
while :; do
  git pull -q --rebase origin main || true
  AUTO=$(python3 -c "import json;print(json.load(open('social/config.json'))['instagram'].get('auto_publish',False))")
  if [ "$AUTO" = "True" ]; then
    n=$(python3 social/regen.py check | sed -n 's/^n=//p' | tail -1); n=${n:-0}
    if [ "$n" != "0" ]; then
      # normally installed by the workflow; installed here if that step failed, and tried again next pass if this fails too
      if python3 -c "import playwright, PIL, numpy, scipy" 2>/dev/null && [ $rendered = 1 ]; then :; else
        pip install -q playwright==1.48.0 pillow numpy scipy && python3 -m playwright install --with-deps chromium >/dev/null && rendered=1
      fi
      python3 social/regen.py run
      git add social/posts; git diff --cached --quiet || { git commit -qm "Regenerate picks after line moves"; bash tools/push.sh; }
    fi
    python3 social/instagram.py run-due $DRY | tee /tmp/r.json || true
    cat /tmp/r.json >> /tmp/all.jsonl; echo >> /tmp/all.jsonl
    python3 pipeline/desk.py >/dev/null 2>&1 || true      # website Data Desk mirrors what was just published
    git add social/posts data/news/desk.json news/d; git diff --cached --quiet || { git commit -qm "Publish log + Data Desk"; bash tools/push.sh; }
  else echo "auto_publish is off"; fi
  [ $(( $(date +%s) + STEP )) -lt $end ] || break
  sleep $STEP
done
