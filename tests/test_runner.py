import sys
import time

import pytest

from evaluator.runner import AgentConfig, export_workspace, run_agent, run_pytest, sandbox


def test_workspace_shows_only_what_an_agent_may_see(workspace):
    names = {p.relative_to(workspace).as_posix() for p in workspace.rglob("*") if p.is_file()}
    assert names == {"BRIEF.md", "retrieval_metrics.py", "tests/test_retrieval_metrics.py"}


def test_workspace_must_start_empty(task, workspace):
    with pytest.raises(FileExistsError):
        export_workspace(task, workspace)


def test_a_hang_keeps_earlier_results_and_kills_children(tmp_path):
    marker = tmp_path / "still_alive"
    (tmp_path / "s.py").write_text("")
    tests = tmp_path / "t"
    tests.mkdir()
    child = f"import time; time.sleep(4); open({str(marker)!r}, 'w')"
    (tests / "test_hang.py").write_text(
        "import subprocess, sys, time\n"
        "def test_first():\n    pass\n"
        f"def test_hang():\n    subprocess.Popen([sys.executable, '-c', {child!r}])\n"
        "    time.sleep(60)\n"
    )
    with sandbox(tmp_path / "s.py", "s.py", tests) as root:
        run = run_pytest(root, timeout=2.5)
    assert run.timed_out
    assert run.outcomes == {"tests/test_hang.py::test_first": "passed"}
    time.sleep(3)
    assert not marker.exists()


def test_secrets_are_not_visible_to_submissions(tmp_path, monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "secret")
    (tmp_path / "s.py").write_text("")
    tests = tmp_path / "t"
    tests.mkdir()
    (tests / "test_env.py").write_text(
        "import os\ndef test_env():\n    assert 'SOME_API_KEY' not in os.environ\n"
    )
    with sandbox(tmp_path / "s.py", "s.py", tests) as root:
        assert run_pytest(root, timeout=30).passed()


def test_run_agent_passes_the_prompt_and_logs_output(tmp_path):
    config = AgentConfig(
        command=[sys.executable, "-c", "import sys; print(sys.argv[1])", "{prompt}"]
    )
    outcome = run_agent(config, tmp_path, "hello; $(world)", tmp_path / "logs" / "a.log")
    assert outcome.exit_code == 0
    assert (tmp_path / "logs" / "a.log").read_text() == "hello; $(world)\n"


def test_run_agent_times_out(tmp_path):
    config = AgentConfig(command=[sys.executable, "-c", "input"], timeout_seconds=0.01)
    outcome = run_agent(config, tmp_path, "", tmp_path / "a.log")
    assert outcome.timed_out and outcome.exit_code is None
