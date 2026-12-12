"""PairwiseGenerator (covertable) and the generate_pairwise tool."""

from itertools import combinations, product

import pytest

from harness import adapters
from harness.adapters.pairwise import CovertableGenerator, PairwiseModelError, to_markdown
from harness.cache import DiskCache
from harness.pairwise_tools import PairwiseTools

MODEL = """Delivery: standard, express
Basket:   under75, 75to150, exactly150, over150
Code:     none, SHENANIGANS10, FREESHIP

IF [Code] = "FREESHIP" THEN [Delivery] = "standard";
"""
FACTORS = {"Delivery": ["standard", "express"], "Basket": ["under75", "75to150", "exactly150", "over150"], "Code": ["none", "SHENANIGANS10", "FREESHIP"]}


def allowed(row):
    return not (row["Code"] == "FREESHIP" and row["Delivery"] != "standard")


def test_every_allowed_pair_is_covered_with_far_fewer_rows_than_all_combinations():
    rows = CovertableGenerator().generate(MODEL)
    assert all(allowed(r) for r in rows)
    assert all(list(r) == list(FACTORS) for r in rows)  # columns in model order
    for a, b in combinations(FACTORS, 2):
        for va, vb in product(FACTORS[a], FACTORS[b]):
            others = [f for f in FACTORS if f not in (a, b)]
            if any(allowed({a: va, b: vb, **dict(zip(others, rest))}) for rest in product(*(FACTORS[o] for o in others))):
                assert any(r[a] == va and r[b] == vb for r in rows), (a, va, b, vb)
    assert len(rows) < 2 * 4 * 3


def test_same_model_and_seed_give_the_same_rows():
    assert CovertableGenerator().generate(MODEL, seed=0) == CovertableGenerator().generate(MODEL, seed=0)


@pytest.mark.parametrize(("model", "message"), [
    ("Only: one, factor", "at least two parameters"),
    ("A: 1, 2\nB: 1, 2\n\nIF [Nope] = 1 THEN [A] = 1;", "invalid model"),
])
def test_bad_models_are_explained(model, message):
    with pytest.raises(PairwiseModelError, match=message):
        CovertableGenerator().generate(model)


def test_strength_above_the_number_of_factors_is_refused():
    with pytest.raises(PairwiseModelError, match="strength must be between 2 and 3"):
        CovertableGenerator().generate(MODEL, strength=4)


def test_the_table_has_columns_to_fill():
    table = to_markdown([{"A": "1", "B": "x"}, {"A": "2", "B": "y"}])
    assert table.splitlines() == ["| # | A | B | Expected | From |", "|---|---|---|---|---|", "| 1 | 1 | x |  |  |", "| 2 | 2 | y |  |  |"]


def test_the_factory_caches_by_model_seed_and_strength(tmp_path, monkeypatch):
    calls = []

    class Counting(CovertableGenerator):
        def generate(self, model, seed=0, strength=2):
            calls.append(seed)
            return super().generate(model, seed=seed, strength=strength)

    monkeypatch.setitem(adapters.AREAS["pairwise"].implementations, "covertable", Counting)
    generator = adapters.get("pairwise", cache=DiskCache(tmp_path), env={})
    assert generator.generate(MODEL, seed=0) == generator.generate(MODEL, seed=0)
    generator.generate(MODEL, seed=1)
    assert calls == [0, 1]


def test_the_tool_is_read_only_and_returns_the_table():
    tools = PairwiseTools(generator=CovertableGenerator())
    assert tools.is_read_only("generate_pairwise")
    text, is_error = tools.call("generate_pairwise", {"model": MODEL})
    assert not is_error
    assert text.startswith("12 rows (seed 0, strength 2, covertable):")
    assert "| # | Delivery | Basket | Code | Expected | From |" in text


@pytest.mark.parametrize("arguments", [{}, {"model": "  "}, {"model": MODEL, "seed": "x"}, "nope"])
def test_the_tool_rejects_bad_arguments(arguments):
    _, is_error = PairwiseTools(generator=CovertableGenerator()).call("generate_pairwise", arguments)
    assert is_error
