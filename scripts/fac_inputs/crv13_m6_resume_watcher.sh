#!/usr/bin/env bash
set -e
ROOTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOTDIR"
while pgrep -f "[r]un_crv13_m6_all.sh" >/dev/null; do
  sleep 30
done
bash scripts/fac_inputs/run_crv13_m6_all.sh >> outputs/crv13_m6_jobs_resume.log 2>&1
echo "M6_RESUME_WATCHER_DONE" >> outputs/crv13_m6_jobs_resume.log
