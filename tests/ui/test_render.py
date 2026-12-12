"""Shared rendering helpers."""

from rich.console import Console  # noqa: E402
from rich.text import Text  # noqa: E402

from harness import theme as themes
from harness import ui


def test_edges_for_a_box_shape():
    from rich.cells import cell_len

    shape = themes.default().box
    assert ui.render.edge_top(shape, 10) == "┌────────┐"
    assert ui.render.edge_divider(shape, 10) == "├────────┤"
    assert ui.render.edge_bottom(shape, 10) == "╰────────╯"
    labelled = ui.render.edge_top(shape, 20, " 🤖 Hi ")
    assert labelled.startswith("┌─ 🤖 Hi ─")
    assert labelled.endswith("┐")
    assert cell_len(labelled) == 20


def test_lines_of_renders_at_natural_height_and_given_width():
    console = Console(width=80, height=50, color_system=None)
    lines = ui.render.lines_of(console, Text("word " * 10), console.options.update(height=50), width=12)
    assert len(lines) == 5
    assert all(sum(len(s.text) for s in line) <= 12 for line in lines)


def test_live_screen_draws_straight_away(tty, capsys):
    with ui.render.live_screen(lambda: Text("drawn at once"), ui.screen.console, auto_refresh=False):
        pass
    assert "drawn at once" in capsys.readouterr().err
