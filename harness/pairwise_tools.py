"""The generate_pairwise tool (both personas, read-only): pairwise rows for a PICT
model, as a Markdown table ready for a ticket's Combinations subsection. Cached by
model, seed and strength (harness/adapters)."""

from harness import adapters
from harness.adapters.pairwise import PairwiseModelError, to_markdown

NAME = "generate_pairwise"
PAIRWISE_SKILL = "pairwise-scenarios"  # personas with this skill get the tool
DEFINITION = {
    "name": NAME,
    "description": (
        "Generate pairwise (all-pairs) test combinations for a model in PICT syntax: one "
        "'Parameter: value, value' line per factor, then optional constraints such as "
        "IF [Code] = \"FREESHIP\" THEN [Delivery] = \"standard\";. Returns a Markdown table with "
        "empty Expected and From columns to fill. The same model and seed always give the same rows."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "model": {"type": "string", "description": "The model in PICT syntax"},
            "seed": {"type": "integer", "minimum": 0, "description": "Default 0; write it in the ticket"},
            "strength": {"type": "integer", "minimum": 2, "description": "2 = pairs (default), 3 = triples"},
        },
        "required": ["model"],
        "additionalProperties": False,
    },
}


class PairwiseTools:
    def __init__(self, generator=None):
        self._generator = generator

    def definitions(self):
        return [DEFINITION]

    def is_read_only(self, name):
        return name == NAME

    def call(self, name, arguments):
        if name != NAME:
            return f"unknown tool {name!r}", True
        if not isinstance(arguments, dict) or not isinstance(arguments.get("model"), str) or not arguments["model"].strip():
            return "generate_pairwise needs a model in PICT syntax.", True
        seed, strength = arguments.get("seed", 0), arguments.get("strength", 2)
        if not isinstance(seed, int) or not isinstance(strength, int):
            return "seed and strength must be whole numbers.", True
        generator = self._generator or adapters.get("pairwise")
        try:
            rows = generator.generate(arguments["model"], seed=seed, strength=strength)
        except PairwiseModelError as exc:
            return str(exc), True
        return f"{len(rows)} rows (seed {seed}, strength {strength}, {generator.name}):\n\n{to_markdown(rows)}", False
