#!/bin/sh
set -eu

WORKSPACE="${GHDE_WORKSPACE:-/home/student/workspace}"
mkdir -p \
  "$WORKSPACE/exercises" \
  "$WORKSPACE/projects" \
  "$WORKSPACE/exchange" \
  "$WORKSPACE/livrable"

exec ttyd -p 7681 -W bash
