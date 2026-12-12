"""MutationRunner / StrykerRunner and the mutation_report tool (no real Stryker run)."""

import json

import pytest

from harness import adapters
from harness.adapters.mutation import (
    REPORT,
    MutationReport,
    MutationRunError,
    StrykerRunner,
    Survivor,
    key_inputs,
    reduce_report,
)
from harness.cache import DiskCache
from harness.mutation_tools import MutationTools


def mutant(status, line=10, mutator="EqualityOperator", replacement="a > b"):
    return {"status": status, "mutatorName": mutator, "replacement": replacement, "location": {"start": {"line": line, "column": 3}}}


STRYKER_JSON = {
    "files": {
        "src/lib/pricing.js": {"mutants": [
            mutant("Killed"), mutant("Killed"), mutant("Timeout"),
            mutant("Survived", 26, "EqualityOperator", "discountedSubtotal > FREE_SHIPPING_THRESHOLD"),
            mutant("NoCoverage", 12, "StringLiteral", '""'),
            mutant("RuntimeError"),
        ]}
    }
}


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "shop"
    (root / "src" / "lib").mkdir(parents=True)
    (root / "src" / "lib" / "pricing.js").write_text("export const x = 1;\n")
    (root / "tests" / "unit").mkdir(parents=True)
    (root / "tests" / "unit" / "pricing.test.js").write_text("test('x', () => {});\n")
    (root / "node_modules" / "dep").mkdir(parents=True)
    (root / "node_modules" / "dep" / "a.test.js").write_text("ignored")
    (root / "package.json").write_text("{}")
    (root / "package-lock.json").write_text("{}")
    (root / "stryker.config.json").write_text("{}")
    return root


class FakeCommand:
    """Stands in for npx: writes a Stryker JSON report like the real run would."""

    def __init__(self, data=STRYKER_JSON, code=0):
        self.data, self.code, self.calls = data, code, []

    def __call__(self, args, cwd, timeout):
        self.calls.append(args)
        if self.data is not None:
            (cwd / REPORT).parent.mkdir(parents=True, exist_ok=True)
            (cwd / REPORT).write_text(json.dumps(self.data))
        return "stryker output\nlast line", self.code


def test_reduce_keeps_only_survivors_and_counts_the_rest():
    report = reduce_report(STRYKER_JSON, ["src/lib/pricing.js"])
    assert (report.killed, report.timeout, report.survived, report.no_coverage, report.errors) == (2, 1, 1, 1, 1)
    assert report.score == 60.0
    assert report.survivors == [
        Survivor("src/lib/pricing.js", 12, "StringLiteral", '""', "NoCoverage"),
        Survivor("src/lib/pricing.js", 26, "EqualityOperator", "discountedSubtotal > FREE_SHIPPING_THRESHOLD", "Survived"),
    ]


def test_render_lists_each_survivor_on_one_line():
    text = reduce_report(STRYKER_JSON, ["src/lib/pricing.js"]).render()
    assert text.splitlines()[0].startswith("Mutation score 60.0% on src/lib/pricing.js: 2 killed")
    assert "- src/lib/pricing.js:26 EqualityOperator -> `discountedSubtotal > FREE_SHIPPING_THRESHOLD` (survived)" in text
    assert "- src/lib/pricing.js:12 StringLiteral -> `\"\"` (not covered by any test)" in text
    assert "No surviving mutants" in MutationReport(files=["a.js"], killed=3).render()


def test_report_round_trips_through_json():
    report = reduce_report(STRYKER_JSON, ["src/lib/pricing.js"])
    assert MutationReport.from_dict(json.loads(json.dumps(report.to_dict()))) == report


def test_stryker_runner_mutates_only_the_given_files_and_ignores_old_reports(repo):
    (repo / REPORT).parent.mkdir(parents=True)
    (repo / REPORT).write_text(json.dumps({"files": {}}))  # a stale report from an earlier run
    fake = FakeCommand()
    report = StrykerRunner(run_command=fake).run(repo, ["src/lib/pricing.js"])
    assert fake.calls == [["npx", "stryker", "run", "--mutate", "src/lib/pricing.js", "--reporters", "json"]]
    assert report.survived == 1


