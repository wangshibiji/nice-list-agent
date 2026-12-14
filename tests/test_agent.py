import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import agent


def backend(tmp_path):
    return agent.LocalBackend(str(tmp_path))


def test_add_list_search_ask_digest(tmp_path):
    be = backend(tmp_path)
    agent.cmd_add(be, "Archil disks", "Archil disks keep agent files between "
                  "calls. TODO: benchmark exec latency on the disk.")
    agent.cmd_add(be, "Sandbox notes", "Sandboxes are persistent microVMs "
                  "for agents. Next: try mounting the notebook disk.")
    listing = agent.cmd_list(be)
    assert "Archil disks" in listing and "Sandbox notes" in listing
    assert "benchmark" in agent.cmd_search(be, "benchmark")
    answer = agent.cmd_ask(be, "how do disks help agents between calls?")
    assert "keep agent files between calls" in answer
    digest = agent.cmd_digest(be)
    assert "2 notes" in digest and "benchmark exec latency" in digest
    assert (tmp_path / "report.md").exists()
