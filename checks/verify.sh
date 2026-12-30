#!/bin/bash
set -euo pipefail
work="$(mktemp -d)"
mkdir -p "$work/input" "$work/db" .work/results
chmod 755 "$work"
sudo chown 65534:65534 "$work/input" "$work/db" .work/results
isolate=(docker run --rm --cap-drop ALL --security-opt no-new-privileges --user 65534 --read-only --tmpfs /tmp:rw,noexec,nosuid,size=1g --memory 4g --cpus 2 --pids-limit 96)
# Signature acquisition has no access to catalog inputs or Actions credentials.
"${isolate[@]}" -v "$work/db:/db" fc-verify sh -ec '
  printf "DatabaseDirectory /db\nDatabaseMirror database.clamav.net\nDatabaseOwner nobody\n" >/tmp/fresh.conf
  freshclam --config-file=/tmp/fresh.conf
  # Local control signature for a harmless string, confined to this job.
  printf "FontCommons verification control" >/tmp/control
  printf "%s:%s:FontCommons.Control\n" "$(md5sum /tmp/control | cut -c1-32)" "$(wc -c </tmp/control)" >/db/control.hdb
'
fetch_options=(-v "$work/input:/repo/.work/input")
scan_options=(-v "$work/input:/repo/.work/input:ro")
fetch_args=()
if [[ "${1:-}" == --review ]]; then
  test -f .work/changed.json
  selection=(-v "$PWD/.work/changed.json:/repo/.work/changed.json:ro")
  fetch_options+=("${selection[@]}")
  scan_options+=("${selection[@]}")
  fetch_args+=(--review)
elif [[ "${1:-}" == --cache && "${GITHUB_EVENT_NAME:-}" == push && -f .work/cache/packages.zip ]]; then
  "${isolate[@]}" --network none -v "$work/db:/db:ro" \
    -v "$PWD/.work/cache/packages.zip:/repo/.work/packages.zip:ro" \
    -v "$PWD/.work/results:/repo/.work/results" fc-verify python3 -m checks.cache
  fetch_options+=(-v "$PWD/.work/results/hits.json:/repo/.work/hits.json:ro")
  scan_options+=(-v "$PWD/.work/results/reused.json:/repo/.work/reused.json:ro")
fi
"${isolate[@]}" "${fetch_options[@]}" fc-verify python3 -m checks.fetch "${fetch_args[@]}"
"${isolate[@]}" --network none "${scan_options[@]}" -e GITHUB_SHA -v "$work/db:/db:ro" \
  -v "$PWD/.work/results:/repo/.work/results" fc-verify sh -ec '
  clamd --config-file=checks/clamd.conf &
  for i in $(seq 1 100); do
    if [ -S /tmp/clamd.sock ]; then break; fi
    sleep 1
  done
  clamdscan -c checks/clamd.conf --ping=5
  printf "FontCommons verification control" >/tmp/control
  status=0
  clamdscan -c checks/clamd.conf /tmp/control >/tmp/verdict || status=$?
  test "$status" = 1 && grep -q "FontCommons.Control.*FOUND" /tmp/verdict || exit 1
  printf "clean control file" >/tmp/clean
  clamdscan -c checks/clamd.conf /tmp/clean
  python3 -m checks.scan "$@"
' sh "$@"
