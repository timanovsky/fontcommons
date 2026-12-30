#!/bin/bash
set -euo pipefail
work="$(mktemp -d)"
mkdir -p "$work/input" "$work/db" .work/results
chmod 755 "$work"
sudo chown 65534:65534 "$work/input" "$work/db" .work/results
isolate=(docker run --rm --cap-drop ALL --security-opt no-new-privileges --user 65534 --read-only --tmpfs /tmp:rw,noexec,nosuid,size=1g --memory 4g --cpus 2 --pids-limit 96)
"${isolate[@]}" -v "$work/input:/repo/.work/input" fc-verify python3 -m checks.fetch
# Signature acquisition has no access to catalog inputs or Actions credentials.
"${isolate[@]}" -v "$work/db:/db" fc-verify sh -ec '
  printf "DatabaseDirectory /db\nDatabaseMirror database.clamav.net\nDatabaseOwner nobody\n" >/tmp/fresh.conf
  freshclam --config-file=/tmp/fresh.conf
'
"${isolate[@]}" --network none -e GITHUB_SHA -v "$work/db:/db:ro" \
  -v "$work/input:/repo/.work/input:ro" -v "$PWD/.work/results:/repo/.work/results" fc-verify sh -ec '
  clamd --config-file=checks/clamd.conf &
  for i in $(seq 1 100); do
    if [ -S /tmp/clamd.sock ]; then break; fi
    sleep 1
  done
  clamdscan -c checks/clamd.conf --ping=5
  python3 -m checks.scan
'
