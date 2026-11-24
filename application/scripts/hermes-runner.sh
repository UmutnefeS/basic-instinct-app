#!/bin/bash
cd "$HOME/src/basic-instinct" || exit 1
mkdir -p jobs
python3 scripts/hermes-web-worker.py >> jobs/hermes-web-worker.log 2>&1 &
web_pid=$!
trap 'kill "$web_pid" 2>/dev/null; exit' TERM INT EXIT
while true; do
  for q in jobs/job-*.md; do
    [ -e "$q" ] || continue
    id=$(basename "$q" .md)
    if [ ! -e "jobs/$id.started" ]; then
      touch "jobs/$id.started"
      SEL=$(python3 scripts/selected-hermes-args.py 2>/dev/null)
      mkdir -p "$HOME/hermes-work/$id"
      ( cd "$HOME/hermes-work/$id" && "$HOME/.local/bin/hermes" chat --quiet --query-file "$HOME/src/basic-instinct/jobs/$id.md" --oneshot $SEL --max-turns 60 --run-budget 1200 > "$HOME/src/basic-instinct/jobs/$id.tmp" 2>&1; status=$?; python3 "$HOME/src/basic-instinct/scripts/hermes-finalize.py" "$id" "$status"; mv "$HOME/src/basic-instinct/jobs/$id.tmp" "$HOME/src/basic-instinct/jobs/$id.result" )
    fi
  done
  sleep 5
done
