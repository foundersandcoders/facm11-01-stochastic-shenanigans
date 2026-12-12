"""MutationRunner: does each test fail when the code it covers breaks?

The default, StrykerRunner, runs StrykerJS on the given source files and reduces
its large JSON report to what the agent needs: the mutants that survived (no test
failed) or that no test covered, with file, line, mutator and replacement.

Runs are slow (minutes), so the factory caches them (harness/adapters/__init__.py).
The key is the *contents* of everything that can change the result: the mutated
files, every test file, the Stryker config and the lockfile. Edit any of them and
the next run is fresh. A failed run raises, so it is never cached.
"""

import hashlib
import json
import os
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

from dotenv import dotenv_values

from harness.shell import clean_env

HARNESS_DOTENV = Path(__file__).parents[2] / ".env"  # what load_dotenv() reads at start-up

REPORT = Path("reports") / "mutation" / "mutation.json"
TIMEOUT = 1800  # seconds
CONFIGS = ("stryker.config.json", "stryker.config.js", "stryker.config.mjs", "stryker.conf.json", "stryker.conf.js")
LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb")
TEST_MARKERS = (".test.", ".spec.")
SKIPPED_DIRS = {"node_modules", ".git", "dist", "coverage", "reports", ".stryker-tmp"}
NOT_KILLED = ("Survived", "NoCoverage")


class MutationRunError(RuntimeError):
    pass


@dataclass(frozen=True)
class Survivor:
    file: str
    line: int
    mutator: str
    replacement: str
    status: str  # "Survived" (tests ran, none failed) or "NoCoverage" (no test ran it)


@dataclass
class MutationReport:
    files: list
    killed: int = 0
    survived: int = 0
    no_coverage: int = 0
    timeout: int = 0
    errors: int = 0
    survivors: list = field(default_factory=list)

    @property
    def score(self):
        """Killed (and timed out) as a share of mutants that tests could reach or not."""
        detected = self.killed + self.timeout
        total = detected + self.survived + self.no_coverage
        return round(100 * detected / total, 1) if total else None

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        data["survivors"] = [Survivor(**s) for s in data.get("survivors", [])]
        return cls(**data)

    def render(self):
        """Markdown for the agent: the score, then one line per survivor."""
        score = "n/a" if self.score is None else f"{self.score}%"
        lines = [
            f"Mutation score {score} on {', '.join(self.files)}: {self.killed} killed, {self.timeout} timed out, "
            f"{self.survived} survived, {self.no_coverage} not covered, {self.errors} errors."
        ]
        if not self.survivors:
            lines.append("No surviving mutants: every change Stryker made was caught by a test.")
        for s in self.survivors:
            what = "survived" if s.status == "Survived" else "not covered by any test"
            replacement = " ".join(s.replacement.split())[:120]
            lines.append(f"- {s.file}:{s.line} {s.mutator} -> `{replacement}` ({what})")
        return "\n".join(lines)


def reduce_report(data, files):
    """Stryker's mutation-testing-report-schema JSON -> MutationReport."""
    report = MutationReport(files=list(files))
    for path, entry in sorted((data.get("files") or {}).items()):
        for mutant in entry.get("mutants", []):
            status = mutant.get("status")
            if status == "Killed":
                report.killed += 1
            elif status == "Timeout":
                report.timeout += 1
            elif status in ("RuntimeError", "CompileError"):
                report.errors += 1
            elif status in NOT_KILLED:
                if status == "Survived":
                    report.survived += 1
                else:
                    report.no_coverage += 1
                start = (mutant.get("location") or {}).get("start") or {}
                report.survivors.append(
                    Survivor(path, int(start.get("line", 0)), mutant.get("mutatorName", "?"), mutant.get("replacement", ""), status)
                )
    report.survivors.sort(key=lambda s: (s.file, s.line, s.mutator))
    return report


class MutationRunner(Protocol):
    name: str
    version: str

    def run(self, repo: Path, files: list[str]) -> MutationReport: ...


def _harness_env_names():
    return set(dotenv_values(HARNESS_DOTENV)) if HARNESS_DOTENV.is_file() else set()


def _run_command(args, cwd, timeout):
    """Run a command with the bash tool's scrubbed environment. Returns (output, exit code)."""
    try:
        process = subprocess.run(
            args, cwd=cwd, env=clean_env(dict(os.environ), Path(cwd), hide=_harness_env_names()), stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        raise MutationRunError(f"stryker did not finish within {timeout}s") from None
    except OSError as exc:
        raise MutationRunError(f"could not start {args[0]}: {exc}") from None
    return (process.stdout or "") + (process.stderr or ""), process.returncode


class StrykerRunner:
    name = "stryker"
    version = "1"

    def __init__(self, run_command=_run_command, timeout=TIMEOUT):
        self._run_command = run_command
        self._timeout = timeout

    def run(self, repo, files):
        repo = Path(repo)
        report_path = repo / REPORT
        report_path.unlink(missing_ok=True)  # never read a previous run's report
        args = ["npx", "stryker", "run", "--mutate", ",".join(files), "--reporters", "json"]
        output, code = self._run_command(args, repo, self._timeout)
        if not report_path.is_file():
            tail = "\n".join(output.strip().splitlines()[-15:])
            raise MutationRunError(f"stryker exited with code {code} and wrote no report:\n{tail}")
        try:
            data = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise MutationRunError(f"could not read {REPORT}: {exc}") from None
        return reduce_report(data, files)


# --- cache key: the contents of everything that can change the result -------------------

def _test_files(repo):
    for path in repo.rglob("*"):
        if path.is_file() and not SKIPPED_DIRS.intersection(path.relative_to(repo).parts):
            if any(marker in path.name for marker in TEST_MARKERS):
                yield path


def key_inputs(method, args, kwargs):
    """{"files": [...], "digest": sha256} over the mutated files, every test file,
    the Stryker config and the lockfile."""
    repo = Path(kwargs.get("repo") or args[0])
    files = list(kwargs.get("files") or args[1])
    paths = {repo / f for f in files}
    paths |= set(_test_files(repo))
    paths |= {repo / name for name in CONFIGS + LOCKFILES if (repo / name).is_file()}
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(repo)).encode() + b"\0")
        try:
            digest.update(path.read_bytes())
        except OSError:
            digest.update(b"<missing>")
        digest.update(b"\0")
    return {"repo": repo.name, "files": sorted(files), "digest": digest.hexdigest()}
