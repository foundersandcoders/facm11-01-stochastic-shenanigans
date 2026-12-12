"""Chat bubbles."""

from rich.console import Group  # noqa: E402
from rich.text import Text  # noqa: E402
from ui_helpers import plain_lines  # noqa: F401

from harness import __main__ as cli
from harness import ui


def test_agent_bubble_is_on_the_right_at_80_percent(wide_out, monkeypatch, capsys):
    monkeypatch.setattr(ui.Reply, "_show", lambda self, r: None)
    monkeypatch.setattr(ui.Reply, "_stop", lambda self: None)
    with ui.reply("Quality Assurance") as reply:
        reply.write("First paragraph.\n\nSecond paragraph.")
    lines = [l for l in plain_lines(capsys.readouterr().out) if l.strip()]
    assert lines[0].startswith(" " * 20 + "┌─ 🤖 Quality Assurance ─")
    assert lines[0].endswith("┐")
    assert lines[-1].startswith(" " * 20 + "╰")
    assert lines[-1].endswith("╯")
    from rich.cells import cell_len

    assert all(cell_len(l) == 100 for l in lines)  # 20 columns of indent + an 80-column bubble (🤖 is 2 wide)
    body = [l.strip() for l in lines[1:-1]]
    assert body == ["│ First paragraph." + " " * 61 + "│", "│" + " " * 78 + "│", "│ Second paragraph." + " " * 60 + "│"]


def test_live_view_lines_up_with_the_final_print(wide_out):
    """No jumping: the live view is the final print plus a temporary bottom edge."""
    reply = ui.Reply("Software Engineering")
    reply.styled = True
    console = ui.make_console(force_terminal=False, stderr=False)
    console.size = (100, 40)

    def render(renderable):
        return ["".join(s.text for s in line).rstrip() for line in console.render_lines(renderable, pad=False)]

    live = render(reply._live_view(reply._markdown("A paragraph being written")))
    printed = render(Group(Text(""), reply._open().top(), reply._frame.rows(reply._markdown("A paragraph being written"))))
    assert live[:-1] == printed
    assert live[-1].strip().startswith("╰")


def test_approval_closes_the_bubble_and_the_reply_continues(wide_out, monkeypatch, capsys):
    monkeypatch.setattr(ui.Reply, "_show", lambda self, r: None)
    monkeypatch.setattr(ui.Reply, "_stop", lambda self: None)
    with ui.reply("Quality Assurance") as reply:
        reply.write("I'll update the ticket.")
        reply.pause()  # approval box goes here
        reply.thinking()
        reply.write("Done.")
    lines = [l.strip() for l in plain_lines(capsys.readouterr().out) if l.strip()]
    assert lines[0].startswith("┌─ 🤖 Quality Assurance ─")
    assert lines[2].startswith("╰")  # closed before the approval
    assert lines[3].startswith("┌─ 🤖 Quality Assurance (continued) ─")
    assert lines[-1].startswith("╰")


def test_no_title_keeps_the_old_layout(styled_out, monkeypatch, capsys):
    monkeypatch.setattr(ui.Reply, "_show", lambda self, r: None)
    monkeypatch.setattr(ui.Reply, "_stop", lambda self: None)
    with ui.reply() as reply:
        reply.write("Just text.")
    assert "┌" not in capsys.readouterr().out  # one-shot runs: no bubble


def test_converse_puts_messages_and_replies_in_bubbles(monkeypatch):
    calls = []

    class Agent:
        messages = []

        def run(self, prompt, on_text):
            on_text("reply")
            return "end_turn"

    lines = iter(["hello", "/exit"])
    monkeypatch.setattr(ui, "ask_prompt", lambda: next(lines))
    monkeypatch.setattr(ui, "show_user_message", lambda text: calls.append(("you", text)))
    real_reply = ui.reply
    monkeypatch.setattr(ui, "reply", lambda title=None: calls.append(("reply", title)) or real_reply(title))
    monkeypatch.setattr(ui, "confirm_exit", lambda: True)
    cli.converse(Agent(), make_agent=lambda p: None, path="/w", role="Quality Assurance")
    assert calls == [("you", "hello"), ("reply", "Quality Assurance")]
