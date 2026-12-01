# CLI styling and themes

The harness's terminal output is styled with [Rich](https://rich.readthedocs.io/) and [rich-argparse](https://github.com/hamdanal/rich-argparse).
Every colour comes from a **theme**, which is a YAML file.
The default theme, `deep-blue` (`harness/themes/deep-blue.yaml`), is always loaded. Your own theme only needs the keys it changes.
For the design and what's coming next, see [specs/stos-11-cli-theme.md](specs/stos-11-cli-theme.md).

## Quick start: your own colours

Create your personal theme file:

| OS | Path |
|---|---|
| Windows | `%APPDATA%\qa_harness\theme.yaml` |
| macOS / Linux | `~/.config/qa_harness/theme.yaml` (or `$XDG_CONFIG_HOME/qa_harness/theme.yaml`) |

Put only what you want to change in it. For example, a pink accent:

```yaml
palette:
  accent: "#ff79c6"
```

Start `qa_harness` as usual and the change applies straight away.
If something in the file is wrong, the harness prints a single `[theme] … using the default theme` line explaining the problem and carries on.

## Choosing a theme

The default theme loads first, then the first of these is merged on top:

1. `qa_harness --theme <name or file.yaml>`
2. `QA_HARNESS_THEME=<name or file.yaml>`, in your shell or in `.env`
3. Your personal theme file (the table above)

A *name* means a bundled theme in `harness/themes/`. To share a theme with the team, add a file there and use `--theme <name>`.

## Turning styling off

| How | Effect |
|---|---|
| Pipe or redirect the output (`2> log.txt`, CI) | Off automatically: Rich only styles real terminals |
| `qa_harness qa --plain` | No styling at all, and the window colours are left alone |
| `NO_COLOR=1 qa_harness qa` | No colours (bold may remain), including in `--help` ([no-color.org](https://no-color.org)) |
| `terminal: null` in your theme | Keep the theme's colours but leave the window's background alone |
| `FORCE_COLOR=1` | Force styling on, e.g. in a CI log viewer that supports ANSI |

The text is the same in every mode (`[tag] message`). The agent's answer on stdout is never styled, so `--json` and pipes are unaffected.

## What's in a theme

See `harness/themes/deep-blue.yaml` for the full, commented default.

### `terminal`: the whole window

```yaml
terminal:
  background: "#0a1f44"   # deep blue
  foreground: "#a9d6ff"   # light-blue text
```

In an interactive session, the harness asks the terminal to switch to these colours and switches back when it exits.
One-shot runs (`-p`), `--plain` and non-terminal output never change the window.

- **Supported:** Windows Terminal, VS Code, iTerm2, Terminal.app, GNOME Terminal, kitty, WezTerm and Alacritty. Terminals that don't support it ignore it.
- **tmux:** needs `set -g allow-passthrough on`.
- **If the colours stay changed after a crash:** for example after `kill -9`, run `reset` or open a new tab.

### `palette`: named colours

```yaml
palette:
  text:   "#a9d6ff"
  accent: "#5fd7ff"
  muted:  "#6f8fb8"
  strong: "#ffffff"
  success: "#7ee2a8"
  warning: "#ffcc66"
  error:  "#ff7a7a"
```

Values can be hex colours (`#ff8800`), names (`red`, `bright_cyan`), `color(208)` or `rgb(255,136,0)`.
You can add your own palette names and use them in `styles`.

### `styles`: what each element looks like

Values are [Rich style strings](https://rich.readthedocs.io/en/stable/style.html). They can use palette names: `"bold accent"`, `"italic muted"`, `"error on strong"`.

| Style | Used for |
|---|---|
| `text` | Default text colour while the window is painted |
| `status.tag`, `status.message` | `[tag]` and the rest of a status line |
| `status.<tag>` | One tag only, e.g. `status.error`, `status.stopped`, `status.mcp` |
| `picker.title`, `picker.key`, `picker.option` | The persona menu |
| `approval.border`, `approval.title` | The tool-approval box |
| `argparse.args`, `.groups`, `.metavar`, `.prog`, `.help`, `.text`, `.default` | `--help` |

Rich's own styles, such as `markdown.h1`, `markdown.code` and `repr.number`, can be set here too.

### Other keys

| Key | Meaning |
|---|---|
| `code_theme` | Pygments theme for JSON and code. `ansi_dark` follows the terminal's colours; others include `monokai` and `github-dark` |
| `spinner`, `symbols`, `text` | Spinner type, symbols such as `❯`, and wording for the upcoming picker, prompt and spinner (STOS-11 next steps) |

## For developers

- **Code:** `harness/theme.py` loads, merges and checks themes. `harness/ui.py` owns the consoles and every styled output.
- **New status lines:** print them with `ui.status("tag", "message")`, not `print(..., file=sys.stderr)`, so they follow the theme and `--plain`. Messages are never parsed as Rich markup, and long lines aren't wrapped.
- **New theme keys:** add them to `deep-blue.yaml` with a comment. Unknown top-level keys are rejected, so a typo like `pallete:` is reported instead of being silently ignored.
- **Tests:** `tests/test_theme.py` covers loading. `tests/test_ui.py` covers styled output: it uses `ui.make_console(force_terminal=True)` and checks `capsys.readouterr().err`.
