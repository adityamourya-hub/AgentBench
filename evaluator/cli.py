"""Command line entry point: `agentbench <command>`."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import yaml

from .grader import BenchmarkError, TaskGrader
from .models import Task, load_tasks
from .report import render
from .runner import AgentConfig, collect_submission, export_workspace, run_agent
from .store import ResultStore
from .validate import validate_task

PROMPT = (
    "Read BRIEF.md in the current directory and complete the task it describes. "
    "Work only inside this directory and do not use the network."
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agentbench", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list tasks")
    p = sub.add_parser("validate", help="check that the tasks themselves are sound")
    p.add_argument("tasks", nargs="*")
    p = sub.add_parser("export", help="write the workspace an agent starts from")
    p.add_argument("task")
    p.add_argument("dest", type=Path)
    p = sub.add_parser("submit", help="store a finished workspace and grade it")
    p.add_argument("task")
    p.add_argument("workspace", type=Path)
    p.add_argument("--agent", required=True)
    p = sub.add_parser("run", help="run a configured agent on one task and grade the result")
    p.add_argument("task")
    p.add_argument("--agent", required=True, help="name in agents.yaml")
    p = sub.add_parser("grade", help="grade stored submissions again")
    p.add_argument("--check", action="store_true", help="fail if a stored score changes")
    sub.add_parser("report", help="write results/REPORT.md")
    return parser


class App:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.tasks = load_tasks(root / "tasks")
        if not self.tasks:
            raise SystemExit(f"no tasks found in {root / 'tasks'}")
        self.submissions = root / "results" / "submissions"

    @property
    def store(self) -> ResultStore:
        return ResultStore(self.root / "results" / "results.sqlite")

    def task(self, task_id: str) -> Task:
        try:
            return self.tasks[task_id]
        except KeyError:
            raise SystemExit(f"unknown task {task_id!r}; have {', '.join(self.tasks)}") from None

    def destination(self, agent: str, task: Task) -> Path:
        if not agent.replace("-", "").replace("_", "").replace(".", "").isalnum():
            raise SystemExit("agent names may use letters, digits, '.', '_' and '-'")
        return self.submissions / agent / task.id

    def validate(self, names: list[str]) -> int:
        failed = False
        for task in [self.task(n) for n in names] or self.tasks.values():
            problems = validate_task(task)
            failed |= bool(problems)
            print(f"{'FAIL' if problems else 'ok  '} {task.id}")
            for problem in problems:
                print(f"     - {problem}")
        return int(failed)

    def submit(self, task: Task, workspace: Path, agent: str) -> int:
        dest = self.destination(agent, task)
        collect_submission(workspace, dest)
        self._print(result := TaskGrader(task).grade(dest, agent))
        self.store.save(result)
        return 0

    def run(self, task: Task, agent: str) -> int:
        path = self.root / "agents.yaml"
        config = yaml.safe_load(path.read_text())
        if agent not in config:
            raise SystemExit(f"unknown agent {agent!r}; have {', '.join(config)}")
        if self.destination(agent, task).exists():
            raise SystemExit(f"{agent} already has a stored submission for {task.id}")
        with tempfile.TemporaryDirectory(prefix="agentbench-run-") as tmp:
            workspace = Path(tmp) / task.id
            export_workspace(task, workspace)
            log = self.root / "results" / "logs" / f"{agent}-{task.id}.log"
            outcome = run_agent(AgentConfig(**config[agent]), workspace, PROMPT, log)
            print(f"agent finished: {outcome.model_dump_json()}; log: {log}")
            if outcome.exit_code != 0:
                # An agent that never ran properly is not a zero-scoring submission.
                print("not graded: the agent did not exit cleanly", file=sys.stderr)
                return 1
            return self.submit(task, workspace, agent)

    def grade(self, check: bool) -> int:
        previous = {(r.task_id, r.agent): r for r in self.store.latest()}
        changed = 0
        for task in self.tasks.values():
            paths = sorted(self.submissions.glob(f"*/{task.id}"))
            grader = TaskGrader(task) if paths else None
            for path in paths:
                agent = path.parent.name
                result = grader.grade(path, agent)
                self._print(result)
                if not check:
                    self.store.save(result)
                elif result != previous.get((task.id, agent)):
                    changed += 1
                    print("  differs from the stored result", file=sys.stderr)
        return int(changed > 0)

    def report(self) -> int:
        path = self.root / "results" / "REPORT.md"
        path.write_text(render(self.store.latest(), self.tasks), encoding="utf-8")
        print(path)
        return 0

    @staticmethod
    def _print(result) -> None:
        verdict = "resolved" if result.resolved else "NOT resolved"
        print(
            f"{result.task_id} / {result.agent}: {result.score:.1f}/{result.available:g}, {verdict}"
        )


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    app = App(args.root.resolve())
    try:
        match args.command:
            case "list":
                for task in app.tasks.values():
                    print(f"{task.id:28} {task.rubric.title}")
                return 0
            case "validate":
                return app.validate(args.tasks)
            case "export":
                export_workspace(app.task(args.task), args.dest)
                return 0
            case "submit":
                return app.submit(app.task(args.task), args.workspace, args.agent)
            case "run":
                return app.run(app.task(args.task), args.agent)
            case "grade":
                return app.grade(args.check)
            case _:
                return app.report()
    except (BenchmarkError, FileExistsError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
