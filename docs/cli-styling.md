# CLI styling

The harness styles its terminal output with [Rich](https://rich.readthedocs.io/) and [rich-argparse](https://github.com/hamdanal/rich-argparse).
All of it lives in one file, `harness/ui.py`, so that's the only place you need to change.

## What gets styled

| Output | Where it comes from | Stream |
|---|---|---|
| Status lines such as `[mcp] …`, `[files] …`, `[error] …` | `ui.status(tag, message)` | stderr |
| The persona menu | `ui.menu(title, options)` | stderr |
| Tool approval, a panel with highlighted JSON arguments | `ui.tool_call(name, arguments)` | stderr |
| `qa_harness --help` | `RichHelpFormatter` in `harness/__main__.py` | stdout |
| The agent's answer, and `--json` output | plain `print` | stdout, **never styled** |

## Turning styling off

You don't need to change any code:

| How | Effect |
|---|---|
| Pipe or redirect stderr (`2> log.txt`, CI) | Off automatically: Rich only styles real terminals |
| `qa_harness qa --plain` | Off for this run: no colours, and approvals print as plain JSON instead of a panel |
| `NO_COLOR=1 qa_harness qa` | No colours, including `--help` (the [no-color.org](https://no-color.org) standard) |
| `FORCE_COLOR=1` | Forces colours, e.g. in a CI log viewer that supports ANSI |

The text is identical in every mode (`[tag] message`), so grepping logs and the tests work whether styling is on or off.

## Changing colours

Tag colours are a dictionary at the top of `harness/ui.py`:

```python
TAG_STYLES = {
    "error": "bold red",
    "stopped": "bold yellow",
    "approve": "bold magenta",
    "persona": "bold cyan",
    "skills": "cyan",
    "mcp": "blue",
    "files": "blue",
}
```

Values are [Rich style strings](https://rich.readthedocs.io/en/stable/style.html): a colour name (`green`), a hex colour (`#ff8800`), modifiers (`bold`, `dim`, `italic`, `underline`), or a combination (`bold white on red`).
Any tag missing from the dictionary is shown `dim`.
For tags with a colon, such as `stopped: max_steps`, the colour is looked up by the part before the colon.

## Adding a new status line

```python
from harness import ui

ui.status("jira", "connected to SCRUM")      # [jira] connected to SCRUM
ui.status("jira", "rate limited", style="bold yellow")  # one-off colour
```

Then add `"jira": "…"` to `TAG_STYLES` if every `[jira]` line should get that colour.
Messages are printed as plain text and never parsed as Rich markup, so brackets such as `['a', 'b']` are safe.
Long lines aren't wrapped, so paths stay on one line.

Please use `ui.status` rather than `print(..., file=sys.stderr)`. That way the new line follows `--plain`.

## Approval panel

`ui.tool_call` sets the look of the panel:

- `border_style="magenta"` is the colour of the box.
- `theme="ansi_dark"` is the JSON highlighting theme. It uses the terminal's own palette, so it suits both light and dark terminals. Other options are Pygments themes such as `monokai` or `github-dark`.
- `expand=False` makes the box only as wide as its content.

## `--help` colours

rich-argparse has class-level styles. To change them, set them next to `parse_args` in `harness/__main__.py`:

```python
RichHelpFormatter.styles["argparse.args"] = "green"      # -p, --json, ...
RichHelpFormatter.styles["argparse.groups"] = "bold"     # "Options:"
RichHelpFormatter.styles["argparse.metavar"] = "yellow"  # PATTERN, GLOB
```

See the [rich-argparse README](https://github.com/hamdanal/rich-argparse#customize-the-colors) for the full list.

## Testing

`tests/test_ui.py` shows how to test styled output: build a `Console(force_terminal=True, color_system="standard")` and put it in `ui.console`, then check `capsys.readouterr().err`.
Without that, tests see unstyled text, because pytest's captured stderr isn't a terminal.
