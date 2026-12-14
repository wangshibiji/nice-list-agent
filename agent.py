#!/usr/bin/env python3
"""Nice List Agent — a research-notebook agent that remembers on Archil.

The agent's long-term memory is an Archil disk: every note, todo and report
lives on the disk, so it survives between runs, machines and teammates.
Heavy lifting (digest / search) runs *inside* Archil via ``disk.exec()`` —
a short-lived microVM with the disk mounted at /mnt/archil — so no VM has
to stay open between tool calls.

Commands:
    add     save a note to the disk
    list    list notes on the disk
    search  grep the notebook (runs on Archil)
    ask     answer from your notes, with citations
    digest  build report.md on the disk (runs on Archil)

Backends:
    Archil (default when ARCHIL_API_KEY is set) — real disk + exec.
    Local folder (--local DIR) — same interface, for offline dev/tests.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import textwrap
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

DISK_NAME = os.environ.get("ARCHIL_DISK_NAME", "nice-list-agent")
STOP = set("the a an and or of to in is are was were for on with as by at from "
           "that this it be can will has have not but you your we our they".split())


# ---------------------------------------------------------------- backends
class ArchilBackend:
    """Memory + compute on Archil: disk objects for storage, exec for work."""

    name = "archil"

    def __init__(self):
        import archil  # pip install archil
        archil.configure(
            api_key=os.environ["ARCHIL_API_KEY"],
            region=os.environ.get("ARCHIL_REGION", "aws-us-east-1"),
            timeout=300,
        )
        disk_id = os.environ.get("ARCHIL_DISK_ID")
        if disk_id:
            self.disk = archil.get_disk(disk_id)
        else:
            found = archil.list_disks(name=DISK_NAME)
            self.disk = found[0] if found else archil.create_disk(name=DISK_NAME).disk
        self.where = f"Archil disk {self.disk.id} ({DISK_NAME})"

    def put(self, key: str, text: str) -> None:
        self.disk.put_object(key, text.encode())

    def get(self, key: str) -> str:
        return self.disk.get_object(key).decode()

    def keys(self, prefix: str) -> list[str]:
        return [o.key for o in self.disk.list_objects(prefix).objects]

    def run(self, script: str) -> str:
        """Run a Python script in an Archil microVM with the disk mounted."""
        self.put("_agent_job.py", script)
        res = self.disk.exec("cd /mnt/archil && python3 _agent_job.py")
        if res.exit_code != 0:
            raise RuntimeError(f"Archil exec failed: {res.stderr.strip()}")
        return res.stdout


class LocalBackend:
    """Same interface on a local folder — offline dev and tests only."""

    name = "local"

    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.where = f"local folder {self.root} (dev mode, not Archil)"

    def put(self, key: str, text: str) -> None:
        p = self.root / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def get(self, key: str) -> str:
        return (self.root / key).read_text()

    def keys(self, prefix: str) -> list[str]:
        return sorted(str(p.relative_to(self.root))
                      for p in self.root.rglob("*") if p.is_file()
                      and str(p.relative_to(self.root)).startswith(prefix))

    def run(self, script: str) -> str:
        self.put("_agent_job.py", script)
        r = subprocess.run([sys.executable, "_agent_job.py"], cwd=self.root,
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip())
        return r.stdout


# ------------------------------------------------------------------- logic
def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "note"


def notes(be) -> list[tuple[str, str]]:
    return [(k, be.get(k)) for k in be.keys("notes/") if k.endswith(".md")]


def cmd_add(be, title: str, body: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    key = f"notes/{stamp}-{slug(title)}.md"
    be.put(key, f"# {title}\n\n{body.strip()}\n")
    return f"saved {key} -> {be.where}"


def cmd_list(be) -> str:
    rows = []
    for key, text in notes(be):
        first = text.splitlines()[0].lstrip("# ") if text else key
        rows.append(f"- {first}  ({key}, {len(text.split())} words)")
    return "\n".join(rows) or "notebook is empty — try: add \"Title\" \"...\""


# The digest/search jobs run where the data lives: inside Archil exec,
# with the disk mounted at /mnt/archil (cwd = disk root). The identical
# script runs in local dev mode, so behaviour matches in both.
DIGEST_JOB = textwrap.dedent('''
    import json, re
    from collections import Counter
    from pathlib import Path
    STOP = set(%r.split())
    files = sorted(Path("notes").glob("*.md")) if Path("notes").exists() else []
    words, todos, per_note = Counter(), [], []
    for f in files:
        text = f.read_text()
        title = text.splitlines()[0].lstrip("# ") if text else f.name
        toks = [w for w in re.findall(r"[a-z][a-z0-9-]{2,}", text.lower())
                if w not in STOP]
        words.update(toks)
        found = re.findall(r"(?i)(?:todo|next|follow[- ]?up)[: ]+([^.\\n]+)", text)
        todos += [(title, t.strip()) for t in found]
        per_note.append((title, len(text.split())))
    lines = ["# Notebook digest", "",
             f"{len(files)} notes, {sum(n for _, n in per_note)} words total.", "",
             "## Top topics", ""]
    lines += [f"- {w} ({c})" for w, c in words.most_common(10)] or ["- (none yet)"]
    lines += ["", "## Open follow-ups", ""]
    lines += [f"- [{t}] {x}" for t, x in todos] or ["- none — all clear"]
    lines += ["", "## Notes", ""]
    lines += [f"- {t} — {n} words" for t, n in per_note]
    report = "\\n".join(lines) + "\\n"
    Path("report.md").write_text(report)
    print(report)
''') % " ".join(sorted(STOP))


def cmd_digest(be) -> str:
    out = be.run(DIGEST_JOB)
    return out + f"\n(report.md written on {be.where})"


def cmd_search(be, query: str) -> str:
    hits = []
    for key, text in notes(be):
        for i, line in enumerate(text.splitlines(), 1):
            if query.lower() in line.lower():
                hits.append(f"{key}:{i}: {line.strip()}")
    return "\n".join(hits) or f"no matches for {query!r}"


def cmd_ask(be, question: str) -> str:
    """Extractive QA over the notebook: rank sentences, cite their note."""
    qwords = {w for w in re.findall(r"[a-z0-9]+", question.lower()) if w not in STOP}
    scored = []
    for key, text in notes(be):
        title = text.splitlines()[0].lstrip("# ") if text else key
        for sent in re.split(r"(?<=[.!?])\s+|\n+", text):
            s = sent.strip(" #-*")
            if len(s) < 25:
                continue
            overlap = len(qwords & set(re.findall(r"[a-z0-9]+", s.lower())))
            if overlap:
                scored.append((overlap, s, title))
    if not scored:
        return "Nothing in the notebook answers that yet — add a note first."
    scored.sort(reverse=True)
    out = ["From your notebook:"]
    seen = set()
    for _, s, title in scored:
        if s in seen:
            continue
        seen.add(s)
        out.append(f"- {s}  [{title}]")
        if len(seen) >= 3:
            break
    return "\n".join(out)


# --------------------------------------------------------------------- cli
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--local", metavar="DIR",
                   help="dev mode: use a local folder instead of an Archil disk")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("title"); a.add_argument("body")
    sub.add_parser("list")
    s = sub.add_parser("search"); s.add_argument("query")
    q = sub.add_parser("ask"); q.add_argument("question")
    sub.add_parser("digest")
    args = p.parse_args(argv)

    if args.local:
        be = LocalBackend(args.local)
    elif os.environ.get("ARCHIL_API_KEY"):
        be = ArchilBackend()
    else:
        p.error("set ARCHIL_API_KEY (and ARCHIL_REGION), or pass --local DIR for dev mode")

    print(f"[backend: {be.name} | memory: {be.where}]", file=sys.stderr)
    if args.cmd == "add":
        print(cmd_add(be, args.title, args.body))
    elif args.cmd == "list":
        print(cmd_list(be))
    elif args.cmd == "search":
        print(cmd_search(be, args.query))
    elif args.cmd == "ask":
        print(cmd_ask(be, args.question))
    elif args.cmd == "digest":
        print(cmd_digest(be))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
