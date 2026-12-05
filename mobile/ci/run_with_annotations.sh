#!/usr/bin/env bash
# Expose a short failure summary in Actions check annotations as well as the log.
set +e
output=$(mktemp)
"$@" >"$output" 2>&1
status=$?
cat "$output"
if [ "$status" -ne 0 ]; then
  # Build tools often interleave thousands of progress lines after the actual error.
  { grep -i -E '(^| )error:|fatal error|BUILD FAILED|FAILURE:|failed:|Exception|^FAIL:|^ERROR:' "$output" | tail -n 25; tail -n 10 "$output"; } | while IFS= read -r line; do
    line=${line//'%'/'%25'}
    line=${line//$'\r'/'%0D'}
    printf '::error::%s\n' "$line"
  done
fi
rm -f "$output"
exit "$status"
