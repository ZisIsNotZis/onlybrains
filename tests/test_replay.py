"""A changed injection must stop replay before scoring or making a request."""
import subprocess
import sys
from pathlib import Path


def test_replay_rejects_changed_prompt(tmp_path):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    # Isolate the frozen runners' module-level budget changes from other tests.
    code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import ob_replay as replay
original = replay.load

def changed(archive, suffix):
    records = original(archive, suffix)
    if suffix == '.jsonl':
        for rows in records.values():
            rows[0]['messages'] = []
    return records

replay.load = changed
replay.replay(Path(sys.argv[2]))
"""
    result = subprocess.run([sys.executable, "-c", code, str(scripts), str(tmp_path)],
                            capture_output=True, text=True)
    assert result.returncode != 0
    assert "ValueError: Replay mismatch:" in result.stderr
    assert ".jsonl" in result.stderr
