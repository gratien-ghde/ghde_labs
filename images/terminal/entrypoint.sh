#!/bin/bash
set -eu

WORKSPACE="${GHDE_WORKSPACE:-/home/student/workspace}"
# Create the workspace in the writable container layer, not in the image.
# Never remove or recreate it on restart: participant data must survive stops.
mkdir -p "$WORKSPACE/exercises" "$WORKSPACE/projects" "$WORKSPACE/exchange" "$WORKSPACE/livrable"

# Both processes run as student. If either fails, fail the workstation rather
# than report a healthy terminal with a missing editor.
python3 -I /opt/ghde/editor/server.py &
editor_pid=$!
ttyd -p 7681 -W bash &
terminal_pid=$!
cleanup() {
  trap - TERM INT EXIT
  kill "$editor_pid" "$terminal_pid" 2>/dev/null || true
  wait "$editor_pid" "$terminal_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
set +e
wait -n "$editor_pid" "$terminal_pid"
status=$?
set -e
exit "$status"
