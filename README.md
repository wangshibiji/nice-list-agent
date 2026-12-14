# Nice List Agent 🎄

A research-notebook agent that **remembers on an [Archil](https://archil.com) disk**
and **thinks in Archil `exec` microVMs** — built for the
[Archil Holiday Hackathon](https://archil.com/holiday-hackathon).

Most agents forget everything when the process exits. This one keeps its
whole notebook — notes, follow-ups, reports — on a persistent Archil disk,
so it survives between runs, machines and teammates. When it needs to do
real work (digest, analysis), it doesn't keep a VM open: each job is one
`disk.exec()` call, a short-lived microVM with the disk mounted at
`/mnt/archil`, which shuts down when the job is done.

## How it uses Archil

| Agent need | Archil primitive |
|---|---|
| Long-term memory (notes, reports) | Disk object API — `put_object` / `get_object` / `list_objects` |
| Compute where the data lives | `disk.exec()` — serverless microVM, disk pre-mounted |
| Persistence across sessions | The disk outlives every process; reopen it by name/id |

## Run it

```bash
pip install -r requirements.txt
export ARCHIL_API_KEY=...          # from console.archil.com
export ARCHIL_REGION=aws-us-east-1

python3 agent.py add "Archil disks" "Disks keep agent files between calls. TODO: benchmark exec latency."
python3 agent.py add "Sandbox notes" "Sandboxes are persistent microVMs. Next: mount the notebook disk."
python3 agent.py list
python3 agent.py search benchmark
python3 agent.py ask "how do disks help agents between calls?"
python3 agent.py digest            # runs on Archil, writes report.md to the disk
```

First run creates a disk named `nice-list-agent` (override with
`ARCHIL_DISK_NAME`, or pin one with `ARCHIL_DISK_ID`); later runs reopen it,
so your notebook is still there.

Offline dev / tests (same interface, local folder instead of a disk):

```bash
python3 agent.py --local ./notebook add "Hello" "First note. TODO: ship it."
python3 agent.py --local ./notebook digest
python3 -m pytest tests/ -q
```

## Commands

- `add <title> <body>` — save a note to the disk (timestamped markdown)
- `list` — list notes with word counts
- `search <query>` — grep the notebook
- `ask <question>` — extractive answer from your notes, with citations
- `digest` — topics + open follow-ups, computed on Archil, saved as `report.md` on the disk

## Why

Agents need memory that outlives the sandbox and compute that doesn't need
a babysat VM. Archil gives both in one primitive: a disk you can also
execute against. This notebook is the smallest useful proof — ~250 lines,
no framework, no LLM key required.
