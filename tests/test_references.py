"""Reference documents: LocalReferences, the skill convention and load_reference."""

import importlib.util
from pathlib import Path

import pytest
import yaml

from harness.adapters.references import MAX_CHARS, REFERENCES_DIR, LocalReferences
from harness.skills import SkillTools, load
from harness.skills.convention import check, inspect_skill
from skill_helpers import make_skill

REPO = Path(__file__).parent.parent


def _load_script():
    spec = importlib.util.spec_from_file_location("fetch_references", REPO / "scripts" / "fetch_references.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fetch = _load_script()


@pytest.fixture
def refs(tmp_path):
    root = tmp_path / "reference"
    (root / "gherkin").mkdir(parents=True)
    (root / "gherkin" / "rule.md").write_text("# Rule\n")
    (root / "gherkin" / "steps.md").write_text("# Steps\n")
    (root / "data").mkdir()
    (root / "data" / "blns.txt").write_text("null\n")
    (root / "_originals" / "gherkin").mkdir(parents=True)
    (root / "_originals" / "gherkin" / "reference.md").write_text("raw")
    (root / "README.md").write_text("about")
    (root / "sources.yaml").write_text("[]")
    return root


# --- LocalReferences ---------------------------------------------------------

def test_an_id_covers_every_file_in_its_folder(refs):
    source = LocalReferences(refs)
    assert source.list(["gherkin"]) == ["gherkin/rule", "gherkin/steps"]
    assert source.list(["gherkin/*"]) == ["gherkin/rule", "gherkin/steps"]
    assert source.list(["gherkin/rule", "data/blns.txt"]) == ["data/blns.txt", "gherkin/rule"]


@pytest.mark.parametrize("ref_id", ["nope", "_originals", "_originals/gherkin/reference", "README", "sources.yaml", "../x", "/etc/passwd", ""])
def test_unknown_private_or_outside_ids_cover_nothing(refs, ref_id):
    assert LocalReferences(refs).list([ref_id]) == []


def test_read_returns_the_text_and_refuses_anything_else(refs):
    source = LocalReferences(refs)
    assert source.read("gherkin/rule") == "# Rule\n"
    for name in ("gherkin", "../reference/gherkin/rule", "_originals/gherkin/reference", "README"):
        with pytest.raises(KeyError):
            source.read(name)


def test_a_huge_file_is_cut(refs):
    (refs / "data" / "huge.md").write_text("x" * (MAX_CHARS + 10))
    text = LocalReferences(refs).read("data/huge")
    assert len(text) < MAX_CHARS + 100
    assert text.endswith(f"[cut at {MAX_CHARS} characters]")


# --- convention and loader ---------------------------------------------------

def test_declared_references_are_resolved(tmp_path, refs):
    folder = make_skill(tmp_path / "skills", "s", references="gherkin, data/blns.txt")
    found = inspect_skill(folder, references_dir=refs)
    assert found.errors == []
    assert found.missing_references == ()
    assert found.references == ("data/blns.txt", "gherkin/rule", "gherkin/steps")


def test_a_missing_reference_is_a_validator_problem_but_the_skill_still_loads(tmp_path, refs):
    root = tmp_path / "skills"
    make_skill(root, "s", references="gherkin, invest")
    assert check(root, references_dir=refs) == ["s: reference 'invest' not found under docs/reference/"]
    warnings = []
    [skill] = load(None, root, warn=warnings.append, references_dir=refs)
    assert skill.references == ("gherkin/rule", "gherkin/steps")
    assert "reference 'invest' is not available" in warnings[0]


def test_badly_separated_references_are_an_error(tmp_path, refs):
    folder = make_skill(tmp_path / "skills", "s", references="gherkin,invest")
    assert any(e.startswith("references:") for e in inspect_skill(folder, references_dir=refs).errors)


# --- load_reference ------------------------------------------------------------

@pytest.fixture
def tools(tmp_path, refs):
    root = tmp_path / "skills"
    make_skill(root, "rules", references="gherkin/rule")
    make_skill(root, "data", references="data", assigned_roles="dev")
    make_skill(root, "plain")
    return lambda persona: SkillTools(load(persona, root, references_dir=refs), LocalReferences(refs))


def _enum(tools, name):
    [definition] = [d for d in tools.definitions() if d["name"] == name]
    return definition["input_schema"]["properties"]["name"]["enum"]


def test_load_reference_offers_only_the_personas_references(tools):
    assert _enum(tools("qa"), "load_reference") == ["gherkin/rule"]
    assert _enum(tools("dev"), "load_reference") == ["data/blns.txt", "gherkin/rule"]
    assert tools("qa").is_read_only("load_reference")


def test_no_references_means_no_load_reference(tmp_path, refs):
    make_skill(tmp_path / "skills", "plain")
    names = [d["name"] for d in SkillTools(load(None, tmp_path / "skills", references_dir=refs)).definitions()]
    assert names == ["load_skill"]


def test_the_skill_must_be_loaded_before_its_reference(tools):
    qa = tools("qa")
    text, is_error = qa.call("load_reference", {"name": "gherkin/rule"})
    assert is_error
    assert "load_skill: rules" in text

    skill_text, _ = qa.call("load_skill", {"name": "rules"})
    assert "References (load with load_reference): gherkin/rule." in skill_text
    text, is_error = qa.call("load_reference", {"name": "gherkin/rule"})
    assert not is_error
    assert text == '<reference name="gherkin/rule">\n# Rule\n\n</reference>'


@pytest.mark.parametrize("arguments", [{"name": "data/blns.txt"}, {"name": None}, {}, "x"])
def test_unknown_references_are_errors(tools, arguments):
    text, is_error = tools("qa").call("load_reference", arguments)
    assert is_error
    assert "unknown reference" in text


# --- the stored documents -----------------------------------------------------

def test_every_source_is_stored_and_the_real_skills_references_exist():
    sources = yaml.safe_load((REFERENCES_DIR / "sources.yaml").read_text())
    for source in sources:
        assert source["stored"] in ("full", "notes"), source["id"]
        assert source["licence"]
        assert source["url"].startswith("https://")
        files = LocalReferences().list([source["id"]])
        assert files, f"{source['id']}: no files under docs/reference/"
        if source["stored"] == "full":
            assert all(f.get("sha256") for f in source["files"]), source["id"]
        else:  # our own notes: each says whose work it summarises, with the link
            for name in files:
                assert source["url"] in LocalReferences().read(name), name
    assert check() == []


# --- scripts/fetch_references.py (no network) ------------------------------------

def test_clean_markdown_turns_front_matter_and_notes_into_markdown():
    text = '---\ntitle: Gherkin Reference\n---\nIntro\n{{% note "Tip"%}}\nUse Rule.\n{{% /note %}}\n'
    assert fetch.clean_markdown(text) == "# Gherkin Reference\n\nIntro\n> **Tip:** Use Rule.\n"


def test_split_sections_ignores_code_and_keeps_empty_headings_with_the_next():
    text = "Intro\n# Keywords\n## Rule\nText\n```\n# not a heading\n```\n## Rule\nAgain\n"
    assert fetch.split_sections(text) == [
        ("index", "Intro\n"),
        ("rule", "# Keywords\n## Rule\nText\n```\n# not a heading\n```\n"),
        ("rule-2", "## Rule\nAgain\n"),
    ]
