import subprocess
import sys
from pathlib import Path


def test_demo_runs_twice_from_a_clean_directory(tmp_path):
    script = Path(__file__).resolve().parents[1] / "examples" / "run_demo.py"

    def run():
        return subprocess.check_output([sys.executable, str(script)], cwd=tmp_path, text=True)

    output = run()
    assert output == run()
    assert "patient   PASS" in output and "sweep   FAIL" in output and "noise   FAIL" in output
    assert "Registry integrity  PASS   N=3" in output
    assert "Trade-through" in output and "Naive touch" in output
    assert not list(tmp_path.iterdir())
