"""The mutation_report tool (developer persona): run mutation testing on source
files and get back only the surviving mutants.

It runs commands (StrykerJS through npx), so it needs approval like bash. The
adapter comes from harness.adapters.get("mutation"), so results are cached by the
contents of the code, the tests, the Stryker config and the lockfile.
"""

from pathlib import Path

from harness import adapters
from harness.adapters.mutation import MutationRunError

NAME = "mutation_report"
DEFINITION = {
    "name": NAME,
    "description": (
        "Run mutation testing (StrykerJS) on the given source files in the project and report "
        "the mutants that survived: small code changes no test caught. Use it after writing "
        "specs, on the source files the change touched (not test files). Slow (minutes) the "
        "first time; repeated runs on unchanged code come from the cache."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "files": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "description": "Source files relative to the project folder, e.g. src/lib/pricing.js",
            }
        },
        "required": ["files"],
        "additionalProperties": False,
    },
}


class MutationTools:
    def __init__(self, root, runner=None):
        self.root = Path(root).resolve()
        self._runner = runner

    def _get_runner(self):
        if self._runner is None:
            self._runner = adapters.get("mutation")
        return self._runner

    def definitions(self):
        return [DEFINITION]

    def is_read_only(self, name):
        return False  # runs npx: ask first

    def refusal(self, name, arguments):
        files = arguments.get("files") if isinstance(arguments, dict) else None
        if not isinstance(files, list) or not files or not all(isinstance(f, str) and f for f in files):
            return "mutation_report needs a non-empty list of source file paths."
        for f in files:
            path = (self.root / f).resolve()
            if not path.is_relative_to(self.root):
                return f"{f} is outside the project folder."
            if not path.is_file():
                return f"{f} does not exist."
            if any(marker in path.name for marker in (".test.", ".spec.")):
                return f"{f} is a test file; pass the source files the tests cover."
        if not any((self.root / name).is_file() for name in ("package.json",)):
            return "No package.json in the project folder; mutation_report supports JavaScript projects (StrykerJS) for now."
        return None

    def call(self, name, arguments):
        if name != NAME:
            return f"unknown tool {name!r}", True
        if reason := self.refusal(name, arguments):
            return reason, True
        runner = self._get_runner()
        try:
            report = runner.run(self.root, list(arguments["files"]))
        except MutationRunError as exc:
            return f"Mutation testing failed: {exc}", True
        note = "\n(from the cache: code, tests and config unchanged since the last run)" if getattr(runner, "last_call_cached", False) else ""
        return report.render() + note, False
