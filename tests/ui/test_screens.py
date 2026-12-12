"""The session view's info rows (Session box)."""


from harness import ui


def test_plain_info_prints_the_old_status_lines(capsys):
    ui.info("files", "root: /p", "Project folder", "/p")
    ui.info("mcp", None, "Connected to", "Jira")  # styled-only row
    ui.show_info()
    assert capsys.readouterr().err == "[files] root: /p\n"


def test_styled_info_is_one_panel_without_technical_rows(tty, capsys):
    ui.info("persona", "x", "Working with", "Quality Assurance")
    ui.info("mcp", "server logs: /logs", "Server logs", "/logs", technical=True)
    ui.show_info()
    err = capsys.readouterr().err
    assert "Session" in err
    assert "Working with" in err
    assert "Quality Assurance" in err
    assert "/logs" not in err


def test_verbose_shows_technical_rows(tty, capsys):
    ui.set_verbose()
    ui.screen.console = ui.make_console(force_terminal=True)
    ui.info("mcp", "server logs: /logs", "Server logs", "/logs", technical=True)
    ui.show_info()
    ui.set_verbose(False)
    assert "/logs" in capsys.readouterr().err
