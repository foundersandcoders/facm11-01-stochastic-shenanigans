"""Everything the harness shows in the terminal, as a package: shared state (state),
terminal I/O (term), key reading (keys), rendering helpers (render), one-line
questions (ask), one module per component (components/), and assembled views
(screens). Colours, symbols and wording come from the active theme
(harness/theme.py; default harness/themes/sandstorm.yaml).

Two modes: styled (a terminal with styling on) and plain (--plain, pipes, CI,
tests), which keeps the plain text output. This module re-exports every name, so
`from harness import ui` and `ui.<name>` keep working; component modules are
`ui.components.<module>`."""

from harness.ui import (
    ask,  # noqa: F401
    keys,  # noqa: F401
    render,  # noqa: F401
    screens,  # noqa: F401
    state,  # noqa: F401
    term,  # noqa: F401
)
from harness.ui.ask import (  # noqa: F401
    exit_key,
    read_line,
    wait_for_exit_key,
)
from harness.ui.components.box import (  # noqa: F401
    Boxed,
)
from harness.ui.components.bubbles import (  # noqa: F401
    BUBBLE_WIDTH,
    BubbleFrame,
    _BubbleRows,
    show_user_message,
)
from harness.ui.components.dialogs import (  # noqa: F401
    _accepted,
    _approval_box,
    _show_details,
    approve,
    confirm_exit,
    show_env_problems,
)
from harness.ui.components.header import (  # noqa: F401
    HeaderBar,
    header_bar,
    set_header,
    show_header,
)
from harness.ui.components.input_box import (  # noqa: F401
    INPUT_MIN_WIDTH,
    _word_wrap_processor,
    ask_prompt,
    input_app,
    input_box,
    input_box_width,
    read_in_box,
    rows_added_by_rewrap,
    word_wrap_padding,
)
from harness.ui.components.loading import (  # noqa: F401
    LOADING_MIN_SECONDS,
    LOADING_SINCE_ENV,
    LOGGING_OFF_MIN_SECONDS,
    adopt_terminal_frame,
    leave_terminal_frame,
    loading,
    loading_lines,
    loading_screen,
    logging_off,
)
from harness.ui.components.picker import (  # noqa: F401
    can_pick,
    menu,
    pick,
    preview_theme,
)
from harness.ui.components.reply import (  # noqa: F401
    Reply,
    ReplyMarkdown,
    ShowProgress,
    _ReplyTable,
    end_block,
    paused,
    reply,
    separate_tables,
    split_finished_blocks,
)
from harness.ui.components.status import (  # noqa: F401
    blank,
    info,
    note,
    status,
)
from harness.ui.keys import (  # noqa: F401
    _single_keys,
    decode_key,
    decode_windows_key,
    split_keys,
)
from harness.ui.render import (  # noqa: F401
    _LastLines,
    _Trimmed,
    pt_fragments,
    pt_style,
)
from harness.ui.screens import (  # noqa: F401
    redraw_last_view,
    show_info,
)
from harness.ui.state import (  # noqa: F401
    Screen,
    _rebuild,
    _symbol,
    _text,
    current_theme,
    is_plain,
    make_console,
    screen,
    set_plain,
    set_verbose,
    use_theme,
    wording,
)
from harness.ui.term import (  # noqa: F401
    _RESET_COLOURS,
    _SET_BG,
    _SET_CURSOR,
    _SET_FG,
    RESET_TERMINAL,
    _isatty,
    _write_terminal,
    clear_screen,
    paint_terminal,
    restore_terminal,
    terminal_codes,
)
