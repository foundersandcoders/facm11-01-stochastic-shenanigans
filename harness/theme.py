"""Themes: the colours, symbols and wording of the terminal UI.

A theme is a YAML file (see harness/themes/sandstorm.yaml). The default theme
is always loaded first; the chosen theme is merged on top of it, so a custom
theme only needs the keys it changes. The chosen theme is the first of:

1. load(choice): from --theme, a bundled name ("deep-blue", "sandstorm") or a .yaml path
2. the QA_HARNESS_THEME environment variable (same forms)
3. the user's theme file, if it exists (user_theme_path())

A broken theme never stops the harness: it is reported through `warn` and the
default is used instead. Palette names inside styles ("bold accent") are
replaced by their colours here, because Rich only resolves whole style names.
How-to: docs/cli-styling.md.
"""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from rich import box as rich_box
from rich.color import Color, ColorParseError
from rich.errors import StyleSyntaxError
from rich.spinner import SPINNERS
from rich.style import Style
from rich.theme import Theme as RichTheme

THEMES_DIR = Path(__file__).parent / "themes"
DEFAULT = "sandstorm"
ENV_VAR = "QA_HARNESS_THEME"
KEYS = {"name", "terminal", "tokens", "palette", "styles", "symbols", "spinner", "code_theme", "text", "box"}
TERMINAL_KEYS = {"background", "foreground", "cursor"}
# Square top corners, rounded bottom corners (the default).
ROUNDED_BOTTOM = rich_box.Box("┌─┬┐\n│ ││\n├─┼┤\n│ ││\n├─┼┤\n├─┼┤\n│ ││\n╰─┴╯\n")
CUSTOM_BOXES = {"rounded_bottom": ROUNDED_BOTTOM}
BOX_STYLES = ("rounded_bottom", "square", "rounded", "heavy", "double", "ascii", "minimal")  # any Rich box works


class ThemeError(ValueError):
    pass


@dataclass
class Theme:
    name: str
    source: str  # file the theme was loaded from (the default's file if none chosen)
    palette: dict = field(default_factory=dict)  # role -> colour (resolved from tokens)
    tokens: dict = field(default_factory=dict)  # design token -> colour
    styles: dict = field(default_factory=dict)  # Rich style name -> style string, palette expanded
    terminal: dict = field(default_factory=dict)  # background/foreground as #rrggbb; {} = leave alone
    symbols: dict = field(default_factory=dict)
    text: dict = field(default_factory=dict)
    spinner: str = "dots"
    code_theme: str = "ansi_dark"
    box: object = ROUNDED_BOTTOM  # shape of every box (Rich box style)

    def rich(self):
        return RichTheme(self.styles)

    def styles_with_prefix(self, prefix):
        return {k: v for k, v in self.styles.items() if k.startswith(prefix)}


def available():
    return sorted(p.stem for p in THEMES_DIR.glob("*.yaml"))


def user_theme_path(env=None):
    """%APPDATA%\\qa_harness\\theme.yaml on Windows, else ~/.config/qa_harness/theme.yaml
    (or $XDG_CONFIG_HOME/qa_harness/theme.yaml)."""
    env = os.environ if env is None else env
    if sys.platform == "win32" and env.get("APPDATA"):
        base = Path(env["APPDATA"])
    else:
        base = Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "qa_harness" / "theme.yaml"


def default():
    path = THEMES_DIR / f"{DEFAULT}.yaml"
    return build(_read(path), source=str(path))


def selected_theme_path(env=None):
    """Where the theme switcher (role picker, ←/→) saves your choice: a file
    holding a bundled theme's name, next to the user's theme file."""
    return user_theme_path(env).with_name("selected-theme")


def selected_theme(env=None):
    """The bundled theme picked with the switcher, or None."""
    try:
        name = selected_theme_path(env).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return name if name and (THEMES_DIR / f"{name}.yaml").is_file() else None


def save_selected_theme(name, env=None):
    path = selected_theme_path(env)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{name}\n", encoding="utf-8")


def load(choice=None, env=None, warn=None, selected=None):
    """The theme to use. With `choice` (--theme) or QA_HARNESS_THEME: that theme
    on top of the default. Otherwise: the default, then the theme picked with
    the switcher (`selected`, or the saved one), then the user's theme file.
    Never raises for a bad user theme: `warn(message)` is called and the
    default is returned."""
    env = os.environ if env is None else env
    base_path = THEMES_DIR / f"{DEFAULT}.yaml"
    base = _read(base_path)
    try:
        chosen = choice or env.get(ENV_VAR)
        if chosen:
            path = _resolve(chosen, env)
            return build(_merge(base, _read(path)), source=str(path))
        merged, source = base, str(base_path)
        picked = selected or selected_theme(env)
        if picked and picked != DEFAULT:
            path = _resolve(picked, env)
            merged, source = _merge(merged, _read(path)), str(path)
        user = user_theme_path(env)
        if user.is_file():
            merged, source = _merge(merged, _read(user)), str(user)
        return build(merged, source=source)
    except (OSError, yaml.YAMLError, ThemeError) as exc:
        if warn:
            warn(f"{exc}; using the default theme")
        return build(base, source=str(base_path))


