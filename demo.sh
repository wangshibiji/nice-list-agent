#!/usr/bin/env bash
# Demo: with ARCHIL_API_KEY set this runs against a real Archil disk;
# without it, it falls back to a local folder so anyone can try it.
set -e
cd "$(dirname "$0")"
if [ -n "$ARCHIL_API_KEY" ]; then RUN="python3 agent.py"; else RUN="python3 agent.py --local ./notebook"; fi
$RUN add "Archil disks" "Archil disks keep agent files between calls, so the notebook survives restarts. TODO: benchmark exec latency on the disk."
$RUN add "Holiday hackathon plan" "Entry needs a public repo, a demo video and an X post. Next: record the demo and post before the deadline."
$RUN list
$RUN ask "how do disks help agents between calls?"
$RUN digest
