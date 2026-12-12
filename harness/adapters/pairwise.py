"""PairwiseGenerator: the rows of a pairwise (all-pairs) test table.

The model is PICT syntax (parameters, then constraints), as written in a ticket's
Combinations subsection:

    Delivery: standard, express
    Basket:   under75, 75to150, exactly150, over150
    Code:     none, SHENANIGANS10, FREESHIP

    IF [Code] = "FREESHIP" THEN [Delivery] = "standard";

The default, CovertableGenerator, uses covertable's PICT-compatible parser and
generator (pure Python, Apache-2.0). Microsoft PICT itself only ships a Windows
binary, and pypict has no wheels for Python 3.11+. Same model and seed, same rows,
so a developer can regenerate the table and check it matches the ticket.
"""

import re
from importlib.metadata import version as package_version
from typing import Protocol


class PairwiseModelError(ValueError):
    pass


class PairwiseGenerator(Protocol):
    name: str
    version: str

    def generate(self, model: str, seed: int = 0, strength: int = 2) -> list[dict[str, str]]: ...


class CovertableGenerator:
    name = "covertable"
    version = package_version("covertable")

    def generate(self, model, seed=0, strength=2):
        from covertable.pict import PictModel

        try:
            parsed = PictModel(model)
            parameters = list(parsed.parameters)
            # covertable skips a constraint on an unknown factor; a typo must not pass silently.
            unknown = sorted({n for n in re.findall(r"\[([^\]]+)\]", model) if n.strip().lower() not in {p.lower() for p in parameters}})
            if unknown:
                raise PairwiseModelError(f"invalid model: constraints name unknown factor(s): {', '.join(unknown)}")
            if len(parameters) < 2:
                raise PairwiseModelError("a model needs at least two parameters")
            if not 2 <= strength <= len(parameters):
                raise PairwiseModelError(f"strength must be between 2 and {len(parameters)}")
            rows = parsed.make(strength=strength, salt=str(seed))
        except PairwiseModelError:
            raise
        except Exception as exc:  # the parser's own errors: bad syntax, unknown parameter...
            raise PairwiseModelError(f"invalid model: {exc}") from None
        return [{p: str(row[p]) for p in parameters if p in row} for row in rows]


def to_markdown(rows):
    """The table for the ticket: #, one column per parameter, then Expected and From
    for the agent to fill (a row no AC decides gets `?` and an open question)."""
    if not rows:
        return "(no rows: the constraints exclude every combination)"
    parameters = list(rows[0])
    header = ["#", *parameters, "Expected", "From"]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for i, row in enumerate(rows, 1):
        lines.append("| " + " | ".join([str(i), *(row.get(p, "") for p in parameters), "", ""]) + " |")
    return "\n".join(lines)