def test_a_run_without_a_report_is_an_error_with_the_output_tail(repo):
    with pytest.raises(MutationRunError, match="exited with code 1 and wrote no report:\nstryker output\nlast line"):
        StrykerRunner(run_command=FakeCommand(data=None, code=1)).run(repo, ["src/lib/pricing.js"])


def test_the_key_changes_with_source_tests_config_or_lockfile_but_not_node_modules(repo):
    def key():
        return key_inputs("run", (repo, ["src/lib/pricing.js"]), {})["digest"]

    first = key()
    (repo / "node_modules" / "dep" / "a.test.js").write_text("changed")
    assert key() == first
    for path in ("src/lib/pricing.js", "tests/unit/pricing.test.js", "stryker.config.json", "package-lock.json"):
        before = key()
        (repo / path).write_text((repo / path).read_text() + "\n// edit")
        assert key() != before, path


def test_the_factory_caches_runs_until_the_code_changes(repo, tmp_path, monkeypatch):
    fake = FakeCommand()
    monkeypatch.setitem(adapters.AREAS["mutation"].implementations, "stryker", lambda: StrykerRunner(run_command=fake))
    cache = DiskCache(tmp_path / "cache")
    runner = adapters.get("mutation", cache=cache, env={})
    first = runner.run(repo, ["src/lib/pricing.js"])
    second = runner.run(repo, ["src/lib/pricing.js"])
    assert first == second
    assert runner.last_call_cached
    assert len(fake.calls) == 1
    (repo / "tests" / "unit" / "pricing.test.js").write_text("test('better', () => {});\n")
    runner.run(repo, ["src/lib/pricing.js"])
    assert len(fake.calls) == 2


def test_failed_runs_are_not_cached(repo, tmp_path, monkeypatch):
    fake = FakeCommand(data=None, code=1)
    monkeypatch.setitem(adapters.AREAS["mutation"].implementations, "stryker", lambda: StrykerRunner(run_command=fake))
    runner = adapters.get("mutation", cache=DiskCache(tmp_path / "cache"), env={})
    for _ in range(2):
        with pytest.raises(MutationRunError, match="wrote no report"):
            runner.run(repo, ["src/lib/pricing.js"])
    assert len(fake.calls) == 2


# --- the tool ---------------------------------------------------------------------------

def test_the_tool_needs_approval_and_refuses_bad_paths(repo):
    tools = MutationTools(repo, runner=StrykerRunner(run_command=FakeCommand()))
    assert not tools.is_read_only("mutation_report")
    assert "outside the project" in tools.refusal("mutation_report", {"files": ["../x.js"]})
    assert "does not exist" in tools.refusal("mutation_report", {"files": ["src/nope.js"]})
    assert "is a test file" in tools.refusal("mutation_report", {"files": ["tests/unit/pricing.test.js"]})
    assert "non-empty list" in tools.refusal("mutation_report", {"files": []})
    assert tools.refusal("mutation_report", {"files": ["src/lib/pricing.js"]}) is None


def test_the_tool_returns_the_rendered_report_or_the_error(repo):
    ok = MutationTools(repo, runner=StrykerRunner(run_command=FakeCommand()))
    text, is_error = ok.call("mutation_report", {"files": ["src/lib/pricing.js"]})
    assert not is_error
    assert text.startswith("Mutation score 60.0%")
    broken = MutationTools(repo, runner=StrykerRunner(run_command=FakeCommand(data=None, code=2)))
    text, is_error = broken.call("mutation_report", {"files": ["src/lib/pricing.js"]})
    assert is_error
    assert text.startswith("Mutation testing failed")


def test_only_javascript_projects_are_supported_for_now(repo):
    (repo / "package.json").unlink()
    assert "JavaScript projects" in MutationTools(repo).refusal("mutation_report", {"files": ["src/lib/pricing.js"]})
