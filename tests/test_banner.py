import re

import pytest

import harness.__main__ as cli
from harness.banner import header, load_avatar, render_art

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def plain(text):
    return ANSI.sub("", text)


@pytest.mark.parametrize("persona", list(cli.PERSONAS))
def test_every_persona_has_art_that_uses_only_its_legend(persona):
    rows, colours = load_avatar(cli.PERSONAS_DIR / persona / "avatar.txt")

    assert rows and "accent" in colours
    assert set("".join(rows)) <= set(colours) | {"."}


def test_two_pixel_rows_make_one_line_and_odd_heights_are_padded(tmp_path):
    art = tmp_path / "avatar.txt"
    art.write_text("R = #ff0000\nR.\n.R\nRR\n")

    lines, width = render_art(*load_avatar(art))

    assert width == 2
    assert [plain(line) for line in lines] == ["▀▄", "▀▀"]


def test_header_boxes_the_art_next_to_the_persona_and_model(tmp_path):
    lines = plain(
        header(cli.PERSONAS_DIR / "qa" / "avatar.txt", "qa_harness", "QA Refinement Agent (qa)", "claude-x", "/here")
    ).splitlines()

    assert lines[0].startswith("╭") and lines[-1].startswith("╰")
    assert len({len(line) for line in lines}) == 1  # every row lines up with the box
    body = "\n".join(lines)
    for text in ("qa_harness", "QA Refinement Agent (qa)", "claude-x", "/here"):
        assert text in body


def test_piped_stderr_gets_a_plain_persona_line(monkeypatch, capsys):
    cli.show_persona("dev")

    assert capsys.readouterr().err == "[persona] Developer Agent (dev)\n"
