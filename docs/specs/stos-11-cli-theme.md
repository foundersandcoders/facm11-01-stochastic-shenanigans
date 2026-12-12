# STOS-11: A configurable CLI theme

Status: **implemented** on branch `STOS-11` (PR #20), steps 1–4 of the build order. The how-to is [docs/cli-styling.md](../cli-styling.md).
This document explains how we'd build the next step and how to make it configurable. 
## Goals

The harness should feel like a product for the person using it, not a debug console.

1. When an interactive session starts, the terminal turns **deep blue** with **light-blue text**.
2. The persona choice appears **in a box**, with a **blinking pointer** that you move with the arrow keys.
3. When the harness waits for input, it **tells the user to type a request**.
4. The agent's answers are **nicely formatted**: headings, lists, bold text and code.
5. A **spinner** shows while a request is being processed.
6. **Approvals read naturally**. They stay in a box, but they say what will happen, not the raw JSON.
7. Every colour, symbol and piece of wording above lives in **config files, not code**.

Not goals: a full-screen app (Textual), and mouse support.
`--plain`, `NO_COLOR`, pipes, CI and `--json` must behave exactly as they do today.

---

## 1. Theme file

### Format

The project already depends on pyyaml, so themes are YAML files.
Bundled themes live in `harness/themes/<name>.yaml`:

```yaml
# harness/themes/deep-blue.yaml
name: deep-blue

terminal:              # whole-window colours, see section 2; delete to leave the terminal alone
  background: "#0a1f44"
  foreground: "#a9d6ff"

palette:               # named colours, usable in any style below
  text:    "#a9d6ff"
  accent:  "#5fd7ff"
  muted:   "#6f8fb8"
  strong:  "#ffffff"
  success: "#7ee2a8"
  warning: "#ffcc66"
  error:   "#ff7a7a"

styles:                # Rich style strings; palette names are allowed
  status.tag:        "bold accent"
  status.error:      "bold error"
  status.detail:     "muted"
  banner.border:     "accent"
  picker.border:     "accent"
  picker.pointer:    "blink bold accent"
  picker.selected:   "bold strong"
  picker.option:     "text"
  prompt.label:      "bold accent"
  prompt.hint:       "italic muted"
  spinner:           "accent"
  approval.border:   "accent"
  approval.action:   "bold strong"
  approval.label:    "muted"
  approval.value:    "text"
  markdown.h1:       "bold accent"
  markdown.h2:       "bold accent"
  markdown.code:     "bold warning"
  markdown.link:     "underline accent"

symbols:
  pointer: "❯"
  bullet:  "•"
  prompt:  "You ❯"

spinner: dots          # any of Rich's 73 spinners: `python -m rich.spinner`
code_theme: ansi_dark  # Pygments theme for code blocks in answers

text:                  # wording shown to the user
  banner_title: "QA Harness"
  picker_title: "Who would you like to work with?"
  picker_hint:  "↑/↓ to move · Enter to choose"
  prompt_hint:  "Type your request and press Enter · /use qa|dev to switch · /exit to quit"
  thinking:     "Thinking…"
```

### Choosing a theme

The first match wins:

1. `--theme <name or path>` on the command line.
2. The `QA_HARNESS_THEME` environment variable, which can go in `.env`.
3. `~/.config/qa_harness/theme.yaml` (`%APPDATA%\qa_harness\theme.yaml` on Windows), if it exists. This is a personal theme that isn't committed.

**The default theme, `deep-blue`, is always loaded first** (decided: open question 1).
Whatever the steps above find is merged on top of it, so a user theme only needs the keys it changes.
Changing one colour is a one-line file:

```yaml
palette:
  accent: "#ff79c6"
```

`--plain` and `NO_COLOR` override every theme.

### Loader (`harness/theme.py`, about 80 lines)

- It reads the YAML, merges it over the default, and checks the result. An unknown key or a bad colour produces one clear `[theme]` warning, then the harness falls back to the default theme. A broken theme must never stop the harness from starting.
- It replaces palette names inside style strings with their values, so `"bold accent"` becomes `"bold #5fd7ff"`. This step is needed: we checked that Rich raises `MissingStyle` for a combined string like `"bold accent"`, because it only looks up whole style names.
- It builds a `rich.theme.Theme` from `styles`, and every `Console` in `ui.py` is created with it. Rich's own names, such as `markdown.*`, `repr.*` and `progress.*`, can be overridden the same way.
- It exposes `theme.symbols`, `theme.text`, `theme.spinner` and `theme.terminal` for the UI code.

---

## 2. Deep-blue window (`terminal:`)

Rich styles only colour the cells it prints, so `"on #0a1f44"` would give blue stripes behind text, not a blue window.
To colour the whole window, we ask the terminal to change its own colours with standard xterm escape codes (OSC):

| Escape code | Effect |
|---|---|
| `ESC ] 11 ; #0a1f44 BEL` | Set the background |
| `ESC ] 10 ; #a9d6ff BEL` | Set the default text colour |
| `ESC ] 111 BEL` / `ESC ] 110 BEL` | Restore the user's own colours |

- **When:** only in an interactive session, only when both stdout and stderr are terminals, and only when styling is on. Never with `-p`, pipes or `--plain`.
- **Restoring:** in a `try/finally` around the session, plus `atexit`, so Ctrl-C and crashes still restore the colours. If the process is killed with `kill -9`, the colours stay until the user runs `reset` or opens a new tab. We'll mention this in the docs.
- **Support:**
  - Works in iTerm2, Terminal.app, GNOME Terminal and other VTE terminals, kitty, WezTerm, Alacritty, Windows Terminal and VS Code's terminal.
  - tmux needs `set -g allow-passthrough on`, or ignores the codes.
  - **Windows:** Windows Terminal (the default on Windows 11) and VS Code support the codes. The old console (`conhost`, used by some Windows 10 setups) ignores them; there you get the themed text colours on a black background. Rich turns on Windows colour support itself.
  - Terminals that don't understand the codes simply ignore them. The harness then still uses the themed text colours on the user's normal background, which is acceptable.
- **On start:** we clear the screen, so the new background fills it, then show a small **banner** panel with the title and a one-line description.

---

## 3. Persona picker in a box with a blinking pointer

A boxed `rich.panel.Panel` is redrawn with `rich.live.Live` each time a key is pressed:

```
╭─ Who would you like to work with? ─────────╮
│                                            │
│  ❯ QA Refinement Agent    refine tickets   │   ← pointer blinks, row in picker.selected
│    Developer Agent        build features   │
│                                            │
╰──────────── ↑/↓ to move · Enter to choose ─╯
```

- **Reading keys** works on Windows, macOS and Linux (decided: open question 4), using only the standard library. A small `read_key()` function hides the differences and returns `"up"`, `"down"`, `"enter"`, `"cancel"` or a digit:
  - **Windows:** `msvcrt.getwch()`. Arrow keys arrive as two characters, a prefix `"\xe0"` or `"\x00"` followed by `"H"` (up) or `"P"` (down). Ctrl-C arrives as `"\x03"` and is handled as cancel. The console needs no mode switch.
  - **macOS and Linux:** `tty.setcbreak` plus `os.read`. Arrow keys are `\x1b[A` and `\x1b[B`. The terminal mode is always restored in a `finally` block.
  - **Keys:** ↑/↓ or `j`/`k` move, `1`–`9` jump, Enter chooses, and Esc, Ctrl-C or Ctrl-D cancel.
- **Blink:** this is the Rich style `blink` (SGR 5). A few terminals don't blink: GNOME and VS Code do, while some users switch it off. In those, the pointer is shown solid, which is fine.
- **Fallback:** if stdin isn't a terminal, or styling is off, we use today's numbered list and `input()`. The same fallback applies when Python runs in an emulated terminal on Windows (Git Bash/mintty), where neither `msvcrt` nor `termios` can read single keys. The current tests keep working because they replace `input()`.
- **Alternative considered:** questionary would give this for free (`questionary.select`), but it adds prompt_toolkit and a second styling system next to Rich. Our own picker is about 60 lines and uses the same theme. **Recommendation: write our own.**

---

## 4. Telling the user to type a request

- Before each prompt we show a dim one-line hint, `text.prompt_hint`. After the first few turns we could shorten it to `/help`.
- The prompt itself is `console.input(symbols.prompt)`, styled with `prompt.label`. We checked that `Console.input` calls the built-in `input()`, so readline history still works and the tests can still fake input.
- `/help` could print the same hint as a small table. It's optional.

---

## 5. Formatted answers and the spinner

The two features are built together, because both take over the area where the answer appears.
A new `ui.Reply` context manager wraps each agent turn:

```python
with ui.reply() as reply:
    stop = agent.run(prompt, on_text=reply.write)
```

| Moment | What the user sees | How |
|---|---|---|
| Request sent, no text yet | `⠋ Thinking…` | `Live` showing a `rich.spinner.Spinner` |
| Text streaming in | The answer rendered as Markdown and growing | `reply.write(chunk)` adds to a buffer and `Live` redraws it as `rich.markdown.Markdown` |
| The model calls a tool | The text so far is printed for good, then `⠋ Updating STOS-9 in Jira…` | `reply.working(sentence)`, with the wording from section 6 |
| An approval is needed | The spinner pauses and the approval box appears | `ask_in_terminal` calls `reply.pause()` / `reply.resume()` |
| Turn finished | The final answer is printed once, fully formatted | `Live(transient=True)` is stopped and the final Markdown printed |

Details:

- **Long answers:** while text is streaming, `Live` only shows the **last screenful**, to avoid Rich's known flicker and duplicated lines when the content is taller than the window. When the answer is finished, it's printed once in full, so scrollback has the complete, correctly formatted answer.
- **Spinner while tools run:** the agent loop doesn't report tool activity. We'd add a thin `ProgressTools` wrapper between the approval gate and the real tools, which calls `reply.working(...)` around each `call()`. `agent.py` is unchanged.
- **Output streams:** the answer still goes to **stdout** and status lines to stderr. `Live` redirects stderr while it's active, so log lines appear above the spinner instead of breaking it.
- **Fallback:** if stdout isn't a terminal, or with `--plain` or `--json`, `reply.write` is today's plain `print(chunk, end="")` and `working()` does nothing.

---

## 6. Plain-English approvals

What users see today:

```
╭─ approve: jira__jira_update_issue ──────────────────╮
│ {                                                   │
│   "issue_key": "STOS-9",                            │
│   "fields": "{\"issuetype\": {\"name\": \"Bug\"}}", │
│   "return_fields": "issuetype,summary"              │
│ }                                                   │
╰─────────────────────────────────────────────────────╯
Run this tool? [y/N]
```

What we want:

```
╭─ Jira ──────────────────────────────────────────────╮
│                                                     │
│  Update STOS-9                                      │
│                                                     │
│    Issue type   Bug                                 │
│                                                     │
╰──────────── Allow this?  [y] Yes  [n] No  [d] Details ╯
```

`d` shows the raw JSON from today's box and asks again, so the technical view is still one key away.

### Three ways to produce the sentence

| | A. Generic translator | B. Wording per tool (config) | C. The model writes it |
|---|---|---|---|
| How | Rules turn any call into English: `jira__` becomes **Jira**, `update_issue` becomes **Update issue**, keys like `issue_type` become **Issue type**, nested JSON strings are unpacked, `{"name": "Bug"}` becomes **Bug**, and plumbing such as `return_fields` is hidden | `harness/approvals.yaml` maps tool names to sentences, with argument placeholders | Each write tool gets a required `summary` argument ("Change STOS-9's type to Bug"), and the box shows it |
| Covers | Every tool, including new MCP tools, on day one | Only the tools we list | Every tool |
| Quality | Decent, sometimes stiff ("Create issue link") | Best for the tools we care about | Very natural |
| Trust | Exact: it comes from the real arguments | Exact | **Not guaranteed.** The model could describe the call wrongly, and an approval box should never be wrong |
| Cost | Code only | One YAML entry per tool | More tokens per call; changes tool schemas, which invalidates the prompt cache |

**Recommendation: use A and B together, and not C.**
B handles the tools we use most. A covers the rest, so nothing falls back to raw JSON.
C is tempting, but an approval box is a safety feature: what it shows must come from the actual arguments, not from the model's description of them.
If we still want C's tone, we could show the model's sentence as a *quote* beneath the real details, clearly marked "Claude says: …". That's optional.

### `harness/approvals.yaml` (B)

```yaml
# Sentences for tool calls. {placeholders} are argument names after unpacking.
# Tools not listed here are described by the generic rules.
systems:              # MCP server prefix -> name people know
  jira: Jira
  discord: Discord

tools:
  write_file:              "Write the file {path}"
  edit_file:               "Change the file {path}"
  jira_create_issue:       "Create a new {issue_type} in {project_key}"
  jira_update_issue:       "Update {issue_key}"
  jira_add_comment:        "Comment on {issue_key}"
  jira_transition_issue:   "Move {issue_key} to a new status"
  jira_delete_issue:       "Delete {issue_key}"
  send_message:            "Send a message on Discord"

labels:               # argument name -> label (otherwise "issue_type" -> "Issue type")
  issue_key: Issue
  project_key: Project
  duedate: Due date
  body: Comment
  old_string: Replace
  new_string: With

hidden:               # arguments never shown (still visible under [d] Details)
  - return_fields
  - fields_to_return
  - expand
  - update_history

max_lines: 6          # cut long values (file content, comments) to this many lines
```

- **Same sentence everywhere:** the spinner (section 5) uses the same text, so the user sees "Update STOS-9 in Jira" in the approval box and then "⠋ Updating STOS-9 in Jira…" while it runs.
- **Wording vs. colours:** this file is separate from the theme. A theme controls how things look; this file controls what they say. A team could share one wording file and still use personal themes.
- **Destructive actions** (decided: open question 3): tools whose name contains `delete`, `remove`, `archive` or `close`, or that are listed under `dangerous:` in `approvals.yaml`, get a red `approval.danger` box. The user must type **`yes`** in full; `y` or anything else declines. All other approvals keep `[y] Yes  [n] No  [d] Details`.

---

## 7. Status lines

The startup lines become one welcome panel, so the user isn't greeted by file paths:

```
╭─ QA Harness ─────────────────────────────────────╮
│  Working with   QA Refinement Agent              │
│  Skills         jira-create-ticket               │
│  Connected to   Jira, Discord                    │
│  Project        ~/workspace/my-project           │
╰──────────────────────────────────────────────────╯
```

Technical details (the MCP log path, protected globs) move to a `--verbose` flag.
With `--plain`, or when output isn't a terminal, the current `[tag] message` lines stay exactly as they are, so logs and tests don't change.

---

## 8. Files and size

| File | Change | Rough size |
|---|---|---|
| `harness/theme.py` | New: load, merge, check, expand palette names | ~80 lines |
| `harness/themes/deep-blue.yaml` | New: the default theme | ~60 lines |
| `harness/describe.py` | New: approach A plus the `approvals.yaml` loader | ~120 lines |
| `harness/approvals.yaml` | New: approach B wording | ~40 lines |
| `harness/ui.py` (since split into the `harness/ui/` package, see docs/cli-styling.md) | Terminal colours, banner, picker, prompt, `Reply`, approval box | +~200 lines |
| `harness/__main__.py` | `--theme`, `--verbose`, use `ui.reply()`, wrap tools in `ProgressTools` | small |
| `harness/approval.py` | Yes/No/Details, pause and resume the spinner | small |
| `tests/test_theme.py`, `tests/test_describe.py` | New | |
| `docs/cli-styling.md` | Rewrite as "How to make a theme" | |

No new dependencies: just Rich, rich-argparse and pyyaml, which we already have.

## 9. Testing

- **`describe.py`:** pure functions, so table-driven tests: the STOS-9 example above, nested JSON, hidden keys, long content, and unknown tools.
- **Theme loader:** merging, palette expansion, and fallback after a bad colour or unknown key.
- **Picker:** feed key sequences through a fake `read_key()`, and test the Windows (`msvcrt`) and macOS/Linux (`os.read`) key decoding separately with faked raw keys. Check the choice, and that the terminal mode is restored.
- **Approvals:** a dangerous action declines `y` and accepts only `yes`.
- **`Reply`:** with a `Console(force_terminal=True, record=True)`, check that the final Markdown is printed once and the spinner is cleared. When not a terminal, check the output is byte-for-byte today's.
- **Terminal colours:** check that the OSC codes appear only in the interactive themed case, and the restore codes are written on exit and on exceptions.
- **By hand:** **Windows Terminal and VS Code on Windows** (the team's main setup), iTerm2 or Terminal.app, GNOME Terminal, and tmux.

## 10. Build order

All four steps are done on this branch:

1. ✅ **Theme loader + `deep-blue.yaml`**, `--theme`, and the deep-blue window (moved up from step 5).
2. ✅ **Approvals:** `harness/describe.py`, `harness/approvals.yaml`, the Yes/No/Details box, and `yes` typed in full for dangerous actions. Declines are confirmed ("Cancelled. Nothing was changed.").
3. ✅ **`Reply`:** Markdown answers, a spinner while thinking and while tools run (`ui.ShowProgress`), paused during approvals.
4. ✅ **Arrow-key picker** (Windows `msvcrt`, macOS/Linux `termios`), **prompt hint**, and **welcome panel**, with technical rows behind `--verbose`.

**Differences from the design above**
- Hints ("↑/↓ to move…", "y yes · n no · d details") are inside the boxes, not on their borders, because a narrow box cut them off.
- A plain-mode approval also starts with the plain-English sentence: `[approve] Update STOS-9 in Jira`.

## Decisions

1. **Default theme:** `deep-blue` always loads; other themes are merged on top of it. `--plain` and `NO_COLOR` still switch styling off.
2. **Approval text:** built only from the real tool-call data (approaches A + B). No model-written text: short, simple, and always matches what will run.
3. **Dangerous actions:** need `yes` typed in full.
4. **Windows:** fully supported, including the arrow-key picker (`msvcrt`). Windows Terminal is the reference terminal.
