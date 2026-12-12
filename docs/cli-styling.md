# CLI styling and themes

The harness's terminal output is styled with [Rich](https://rich.readthedocs.io/) and [rich-argparse](https://github.com/hamdanal/rich-argparse).
Every colour comes from a **theme**, which is a YAML file.
The default theme, `sandstorm` (`harness/themes/sandstorm.yaml`, built on the sandstorm design tokens: warm neutrals, gold and green; easy to read), is always loaded. Your own theme only needs the keys it changes. A dark alternative is bundled: `--theme deep-blue`.
For the design and what's coming next, see [specs/stos-11-cli-theme.md](specs/stos-11-cli-theme.md).

## What you see

| Moment | Styled (a terminal) | Plain (`--plain`, pipes, CI) |
|---|---|---|
| Starting up | A full-screen **"Loading QA Harness..."** with a spinner, centred horizontally and vertically for the current window size. It shows what's happening ("Connecting to your tools") while Jira/Discord start, stays at least 2 seconds, then the persona picker appears | Nothing |
| Missing settings | The loading screen checks your settings first ("Checking your settings"). If a required environment variable is missing (or still the example value), a red **Settings needed** box lists the missing names and says to add them to your `.env` file (see `.env.example`), then press Ctrl+D and type `qa_harness` again. The list stays on screen while you edit `.env`. A half-configured integration doesn't stop start-up; the Session box shows e.g. "Jira: not connected (missing JIRA_API_TOKEN)". The variables are listed in `harness/env_check.py` | One `[error] <NAME> is not set` line each, exit code 1 |
| After loading | A **header bar** at the top of the screen: full width, white text, with a thin bottom border in the same blue as the boxes. While you choose a persona it shows `QA Harness` on the left and `Path: <folder>` on the right; once chosen, `QA Harness: <role>`. The persona-selection screen is full screen and adapts when you resize the window | Nothing |
| Switching role | `/use` on its own opens the persona picker (`/use dev` switches directly). The loading screen shows "Switching to Software Engineering", then the screen *and* scrollback are cleared and drawn fresh: one banner, one Session box | `/use dev`; `/use` asks with the numbered list |
| Leaving | `/exit` or Ctrl-D: if there's a conversation, a red **"Leave QA Harness?"** box warns that its history will be lost (`y` leaves, anything else stays; Ctrl-D again leaves). Leaving shows the same centred screen with **"Logging off..."** and "Closing your tools" (at least 1.5 seconds) while the tools shut down, then clears the screen and scrollback, so you get a clean prompt | The same question as a `[y/N]` line; nothing is cleared |
| Start | Deep-blue window and a **welcome panel**: who you're working with, skills, what's connected, project folder | `[persona]`, `[skills]`, `[mcp]`, `[files]` lines |
| Choosing a persona | A **box with a blinking `❯`**: ↑/↓ (or `j`/`k`), Enter, or `1`/`2`; ←/→ switches theme. Esc cancels | Numbered list and `Persona [1-2]:` |
| Waiting for you | The **input box** (as wide as its tip needs, at least 60 columns, at most 80% of the window): the 💡 tip as a header row, a dividing line, then the area you type in after `💬 ❯`. Text **wraps inside the box between words** and the box grows as you type. Editing keys and ↑/↓ for earlier requests work. When you press Enter, the box is replaced by your "You" bubble. Built with [prompt_toolkit](https://github.com/prompt-toolkit/python-prompt-toolkit) | `> ` |
| Agent working | **Spinner**: "Thinking…", or what's running ("Updating STOS-9 in Jira…") | Nothing |
| Chat | Your messages and the agent's replies sit in **chat bubbles** in the box style: yours on the left titled "💬 You" (it replaces the tip and the typed `💬 ❯` line when you press Enter), the agent's on the right at 80% of the window width, titled "🤖 <role>". A reply streams inside its bubble without jumping. An approval mid-reply closes the bubble; the reply continues in a "<role> (continued)" bubble | No bubbles |
| Answer | Formatted **Markdown** (headings, lists, bold, code, tables), one blank line between blocks. Each paragraph, list or table is printed for good as soon as it's finished; only the one being written is redrawn, so text never jumps | The raw text, streamed |
| Approval | A **box in plain English**: `y` yes, `n` no, `d` shows the raw call. Delete-style actions get a red box and need `yes` typed in full | `[approve] Update STOS-9 in Jira` plus the JSON. Delete-style actions need `yes` |

The Session box shows what's connected, terminal commands, the role, its skills, and how to switch role (`/use`); those session rows stay after a switch. `--verbose` adds the project folder (also shown in the header bar), the MCP log folder, the protected files and the trace file.
The arrow-key picker works in Windows Terminal, PowerShell, cmd, VS Code, and macOS/Linux terminals. Git Bash (mintty) gets the numbered list.

## Terminals open straight into QA Harness

On this box, every terminal opened inside the repo (the root or any worktree) starts QA Harness, in any terminal app (Cursor, VS Code, Windows Terminal over SSH, and so on):

1. **Instantly** (about 0.02 s): the window switches to the theme's colours (cream by default), and the centred "Loading QA Harness..." screen appears.
2. `qa_harness` starts behind it and connects your tools. The loading screen stays **at least 2 seconds from opening the terminal**, then the **persona picker** appears.
3. After `/exit` (or Ctrl-D) you're at a normal prompt in your terminal's own colours, and they stay that way. (With `QA_HARNESS_AUTOSTART=off` the terminal keeps the theme until you `cd` out of the repo.)
4. Typing `qa_harness` again starts it the same way: everything cleared, the loading screen at once, then the role picker. In these terminals `qa_harness` runs the checkout the hook was installed from, not the global install. With arguments (e.g. `qa_harness dev -p "..."`) it just runs them.

**How it works:** bash runs `~/.bashrc` for every interactive terminal. One line there loads `scripts/terminal-theme.sh`, which runs before each prompt:
- On the first prompt inside the repo, it draws the first loading frame itself, from a small cache, so it doesn't wait for Python. Then it starts `qa_harness`, whose animated loading screen takes over in the same place.
- The cache (`~/.cache/qa_harness/terminal-frame-*`) holds the theme's colours and the styled loading lines. It's refreshed from your theme after each run, so theme changes apply from the next terminal.
- Non-interactive shells (scripts, CI, agents' commands) are skipped.

| | |
|---|---|
| Install (once per box, from the checkout to use) | `scripts/install-terminal-theme.sh` adds a marked block to `~/.bashrc` and keeps a backup as `~/.bashrc.qa-harness.bak` |
| Undo | `scripts/install-terminal-theme.sh --remove` |
| Colours only, don't start `qa_harness` | `QA_HARNESS_AUTOSTART=off` |
| Leave this terminal alone completely | `QA_HARNESS_TERMINAL_THEME=off` |

**Which checkout it runs from:** the `~/.bashrc` block points at the checkout you ran the installer from. If you installed it from a worktree to try it before merging, switch it to the main checkout once the change is on `main`:

```bash
cd /workspace
git pull                          # bring the merged scripts into the main checkout
uv sync                           # the hook starts qa_harness from this checkout's .venv (faster than uv run)
scripts/install-terminal-theme.sh # swaps the ~/.bashrc block to point here; nothing is added twice
```

Until you do, keep that worktree: if it's deleted first, new terminals open normally again (no error) until the installer is re-run from `/workspace`.

Everyone on this box logs in as the same `dev` user, so installing it applies to the whole team's terminals. A shell running on your own computer, not connected to the box, isn't affected.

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

**On the role picker:** ←/→ switches between the bundled themes (`Theme ◀ sandstorm ▶`), recolouring the screen as you go. Enter keeps the theme and saves it in `selected-theme` next to your personal theme file, so the next start, the loading screen and new terminals use it. Esc goes back to the theme you started with. The switcher is hidden when `--theme` or `QA_HARNESS_THEME` decides the theme, because those override it.


Otherwise the default theme loads first, then the first of these is merged on top:

1. `qa_harness --theme <name or file.yaml>`
2. `QA_HARNESS_THEME=<name or file.yaml>`, in your shell or in `.env`
3. The theme picked with the switcher (if any), then your personal theme file (the table above) on top of it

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

**Layout is fixed; the theme only changes the look.** **Resizing:** the full-screen views (loading screen and persona picker) redraw to fit when you resize the window. Text already printed (the header bar, Session box and conversation) is fixed once it's on screen, as in any terminal program; it's drawn to fit again after a role switch. Where things sit is the same for every theme: the centred loading screen, the header bar at the top, titles on the boxes' top borders, and the prompt at the bottom. A theme sets the colours and text styles, the wording, a few symbols, the spinner and the box corners.

See `harness/themes/sandstorm.yaml` for the full, commented default, and `harness/themes/deep-blue.yaml` for a small dark theme built on top of it.

### `terminal`: the whole window

```yaml
terminal:
  background: background   # tokens.background: warm cream
  foreground: copy         # tokens.copy: dark brown text
  cursor:     pointer     # the blinking text cursor (palette name or colour)
```

**Pointer colour:** each theme sets `palette.pointer`. It colours both the picker's `❯` and the terminal's text cursor (`terminal.cursor`), so both stand out on that theme's background. `sandstorm` uses green (`--secondary-content`). Example:

```yaml
palette:
  pointer: "#ffcc00"   # a yellow ❯ and cursor
```

To colour only the cursor, set `terminal.cursor` to a colour. To colour only the `❯`, set `styles.picker.pointer`.

In an interactive session, the harness asks the terminal to switch to these colours and switches back when it exits.
One-shot runs (`-p`), `--plain` and non-terminal output never change the window.

- **Supported:** Windows Terminal, VS Code, iTerm2, Terminal.app, GNOME Terminal, kitty, WezTerm and Alacritty. Terminals that don't support it ignore it.
- **tmux:** needs `set -g allow-passthrough on`.
- **If the colours stay changed after a crash:** for example after `kill -9`, run `reset` or open a new tab.

### `tokens` and `palette`: design tokens and the roles that use them

`tokens` holds the colour system's raw colours (the sandstorm design tokens). `palette` holds the **roles** the components use, each pointing at a token, at another role, or at a colour. Change a token and every component using it follows.

```yaml
tokens:
  primary_content:   "#644314"
  secondary_content: "#14641a"
  background:        "#f5f1ea"
  copy:              "#342819"
  copy_light:        "#8a6c42"
  copy_lighter:      "#b49364"
  # ... the full set is in harness/themes/sandstorm.yaml

palette:
  text:    copy                # body text
  strong:  copy                # bold emphasis and titles
  muted:   copy_light          # secondary text and hints
  accent:  primary_content     # titles, highlights
  pointer: secondary_content   # picker ❯ and text cursor
  border:  copy_lighter        # box and table lines
  success: success_content     # also warning / error
  tip:     primary_content     # the 💡 icon
```

The light tokens (`primary`, `success`, ...) are fills meant for surfaces; their `*_content` tokens are the readable text versions, so those are what text uses. Token names also work directly in `styles` and `terminal` (e.g. `background: background`).

Values can be hex colours (`#ff8800`), names (`red`, `bright_cyan`), `color(208)` or `rgb(255,136,0)`.

Keep text colours readable: every colour used for text should have at least 4.5:1 contrast against `terminal.background`. A test checks this for the default theme (secondary text, `copy_light`, is lighter by design at 4.3:1), and terminals that enforce contrast (Cursor, VS Code) would otherwise change your colours.
You can add your own palette names and use them in `styles`.

### `styles`: what each element looks like

Values are [Rich style strings](https://rich.readthedocs.io/en/stable/style.html). They can use palette names: `"bold accent"`, `"italic muted"`, `"error on strong"`.

| Style | Used for |
|---|---|
| `text` | Default text colour while the window is painted |
| `status.tag`, `status.message` | `[tag]` and the rest of a status line |
| `status.<tag>` | One tag only, e.g. `status.error`, `status.stopped`, `status.mcp` |
| `picker.title`, `picker.key`, `picker.option` | The persona menu |
| `header`, `header.title`, `header.path`, `header.border` | The header bar: white text on the window's own background (no fill), and its bottom border: a thin underline flush against the text, in `header.border`'s colour (the boxes' border blue by default; keep it in step with `box.border`). Terminals without underline colours draw the same thin underline in the text colour |
| `box.border`, `box.tab`, `box.label` | Every box: its border, the border of the title's own small box (white by default, rounded top corners, flush with the left edge, joined on top of the box so they share the top edge), and the title inside it (white, no background) |
| `box.tab.danger`, `box.label.danger` | The title box of delete-style approvals (red by default) |
| `banner.border`, `welcome.label`, `welcome.value` | The Session box |
| `loading.text`, `loading.detail` | The loading screen's message and the detail line under it (also used for "Logging off...") |
| `picker.border`, `picker.pointer`, `picker.selected`, `picker.hint` | The persona picker box. `picker.pointer` is `blink bold pointer` by default, so changing `palette.pointer` recolours it |
| `prompt.label` | `💬 ❯` |
| `input.border`, `tip.label`, `tip.text`, `prompt.label` | The input box: its border and dividing line, the 💡 icon and tip text in its header, and `💬 ❯`. `symbols.tip_icon` sets the icon (any emoji or symbol; Nerd Font icons need that font installed) |
| `spinner`, `spinner.text` | The spinner and its message |
| `approval.border`, `.title`, `.action`, `.label`, `.value`, `.hint`, `.prompt` | The approval box |
| `approval.danger.border`, `approval.danger.title` | The box for delete-style actions |
| `note` | Short notes such as "Cancelled. Nothing was changed." |
| `markdown.h1` … `markdown.hr` | The agent's formatted answers |
| `bubble.user.border`, `bubble.user.title`, `bubble.user.text`, `bubble.agent.border`, `bubble.agent.title` | The chat bubbles: yours (left) and the agent's (right). Their title icons are `symbols.bubble_user_icon` (💬) and `symbols.bubble_agent_icon` (🤖); `""` for none |
| `markdown.table.border`, `markdown.table.header` | Tables in answers: drawn in the theme's box shape with column dividers and a line under the header. A line written straight under a table is kept out of it (in plain Markdown it would become another row) |
| `argparse.args`, `.groups`, `.metavar`, `.prog`, `.help`, `.text`, `.default` | `--help` |

Rich's own styles, such as `markdown.h1`, `markdown.code` and `repr.number`, can be set here too.

### Other keys

| Key | Meaning |
|---|---|
| `code_theme` | Pygments theme for code blocks in answers and for approval details. `ansi_dark` follows the terminal's colours; others include `monokai` and `github-dark` |
| `spinner` | Spinner animation. Preview them all with `python -m rich.spinner` |
| `symbols.pointer`, `symbols.prompt` | The picker's `❯` and the `💬 ❯` prompt |
| `box` | Corner shape of every box: `rounded_bottom` (default: square top, rounded bottom corners), `square`, `rounded`, `heavy`, `double`, `ascii`, `minimal`, ... |
| `text.*` | All wording: `picker_theme_label`, `picker_theme_hint`, `bubble_user`, `bubble_continued`, `tip_label`, `prompt_hint` (the tip text), `loading_settings`, `env_title`, `env_intro`, `env_steps` (with `{key}`), `logging_off`, `logging_off_tools`, `exit_title`, `exit_warning`, `exit_hint`, `exit_prompt`, `header_title`, `header_path`, `welcome_title`, `loading`, `loading_tools`, `banner_title`, `picker_title`, `picker_hint`, `prompt_hint`, `thinking`, `approval_*` |

## Approval wording (`harness/approvals.yaml`)

Approvals and spinner messages are built from the **real arguments** of each tool call, never from text the model writes. `harness/approvals.yaml` holds the wording. It's separate from the theme: the theme decides how things look, this file decides what they say.

```yaml
tools:
  jira_update_issue: "Update {issue_key}"    # {placeholders} are argument names
labels:
  issue_key: Issue                           # argument -> label in the box
hidden: [return_fields, expand]              # plumbing (still shown under `d`)
dangerous_words: [delete, remove, archive, close]
```

- **Tools not listed** still read reasonably: `jira__jira_link_issues` becomes "Link issues … in Jira", with readable labels.
- **Unpacking:** JSON passed as a string is unpacked, and `{"name": "Bug"}` becomes `Bug`.
- **Spinner wording:** the spinner uses the same sentence in "-ing" form: "Updating STOS-9 in Jira…".
- **Dangerous actions:** a tool whose name contains one of the `dangerous_words`, or that is listed under `dangerous_tools`, gets the red box and needs `yes` typed in full.

## For developers

**Code layout.** The UI is the `harness/ui/` package. `from harness import ui` re-exports every public name, so callers use `ui.status(...)`, `ui.pick(...)` and so on.

| Module | What it holds |
|---|---|
| `state.py` | The one `Screen` object (`ui.screen`): active theme, plain/verbose, what is on screen, the two consoles. Plus theme lookups (`wording`, symbols) |
| `term.py` | Terminal I/O: window colour escape codes, painting/restoring, clearing |
| `keys.py` | Reading single keys (Windows `msvcrt`, macOS/Linux `termios`) |
| `render.py` | Shared building blocks: `lines_of` / `emit`, `edge_top` / `edge_divider` / `edge_bottom`, `live_screen`, cropped and trimmed renderables, and `pt_style` / `pt_fragments` (theme colours for prompt_toolkit) |
| `ask.py` | One-line questions: `answer()` (and its Ctrl-D / Ctrl-C rules) on top of `read_line()` (prompt_toolkit, like the input box), and the exit-key wait |
| `components/` | One module per component: `status`, `box`, `header`, `loading`, `picker`, `input_box`, `bubbles`, `reply`, `dialogs` |
| `screens.py` | Assembled views: the session screen (header bar + Session box) and redrawing it |

All typed input (the input box and one-line answers) goes through prompt_toolkit, so line editing works the same everywhere, Windows included. Inside the package, a call into another module is written `module.name` (e.g. `term.clear_screen()`), so a test can replace a function in the one place it is defined. Shared state lives on `ui.screen`, never in module globals.

- **New components:** build them from `render.py` helpers and `components/box.py` rather than drawing borders by hand.
- **New questions:** use `ask.answer()`, which already handles plain/styled prompts, history and Ctrl-D / Ctrl-C.
- **New status lines:** print them with `ui.status("tag", "message")`, not `print(..., file=sys.stderr)`, so they follow the theme and `--plain`. Messages are never parsed as Rich markup, and long lines aren't wrapped.
- **New theme keys:** add them to `sandstorm.yaml` with a comment. Unknown top-level keys are rejected, so a typo like `pallete:` is reported instead of being silently ignored.
- **Other code:** `harness/theme.py` loads, merges and checks themes; `harness/describe.py` turns tool calls into plain English.

**Tests.**
- **Layout:** `tests/ui/` mirrors the package, with `test_<module>.py` per area. `tests/ui/conftest.py` gives every test a fresh `ui.screen` and a temporary config folder, and provides fake terminals (`tty`, `terminal`, `styled_out`). `tests/ui/ui_helpers.py` has the shared helpers: `screen_lines` (render to text rows), `rgb` (a theme colour by role), and key feeders for the picker and the input box.
- **Patching:** to change behaviour inside the UI, patch the defining module (e.g. `monkeypatch.setattr(ui.keys, "_single_keys", ...)`, `monkeypatch.setattr(ui.screen, "console", ...)`).
- **Elsewhere:** `tests/test_theme.py` covers theme loading; `tests/test_describe.py` covers the approval wording.
