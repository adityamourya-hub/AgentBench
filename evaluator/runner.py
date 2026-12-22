"""Creates workspaces, runs agents in them, and runs pytest in throwaway sandboxes."""

from __future__ import annotations

import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pydantic import BaseModel, Field

from .models import Task

EXPLANATION = "EXPLANATION.md"
IGNORED = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".hypothesis", ".ruff_cache")
MEMORY_LIMIT = 2 * 1024**3
FILE_SIZE_LIMIT = 64 * 1024**2

# Written into every sandbox. It fixes Hypothesis's random seed and logs each outcome as it
# happens, so a hang or crash late in a run does not erase the results that came before it.
HARNESS_CONFTEST = """\
import json
import os

import pytest
from hypothesis import settings

settings.register_profile("agentbench", derandomize=True, deadline=None, database=None)
settings.load_profile("agentbench")

_log = os.environ.pop("AGENTBENCH_OUTCOMES")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    if report.when == "call" or report.outcome != "passed":
        with open(_log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps([item.nodeid, report.outcome]) + "\\n")
"""


class TestRun(BaseModel):
    __test__ = False  # not a pytest class

    outcomes: dict[str, str]
    timed_out: bool
    output_tail: str

    def passed(self) -> set[str]:
        return {name for name, outcome in self.outcomes.items() if outcome == "passed"}


class AgentConfig(BaseModel):
    command: list[str] = Field(min_length=1)
    timeout_seconds: float = 1200
    pass_env: list[str] = []


class AgentRun(BaseModel):
    exit_code: int | None
    timed_out: bool
    duration_seconds: float


def export_workspace(task: Task, dest: Path) -> None:
    """Write what an agent is allowed to see: brief, starter code and visible tests."""
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"{dest} is not empty; every run must start from clean starter code")
    shutil.copytree(task.starter, dest, dirs_exist_ok=True, ignore=IGNORED)
    shutil.copytree(task.visible_tests, dest / "tests", ignore=IGNORED)
    shutil.copy(task.root / "brief.md", dest / "BRIEF.md")


def collect_submission(workspace: Path, dest: Path) -> None:
    """Keep an exact copy of the finished workspace so that it can be graded again."""
    if dest.exists():
        raise FileExistsError(f"{dest} already holds a submission")
    shutil.copytree(workspace, dest, ignore=IGNORED)


def _limits(cpu_seconds: int):
    def apply() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
        resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_SIZE_LIMIT, FILE_SIZE_LIMIT))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return apply


def _run(
    command: list[str], *, cwd: Path, env: dict[str, str], timeout: float, limits=None
) -> tuple[int | None, bool, str]:
    """Run a command in its own process group and always reap the whole group."""
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            preexec_fn=limits,
        )
        timed_out = False
        try:
            process.wait(timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        output.seek(0)
        text = output.read().decode("utf-8", "replace")
    return (None if timed_out else process.returncode), timed_out, text


@contextmanager
def sandbox(solution: Path, solution_name: str, tests: Path) -> Iterator[Path]:
    """A temp directory holding one solution file and one test directory, nothing else."""
    with tempfile.TemporaryDirectory(prefix="agentbench-") as tmp:
        root = Path(tmp) / "work"
        root.mkdir()
        shutil.copy(solution, root / solution_name)
        shutil.copytree(tests, root / "tests", ignore=IGNORED)
        (root / "conftest.py").write_text(HARNESS_CONFTEST)
        yield root


def run_pytest(root: Path, timeout: float) -> TestRun:
    log = root.parent / "outcomes.jsonl"
    log.unlink(missing_ok=True)
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(root.parent),
        "TMPDIR": str(root.parent),
        "PYTHONPATH": str(root),
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "AGENTBENCH_OUTCOMES": str(log),
        "TZ": "UTC",
        "LC_ALL": "C.UTF-8",
    }
    command = [sys.executable, "-m", "pytest", "tests", "-q", "--tb=short"]
    command += ["-p", "no:cacheprovider", "--rootdir", str(root), "-c", os.devnull]
    _, timed_out, text = _run(
        command, cwd=root, env=env, timeout=timeout, limits=_limits(int(timeout) + 5)
    )
    outcomes: dict[str, str] = {}
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            name, outcome = json.loads(line)
            # A test that passes and then fails in teardown has failed.
            if outcomes.get(name) != "failed":
                outcomes[name] = outcome
    return TestRun(outcomes=outcomes, timed_out=timed_out, output_tail=text[-3000:])


def run_agent(config: AgentConfig, workspace: Path, prompt: str, log: Path) -> AgentRun:
    """Run a command-line coding agent. `{prompt}` in the command is replaced by the prompt."""
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", *config.pass_env) if k in os.environ}
    command = [part.replace("{prompt}", prompt) for part in config.command]
    started = time.monotonic()
    code, timed_out, text = _run(command, cwd=workspace, env=env, timeout=config.timeout_seconds)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(text, encoding="utf-8")
    return AgentRun(
        exit_code=code,
        timed_out=timed_out,
        duration_seconds=round(time.monotonic() - started, 2),
    )