def switchable():
    """Bundled theme names for the switcher, the default first."""
    names = available()
    return [DEFAULT] + [n for n in names if n != DEFAULT]


def build(raw, source=""):
    """Check a (merged) theme mapping and turn it into a Theme. Raises ThemeError."""
    if not isinstance(raw, dict):
        raise ThemeError(f"{source}: a theme must be a mapping of keys to values")
    unknown = set(raw) - KEYS
    if unknown:
        raise ThemeError(f"{source}: unknown key(s) {sorted(unknown)}; allowed: {sorted(KEYS)}")

    # Design tokens: the raw colours (e.g. primary_content). Palette roles (text,
    # accent, border, ...) are a colour or the name of a token or another role,
    # so components follow the tokens.
    tokens = {}
    for name, value in _mapping(raw, "tokens", source).items():
        _colour(value, f"tokens.{name}", source)
        tokens[name] = str(value)
    roles = {name: str(value) for name, value in _mapping(raw, "palette", source).items()}

    def resolve(name, value, seen):
        if value in tokens:
            return tokens[value]
        if value in roles:
            if value in seen:
                raise ThemeError(f"{source}: palette.{name}: refers to itself in a loop ({' -> '.join(seen)})")
            return resolve(name, roles[value], seen + [value])
        _colour(value, f"palette.{name}", source)
        return value

    palette = {name: resolve(name, value, [name]) for name, value in roles.items()}
    names = {**tokens, **palette}  # usable in styles and terminal colours

    def expand(style):
        return " ".join(names.get(word, word) for word in str(style).split())

    styles = {}
    for name, value in _mapping(raw, "styles", source).items():
        styles[name] = expand(value)
        try:
            Style.parse(styles[name])
        except StyleSyntaxError as exc:
            raise ThemeError(f"{source}: styles.{name}: {exc}") from None

    terminal = {}
    for key, value in _mapping(raw, "terminal", source).items():
        if key not in TERMINAL_KEYS:
            raise ThemeError(f"{source}: unknown terminal.{key}; allowed: {sorted(TERMINAL_KEYS)}")
        terminal[key] = _colour(names.get(str(value), value), f"terminal.{key}", source)

    spinner = str(raw.get("spinner") or "dots")
    if spinner not in SPINNERS:
        raise ThemeError(f"{source}: spinner {spinner!r} doesn't exist; see `python -m rich.spinner`")

    box_name = str(raw.get("box") or "rounded_bottom")
    shape = CUSTOM_BOXES.get(box_name.lower()) or getattr(rich_box, box_name.upper(), None)
    if not isinstance(shape, rich_box.Box):
        raise ThemeError(f"{source}: box {box_name!r} isn't a box style; try {', '.join(BOX_STYLES)}")

    return Theme(
        name=str(raw.get("name") or Path(source).stem),
        source=source,
        palette=palette,
        tokens=tokens,
        styles=styles,
        terminal=terminal,
        symbols=dict(_mapping(raw, "symbols", source)),
        text=dict(_mapping(raw, "text", source)),
        spinner=spinner,
        box=shape,
        code_theme=str(raw.get("code_theme") or "ansi_dark"),
    )


def _resolve(choice, env):
    path = Path(choice).expanduser()
    if path.suffix in {".yaml", ".yml"} or path.is_file():
        return path
    bundled = THEMES_DIR / f"{choice}.yaml"
    if not bundled.is_file():
        raise ThemeError(f"no theme called {choice!r} (bundled: {', '.join(available())})")
    return bundled


def _read(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _merge(base, override):
    """Deep-merge override onto base. A None value clears the key (terminal: null)."""
    if not isinstance(override, dict):
        return override
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _mapping(raw, key, source):
    value = raw.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ThemeError(f"{source}: {key} must be a mapping")
    return value


def _colour(value, where, source):
    """Validate a colour; return it as #rrggbb."""
    try:
        return Color.parse(str(value)).get_truecolor().hex
    except ColorParseError:
        raise ThemeError(f"{source}: {where}: {value!r} is not a colour") from None
