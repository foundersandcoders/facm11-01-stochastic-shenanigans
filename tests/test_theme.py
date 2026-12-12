import pytest

from harness import theme as themes


# Expected colours come from the default theme, by role, so palette changes
# don't break these tests.
_DEFAULT = themes.default()
PAL = _DEFAULT.palette
TERM = _DEFAULT.terminal


def rgb(name):
    """A palette colour as the 'r;g;b' Rich writes in escape codes."""
    from rich.color import Color

    return ";".join(str(c) for c in Color.parse(PAL[name]).get_truecolor())


@pytest.fixture
def env(tmp_path):
    """An environment with no theme variable and an empty config dir."""
    return {"XDG_CONFIG_HOME": str(tmp_path / "config")}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_default_theme_loads_and_expands_palette_names(env):
    theme = themes.load(env=env)
    assert theme.name == "sandstorm"
    assert theme.styles["status.tag"] == f"bold {PAL['accent']}"
    assert theme.styles["text"] == PAL["text"]
    assert theme.terminal == {"background": TERM["background"], "foreground": TERM["foreground"], "cursor": PAL["pointer"]}


def test_every_bundled_theme_is_valid():
    for name in themes.available():
        assert themes.load(name, env={}, warn=pytest.fail).name


def test_a_custom_theme_only_needs_the_keys_it_changes(tmp_path, env):
    path = write(tmp_path / "pink.yaml", "palette:\n  accent: '#ff79c6'\n")
    theme = themes.load(str(path), env=env)
    assert theme.styles["status.tag"] == "bold #ff79c6"  # changed via the palette
    assert theme.styles["status.error"] == f"bold {PAL['error']}"  # inherited
    assert theme.source == str(path)


def test_env_variable_picks_the_theme(tmp_path, env):
    path = write(tmp_path / "t.yaml", "styles:\n  status.tag: green\n")
    theme = themes.load(env={**env, themes.ENV_VAR: str(path)})
    assert theme.styles["status.tag"] == "green"


def test_flag_beats_env_variable(tmp_path, env):
    flag = write(tmp_path / "flag.yaml", "styles:\n  status.tag: green\n")
    other = write(tmp_path / "env.yaml", "styles:\n  status.tag: red\n")
    theme = themes.load(str(flag), env={**env, themes.ENV_VAR: str(other)})
    assert theme.styles["status.tag"] == "green"


def test_user_theme_file_is_used_when_nothing_is_chosen(tmp_path, env):
    write(tmp_path / "config" / "qa_harness" / "theme.yaml", "styles:\n  status.tag: green\n")
    assert themes.load(env=env).styles["status.tag"] == "green"


def test_user_theme_lives_in_appdata_on_windows(monkeypatch, tmp_path):
    monkeypatch.setattr("sys.platform", "win32")
    path = themes.user_theme_path({"APPDATA": str(tmp_path)})
    assert path == tmp_path / "qa_harness" / "theme.yaml"


def test_terminal_null_leaves_the_window_alone(tmp_path, env):
    path = write(tmp_path / "t.yaml", "terminal: null\n")
    assert themes.load(str(path), env=env).terminal == {}


def test_terminal_colours_can_use_palette_names(tmp_path, env):
    path = write(tmp_path / "t.yaml", "terminal:\n  background: accent\n")
    assert themes.load(str(path), env=env).terminal["background"] == PAL["accent"]


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ("palette:\n  accent: not-a-colour\n", "palette.accent"),
        ("styles:\n  status.tag: bold nonsense\n", "styles.status.tag"),
        ("colours:\n  a: red\n", "unknown key"),
        ("terminal:\n  blink: red\n", "terminal.blink"),
        ("palette: red\n", "palette must be a mapping"),
        ("- a list\n", "must be a mapping"),
        ("palette: {accent: [\n", ""),  # invalid YAML
    ],
)
def test_a_broken_theme_warns_and_falls_back_to_the_default(tmp_path, env, content, problem):
    path = write(tmp_path / "bad.yaml", content)
    warnings = []
    theme = themes.load(str(path), env=env, warn=warnings.append)
    assert theme.name == "sandstorm"
    assert theme.styles["status.tag"] == f"bold {PAL['accent']}"
    assert len(warnings) == 1
    assert problem in warnings[0]
    assert "using the default theme" in warnings[0]


def test_unknown_bundled_name_lists_the_available_themes(env):
    warnings = []
    themes.load("nope", env=env, warn=warnings.append)
    assert "no theme called 'nope'" in warnings[0]
    assert "deep-blue" in warnings[0]
    assert "sandstorm" in warnings[0]


def test_missing_theme_file_warns(tmp_path, env):
    warnings = []
    themes.load(str(tmp_path / "missing.yaml"), env=env, warn=warnings.append)
    assert len(warnings) == 1


def test_pointer_colour_is_configurable_per_theme(tmp_path, env):
    default = themes.load(env=env)
    assert default.styles["picker.pointer"] == f"blink bold {PAL['pointer']}"

    path = write(tmp_path / "t.yaml", "palette:\n  pointer: '#ffcc00'\n")
    custom = themes.load(str(path), env=env)
    assert custom.styles["picker.pointer"] == "blink bold #ffcc00"  # picker ❯
    assert custom.terminal["cursor"] == "#ffcc00"  # text cursor follows the same colour


def test_cursor_can_be_set_on_its_own(tmp_path, env):
    path = write(tmp_path / "t.yaml", "terminal:\n  cursor: '#00ff00'\n")
    theme = themes.load(str(path), env=env)
    assert theme.terminal["cursor"] == "#00ff00"
    assert theme.styles["picker.pointer"] == f"blink bold {PAL['pointer']}"


def _contrast(a, b):
    def lum(hex_colour):
        r, g, b = (int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    high, low = sorted([lum(a), lum(b)], reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_default_theme_text_is_easy_to_read():
    """Every palette colour used for text has at least 4.5:1 contrast on the window."""
    theme = themes.load(env={})
    background = theme.terminal["background"]
    for name in ("text", "strong", "accent", "pointer", "tip", "success", "warning", "error"):
        assert _contrast(theme.palette[name], background) >= 4.5, name
    assert _contrast(theme.palette["muted"], background) >= 4.3  # secondary text: lighter by design (copy_light)


def test_deep_blue_is_still_available(env):
    theme = themes.load("deep-blue", env=env)
    assert theme.name == "deep-blue"
    assert theme.terminal["background"] == "#0a1f44"
    assert theme.code_theme == "ansi_dark"
    assert theme.styles["text"] == "#a9d6ff"



def test_switcher_selection_is_used_when_nothing_else_is_chosen(env):
    themes.save_selected_theme("deep-blue", env=env)
    assert themes.selected_theme(env) == "deep-blue"
    assert themes.load(env=env).name == "deep-blue"


def test_flag_and_env_variable_beat_the_selection(env):
    themes.save_selected_theme("deep-blue", env=env)
    assert themes.load("sandstorm", env=env).name == "sandstorm"
    assert themes.load(env={**env, themes.ENV_VAR: "sandstorm"}).name == "sandstorm"


def test_personal_theme_file_still_applies_on_top_of_the_selection(tmp_path, env):
    themes.save_selected_theme("deep-blue", env=env)
    write(tmp_path / "config" / "qa_harness" / "theme.yaml", "styles:\n  status.tag: green\n")
    theme = themes.load(env=env)
    assert theme.terminal["background"] == "#0a1f44"
    assert theme.styles["status.tag"] == "green"


def test_unknown_saved_selection_is_ignored(tmp_path, env):
    write(themes.selected_theme_path(env), "nonexistent\n")
    assert themes.selected_theme(env) is None
    assert themes.load(env=env).name == "sandstorm"


def test_switchable_lists_the_default_first():
    assert themes.switchable()[0] == "sandstorm"
    assert "deep-blue" in themes.switchable()



def test_roles_point_at_design_tokens(tmp_path, env):
    theme = themes.load(env=env)
    assert theme.tokens["primary_content"] == "#644314"
    assert theme.palette["accent"] == theme.tokens["primary_content"]  # role -> token
    assert theme.terminal["background"] == theme.tokens["background"]
    path = write(tmp_path / "t.yaml", "tokens:\n  primary_content: '#123456'\n")
    changed = themes.load(str(path), env=env)
    assert changed.palette["accent"] == "#123456"  # change a token: every role using it follows
    assert changed.styles["status.tag"] == "bold #123456"


def test_palette_roles_can_refer_to_other_roles(tmp_path, env):
    path = write(tmp_path / "t.yaml", "palette:\n  tip: accent\n")
    theme = themes.load(str(path), env=env)
    assert theme.palette["tip"] == theme.palette["accent"]


def test_a_reference_loop_is_reported(tmp_path, env):
    path = write(tmp_path / "t.yaml", "palette:\n  text: strong\n  strong: text\n")
    warnings = []
    themes.load(str(path), env=env, warn=warnings.append)
    assert "loop" in warnings[0]


def test_unknown_token_name_is_reported(tmp_path, env):
    path = write(tmp_path / "t.yaml", "palette:\n  text: no_such_token\n")
    warnings = []
    themes.load(str(path), env=env, warn=warnings.append)
    assert "palette.text" in warnings[0]
    assert "not a colour" in warnings[0]
