import curses
import itertools
import logging
import os
import re
import sys
import unicodedata
from _curses import window
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from itertools import groupby
from types import MappingProxyType
from typing import Any, cast

from tg import config, icons, images, utils
from tg.buttons import Button, msg_buttons
from tg.colors import (
    bold,
    cyan,
    dim,
    get_color,
    green,
    magenta,
    parse_bg,
    parse_fg,
    parse_style,
    red,
    reverse,
    white,
    yellow,
)
from tg.input import Editor, is_control, scroll_line
from tg.models import Model, UserModel
from tg.msg import MsgProxy, plain_text
from tg.tdlib import ChatType, get_chat_type, is_group
from tg.utils import (
    Span,
    char_width,
    clusters,
    entity_ranges,
    get_color_by_str,
    is_emoji_cluster,
    num,
    reshape_rtl,
    string_len_dwc,
    truncate_to_len,
    wrap_spans,
)

log = logging.getLogger(__name__)

SELECTED = parse_style(config.SELECTED_STYLE)
SELECTED_BG = parse_bg(config.SELECTED_STYLE)
SELECTED_FG = parse_fg(config.SELECTED_STYLE)


def edited_mark() -> str:
    mark = config.MSG_FLAGS.get("edited", EDITED_GLYPH).replace("\ufe0f", "")
    mark = truncate_to_len(mark, 1)
    return mark if string_len_dwc(mark) == 1 else EDITED_GLYPH


def cursor_mark(mark: str | None) -> str:
    """Mark of the selected row of a pane: its own one or CURSOR_MARK"""
    return (config.CURSOR_MARK if mark is None else mark) or ""


def header_indent() -> int:
    """Columns in front of a msg header: the cursor mark and a space"""
    mark = cursor_mark(config.MSG_CURSOR_MARK)
    return string_len_dwc(mark) + 1 if mark else 0


def title_attr() -> int:
    color = cyan if config.TITLE_COLOR is None else config.TITLE_COLOR
    return get_color(color, -1) | bold


def selected_color(fg: int, is_selected: bool) -> int:
    if not is_selected:
        return get_color(fg, -1)
    bg = -1 if SELECTED_BG is None else SELECTED_BG
    return get_color(fg, bg) | SELECTED


Line = list[Span]

BOLD = 1
ITALIC = 2
UNDERLINE = 4
CODE = 8
DIM = 16
TIME = 32
NAME = 64
FLAGS = 128
INDENT = 256
GUTTER = 512
REACTION = 1024
HEART = 2048
MINE = 4096
QUOTE = 8192
KIND = 16384
HLINE = 32768
IMAGE = 65536
# text of a msg, below the bits of a color or of a file
BODY = 1 << 17

STYLE_ATTRS = (
    (BOLD, curses.A_BOLD),
    (ITALIC, getattr(curses, "A_ITALIC", 0)),
    (UNDERLINE, curses.A_UNDERLINE),
    (DIM, curses.A_DIM),
)

ENTITY_STYLES = {
    "textEntityTypeBold": BOLD,
    "textEntityTypeItalic": ITALIC,
    "textEntityTypeUnderline": UNDERLINE,
    "textEntityTypeCode": CODE,
    "textEntityTypePre": CODE,
    "textEntityTypePreCode": CODE,
    "textEntityTypeUrl": UNDERLINE,
    "textEntityTypeTextUrl": UNDERLINE,
    "textEntityTypeEmailAddress": UNDERLINE,
    "textEntityTypeSpoiler": DIM,
    "textEntityTypeBlockQuote": ITALIC,
    "textEntityTypeExpandableBlockQuote": ITALIC,
}

MSG_INDENT = 3
FILLER = INDENT | HLINE
NEW_GLYPH = "●"
MSG_ARROWS = {"incoming": "←", "outgoing": "→"}
MSG_DATE_FORMATS = {"today": "%H:%M", "year": "%d%b %H:%M", "older": "%d%b%y %H:%M"}
MSG_TIME_FORMATS = dict.fromkeys(MSG_DATE_FORMATS, "%H:%M")
MSG_TITLE = "{title}: {status}"
LAST_SEEN = "last seen "
SCROLL_OFF = 3
VALUE_SHIFT = 18
EDITED_GLYPH = "✎"
KIND_LABELS = {"recording": "video note", "animation": "GIF"}
PREVIEW_ROWS = 2
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
REACTION_LABELS = {"reactionTypeCustomEmoji": "◆", "reactionTypePaid": "⭐"}
PREVIEW_TITLE = 80
PREVIEW_DESCRIPTION = 160


CHAT_DATE_FORMATS = {"today": "%H:%M", "year": "%d %b", "older": "%d %b %y"}
BRIEF_DATE = 101
BRIEF_SEEN = 94
BRIEF_MUTED = 238
BRIEF_FLAGS = {"unseen": "U", "muted": "M"}

MAX_KEYBINDING_LENGTH = 5
MULTICHAR_KEYBINDINGS = ["dd", "sd", "sp", "sa", "sv", "sn", "Cs", "Cg"]


WHEEL_KEYS = {64: "<Up>", 65: "<Down>"}
SCHEME_REPORT = "[?997;"
BACKGROUND_REPORT = "]11;"
TERMINAL_REPORTS = ((SCHEME_REPORT, ("n",)), (BACKGROUND_REPORT, ("\x07", "\x1b\\")))
SPECIAL_KEYS = {
    curses.KEY_DOWN: "<Down>",
    curses.KEY_UP: "<Up>",
    curses.KEY_LEFT: "<Left>",
    curses.KEY_RIGHT: "<Right>",
    curses.KEY_NPAGE: "J",
    curses.KEY_PPAGE: "K",
}


def key_name(ch: str) -> str:
    code = ord(ch)
    if code < 32:
        return f"^{chr(code + 64)}"
    if code == 127:
        return "^?"
    return ch


STAMPED_WINS: list["Win"] = []


class Win:
    """Proxy for win object to log error and continue working"""

    def __init__(self, win: window, screen: window | None = None) -> None:
        self.win = win
        self.screen = screen
        self.stamps: dict[tuple[int, int], tuple[str, int]] = {}
        if screen is not None:
            STAMPED_WINS.append(self)

    def addstr(self, y: int, x: int, _str: str, attr: int = 0) -> None:
        if self in STAMPED_WINS and utils.EMOJI_CLUSTERS:
            _str = self._take_stamps(y, x, _str, attr)
        try:
            return self.win.addstr(y, x, _str, attr)
        except Exception:
            log.exception(f"Error drawing: {y=}, {x=}, {_str=}, {attr=}")

    def hline(self, y: int, x: int, ch: int, n: int) -> None:
        try:
            self.win.hline(y, x, ch, n)
        except Exception:
            log.exception(f"Error drawing line: {y=}, {x=}, {n=}")

    def _take_stamps(self, y: int, x: int, text: str, attr: int) -> str:
        if not text:
            return text
        parts = clusters(text)
        end = x + sum(char_width(c) for c in parts)
        self._drop_stamps([k for k in self.stamps if k[0] == y and x - 1 <= k[1] < end])
        max_y, max_x = self.win.getmaxyx()
        out = []
        col = x
        for cluster in parts:
            width = char_width(cluster)
            if is_emoji_cluster(cluster):
                if y < max_y and col + width <= max_x:
                    self.stamps[(y, col)] = (cluster, attr)
                cluster = " " * width
            out.append(cluster)
            col += width
        return "".join(out)

    def _drop_stamps(self, keys: list[tuple[int, int]]) -> None:
        for key in keys:
            del self.stamps[key]
        top, left = self.win.getbegyx()
        rows, cols = self.screen.getmaxyx() if self.screen else (0, 0)
        if left + self.win.getmaxyx()[1] > cols:
            return
        for y in {y for y, _ in keys if top + y < rows}:
            try:
                with utils.SCREEN_LOCK:
                    self.win.redrawln(y, 1)
            except curses.error:
                pass

    def drop_all_stamps(self) -> None:
        self._drop_stamps(list(self.stamps))

    def draw_stamps(self) -> None:
        top, left = self.win.getbegyx()
        rows, cols = self.screen.getmaxyx() if self.screen else (0, 0)
        out = [
            f"\x1b[{top + y + 1};{left + x + 1}H{sgr(attr)}{cluster}"
            for (y, x), (cluster, attr) in list(self.stamps.items())
            if top + y < rows and left + x + 2 <= cols
        ]
        if out:
            with utils.SCREEN_LOCK:
                os.write(sys.stdout.fileno(), f"\x1b7{''.join(out)}\x1b8".encode())

    def erase(self) -> None:
        self.win.erase()
        self.drop_all_stamps()

    def clear(self) -> None:
        self.win.clear()
        self.drop_all_stamps()

    def refresh(self) -> None:
        with utils.SCREEN_LOCK:
            if curses.isendwin():
                self.win.noutrefresh()
                return
            with utils.one_frame():
                self.win.refresh()
                self.draw_stamps()

    def noutrefresh(self) -> None:
        with utils.SCREEN_LOCK:
            self.win.noutrefresh()

    def __getattribute__(self, name: str) -> Any:
        if name in (
            "win",
            "screen",
            "addstr",
            "hline",
            "stamps",
            "_take_stamps",
            "_drop_stamps",
            "drop_all_stamps",
            "draw_stamps",
            "erase",
            "clear",
            "refresh",
            "noutrefresh",
        ):
            return object.__getattribute__(self, name)
        return self.win.__getattribute__(name)


def sgr(attr: int) -> str:
    codes = ["0"]
    if attr & curses.A_BOLD:
        codes.append("1")
    if attr & curses.A_DIM:
        codes.append("2")
    if attr & getattr(curses, "A_ITALIC", 0):
        codes.append("3")
    if attr & (curses.A_REVERSE | curses.A_STANDOUT):
        codes.append("7")
    pair = (attr & curses.A_COLOR) >> 8
    try:
        fg, bg = curses.pair_content(pair) if pair else (-1, -1)
    except (curses.error, ValueError):
        fg, bg = -1, -1
    for color, base in ((fg, 30), (bg, 40)):
        if color < 0:
            codes.append(str(base + 9))
        elif color < 8:
            codes.append(str(base + color))
        elif color < 16:
            codes.append(str(base + 60 + color - 8))
        else:
            codes.append(f"{base + 8};5;{color}")
    return f"\x1b[{';'.join(codes)}m"


def draw_stamps() -> None:
    """Draw emoji sequences that curses would misplace straight onto the terminal"""
    for win in STAMPED_WINS:
        win.draw_stamps()


class View:
    title_cmd: utils.TitleCmd | None = None

    def __init__(
        self,
        stdscr: window,
        chat_view: "ChatView",
        msg_view: "MsgView",
        status_view: "StatusView",
        title_cmd: utils.TitleCmd | None = None,
    ) -> None:
        curses.noecho()
        curses.cbreak()
        stdscr.keypad(True)
        curses.curs_set(0)

        curses.start_color()
        curses.use_default_colors()
        # init white color first to initialize colors correctly
        get_color(white, -1)
        utils.IMAGES = msg_view.images.enabled = images.supported()

        utils.mouse(True)
        utils.theme_reports(True)
        self.on_scheme_change: Callable[[], None] = lambda: None
        self.on_background: Callable[[bool], None] = lambda _: None
        status_view.on_report = self.handle_report
        self.mouse = (-1, -1)
        self.stdscr = stdscr
        self.chats = chat_view
        self.msgs = msg_view
        self.status = status_view
        self.max_read = 2048
        self.resize_handler = self.resize
        self.screen_lock = utils.SCREEN_LOCK
        self.keys = status_view.keys
        self.title = ""
        self.title_cmd = title_cmd

    def set_title(self, title: str) -> None:
        if not config.TERMINAL_TITLE or title == self.title:
            return
        self.title = title
        safe = CONTROL_RE.sub(" ", title)
        if self.title_cmd:
            self.title_cmd.set(safe)
            return
        with utils.SCREEN_LOCK:
            os.write(sys.stdout.fileno(), f"\x1b]2;{safe}\x07".encode())

    @staticmethod
    def draw_stamps() -> None:
        draw_stamps()

    def resize_stub(self) -> None:
        pass

    def resize(self) -> None:
        curses.endwin()
        self.stdscr.refresh()

    def clear_on_next_draw(self) -> None:
        """Clear the terminal, with any text it was told to protect from erasing"""
        with self.screen_lock:
            if not curses.isendwin():
                utils.write_terminal(utils.UNPROTECT)
            self.stdscr.clearok(True)

    def _mouse_event(self, prefix: str) -> str | None:
        report = read_mouse_report(self.keys, prefix)
        if report is None:
            return None
        key, position = report
        if key == "<Mouse>":
            self.mouse = position
        return key

    def handle_report(self, report: tuple[str, str]) -> None:
        kind, body = report
        if kind == SCHEME_REPORT:
            self.on_scheme_change()
        elif (light := utils.is_light(f"{kind}{body}".encode())) is not None:
            self.on_background(light)

    def _terminal_report(self) -> bool:
        report = read_terminal_report(self.keys)
        if report is not None:
            self.handle_report(report)
        return report is not None

    def get_key(self) -> str:
        while True:
            try:
                ch = self.keys.get_wch()
            except curses.error:
                return "UNKNOWN"
            if ch != "\x1b" or not self._terminal_report():
                break
        if ch == "\x1b" and (mouse := self._mouse_event("[<")):
            return mouse
        if ch == curses.KEY_MOUSE:
            return self._mouse_event("") or "UNKNOWN"
        if isinstance(ch, int):
            return SPECIAL_KEYS.get(ch, "UNKNOWN")
        return config.KEY_ALIASES.get(key_name(ch), key_name(ch))

    def get_keys(
        self, on_prefix: Callable[[str], None] | None = None
    ) -> tuple[int, str]:
        keys = repeat_factor = ""
        reads = 0

        while reads < MAX_KEYBINDING_LENGTH:
            try:
                ch = self.keys.get_wch()
            except curses.error:
                break
            log.debug("raw ch: %r", ch)
            if ch == "\x1b" and (mouse := self._mouse_event("[<")):
                return 1, mouse
            if ch == "\x1b" and self._terminal_report():
                continue
            reads += 1
            if ch == curses.KEY_MOUSE:
                return 1, self._mouse_event("") or "UNKNOWN"
            if isinstance(ch, int):
                keys += SPECIAL_KEYS.get(ch, "")
                break
            key = config.KEY_ALIASES.get(key_name(ch), key_name(ch))
            if key.isdigit():
                repeat_factor += key
                continue
            keys += key
            # if match found or there are not any shortcut matches at all
            if all(p == keys or not p.startswith(keys) for p in MULTICHAR_KEYBINDINGS):
                break
            if on_prefix:
                on_prefix(keys)

        return cast(int, num(repeat_factor, default=1)), keys or "UNKNOWN"


def read_report(win: "window | Win", prefix: str, ends: tuple[str, ...]) -> str | None:
    """Read the rest of a terminal report after ESC, or put the keys back"""
    win.nodelay(True)
    read: list[str | int] = []
    seq = ""
    try:
        while len(read) < 40:
            ch = win.get_wch()
            read.append(ch)
            seq = "".join(c for c in read if isinstance(c, str))
            started = seq.startswith(prefix) or prefix.startswith(seq)
            done = len(seq) > len(prefix) and seq.endswith(ends)
            if isinstance(ch, int) or not started or done:
                break
    except curses.error:
        pass
    finally:
        win.nodelay(False)
    complete = len(seq) == len(read) and len(seq) > len(prefix)
    if not (complete and seq.startswith(prefix) and seq.endswith(ends)):
        if prefix:
            for ch in reversed(read):
                curses.unget_wch(ch) if isinstance(ch, str) else curses.ungetch(ch)
        return None
    return seq[len(prefix) :]


def read_terminal_report(win: "window | Win") -> tuple[str, str] | None:
    for prefix, ends in TERMINAL_REPORTS:
        body = read_report(win, prefix, ends)
        if body is not None:
            end = next(e for e in ends if body.endswith(e))
            return prefix, body[: -len(end)]
    return None


def read_mouse_report(
    win: "window | Win", prefix: str
) -> tuple[str, tuple[int, int]] | None:
    seq = read_report(win, prefix, ("M", "m"))
    if seq is None:
        return None
    try:
        button, x, y = (int(part) for part in seq[:-1].split(";"))
    except ValueError:
        return "UNKNOWN", (-1, -1)
    if button == 0 and seq.endswith("M"):
        return "<Mouse>", (x - 1, y - 1)
    return WHEEL_KEYS.get(button, "UNKNOWN"), (-1, -1)


class StatusView:
    def __init__(self, stdscr: window) -> None:
        self.h = 1
        self.w = curses.COLS
        self.y = curses.LINES - 1
        self.x = 0
        self.stdscr = stdscr
        self.win = Win(stdscr.subwin(self.h, self.w, self.y, self.x), stdscr)
        self.keys = curses.newpad(1, 1)
        self.keys.keypad(True)
        self._refresh = self.win.refresh
        self.busy = False
        self.on_report: Callable[[tuple[str, str]], None] = lambda _: None
        self.on_close: Callable[[], None] = lambda: None

    def resize(self, rows: int, cols: int) -> None:
        self.w = cols - 1
        self.y = rows - 1
        self.win.resize(self.h, self.w)
        self.win.mvwin(self.y, self.x)

    def draw(self, msg: str = "", clear: bool = True) -> None:
        with utils.SCREEN_LOCK:
            if self.busy:
                return
            if clear:
                self._wipe()
            else:
                self.win.erase()
            text = truncate_to_len(msg.replace("\n", " "), max(self.w - 1, 0))
            self.win.addstr(0, 0, text)
            self._refresh()

    def get_input(
        self,
        prefix: str = "",
        editor: Editor | None = None,
        pick_emoji: Callable[[], str] | None = None,
        pick_member: Callable[[], str] | None = None,
    ) -> str | None:
        self.busy = True
        utils.mouse(False)
        paste_mode(True)
        utils.show_cursor(True)
        ed = editor or Editor()

        try:
            while True:
                with utils.SCREEN_LOCK:
                    self.win.erase()
                    line, cursor = scroll_line(ed, prefix, self.w)
                    self.win.addstr(0, 0, line)
                    if prefix and config.PROMPT_COLOR is not None:
                        attr = get_color(config.PROMPT_COLOR, -1) | bold
                        self.win.addstr(0, 0, prefix, attr)
                    self.win.move(0, min(cursor, max(self.w - 1, 0)))
                    self.win.refresh()
                try:
                    key = self.keys.get_wch()
                except curses.error:
                    continue
                action = self._input_key(key, ed)
                if action == "enter":
                    break
                if action == "cancel":
                    return None
                pick = {":": pick_emoji, "@": pick_member}.get(str(key))
                if pick and ed.text[: ed.pos - 1][-1:] in ("", " "):
                    self._insert_picked(ed, pick)
        finally:
            with utils.SCREEN_LOCK:
                self._wipe()
            utils.show_cursor(False)
            curses.cbreak()
            curses.noecho()
            paste_mode(False)
            utils.mouse(True)
            self.busy = False
            self.on_close()

        return ed.text

    def _insert_picked(self, ed: Editor, pick: Callable[[], str]) -> None:
        picked = pick()
        utils.mouse(False)
        paste_mode(True)
        utils.show_cursor(True)
        if picked:
            ed.backspace()
            ed.insert(picked)

    def _input_key(self, key: str | int, ed: Editor) -> str | None:
        if key == curses.KEY_MOUSE:
            read_mouse_report(self.keys, "")
            return None
        if isinstance(key, int):
            if key == curses.KEY_ENTER:
                return "enter"
            name = curses.keyname(key).decode(errors="replace")
            if action := SPECIAL_ACTIONS.get(key) or NAMED_ACTIONS.get(name):
                getattr(ed, action)()
            return None
        if key == "\x1b":
            return self._escape(ed)
        code = ord(key)
        if code in (10, 13):
            return "enter"
        if code == 7:
            return "cancel"
        if action := CTRL_ACTIONS.get(code):
            getattr(ed, action)()
        elif not is_control(key):
            ed.insert(key)
        return None

    def _escape(self, ed: Editor) -> str | None:
        if read_mouse_report(self.keys, "[<"):
            return None
        if report := read_terminal_report(self.keys):
            self.on_report(report)
            return None
        seq = self._read_escape()
        if seq is None:
            return "cancel"
        if seq == "[200~":
            ed.insert(self._read_paste().rstrip("\r\n"))
        elif action := ESCAPE_ACTIONS.get(seq):
            getattr(ed, action)()
        return None

    def _read_escape(self) -> str | None:
        self.keys.nodelay(True)
        seq = ""
        try:
            while len(seq) < 16:
                ch = self.keys.get_wch()
                if isinstance(ch, int):
                    if not seq:
                        seq = ALT_SPECIAL.get(ch, f"<{ch}>")
                    break
                seq += ch
                if not seq.startswith("[") or (len(seq) > 1 and "@" <= ch <= "~"):
                    break
        except curses.error:
            pass
        finally:
            self.keys.nodelay(False)
        return seq or None

    def _read_paste(self) -> str:
        end = "\x1b[201~"
        buff = ""
        self.keys.timeout(500)
        try:
            while not buff.endswith(end):
                ch = self.keys.get_wch()
                if isinstance(ch, str):
                    buff += ch
        except curses.error:
            pass
        finally:
            self.keys.timeout(-1)
        return buff.removesuffix(end)

    def _wipe(self) -> None:
        if utils.EMOJI_CLUSTERS:
            self.win.erase()
        else:
            self.win.clear()


def paste_mode(on: bool) -> None:
    utils.write_terminal("\x1b[?2004h" if on else "\x1b[?2004l")


CTRL_ACTIONS = {
    1: "home",
    2: "left",
    4: "delete",
    5: "end",
    6: "right",
    8: "backspace",
    11: "kill_end",
    14: "down",
    16: "up",
    21: "kill_start",
    23: "kill_word",
    127: "backspace",
}
SPECIAL_ACTIONS = {
    curses.KEY_LEFT: "left",
    curses.KEY_RIGHT: "right",
    curses.KEY_UP: "up",
    curses.KEY_DOWN: "down",
    curses.KEY_HOME: "home",
    curses.KEY_END: "end",
    curses.KEY_BACKSPACE: "backspace",
    curses.KEY_DC: "delete",
}
NAMED_ACTIONS = {
    "kLFT3": "word_left",
    "kLFT5": "word_left",
    "kRIT3": "word_right",
    "kRIT5": "word_right",
}
ALT_SPECIAL = {
    curses.KEY_BACKSPACE: "\x7f",
    curses.KEY_LEFT: "b",
    curses.KEY_RIGHT: "f",
    curses.KEY_DC: "d",
}
ESCAPE_ACTIONS = {
    "b": "word_left",
    "f": "word_right",
    "d": "kill_word_forward",
    "\x7f": "kill_word",
    "\x08": "kill_word",
    "[A": "up",
    "[B": "down",
    "[C": "right",
    "[D": "left",
    "[H": "home",
    "[F": "end",
    "[3~": "delete",
    "[1;3D": "word_left",
    "[1;5D": "word_left",
    "[1;3C": "word_right",
    "[1;5C": "word_right",
}


def _is_emoji(cluster: str) -> bool:
    return is_emoji_cluster(cluster) or (
        char_width(cluster) == 2 and unicodedata.category(cluster[0]) == "So"
    )


class ChatView:
    full = False

    def __init__(self, stdscr: window, model: Model) -> None:
        self.stdscr = stdscr
        self.h = 0
        self.w = 0
        self.win = Win(stdscr.subwin(self.h, self.w, 0, 0), stdscr)
        self._refresh = self.win.refresh
        self.model = model

    def resize(self, rows: int, cols: int, width: int) -> None:
        self.h = rows - 1
        self.w = width
        self.full = width >= cols
        if width:
            self.win.resize(self.h, self.w)

    def page_size(self) -> int:
        return max(1, (self.h - 1) // self._rows())

    def slot_at(self, x: int, y: int) -> int | None:
        if not 0 <= x < self.w - 1 or not 1 <= y < self.h:
            return None
        slot = (y - 1) // self._rows()
        return slot if slot < self.page_size() else None

    @staticmethod
    def _rows() -> int:
        return 2 if config.CHAT_ROWS > 1 and config.CHAT_PREVIEW else 1

    def _msg_color(self, is_selected: bool = False) -> int:
        return selected_color(white, is_selected)

    def _unread_color(self, is_selected: bool = False) -> int:
        return selected_color(magenta, is_selected)

    def _put(self, y: int, x: int, text: str, attr: int, end: int) -> int:
        room = end - x
        if room <= 0 or not text:
            return x
        if string_len_dwc(text) > room:
            text = truncate_to_len(text, room - 1) + "…"
        if not attr & dim:
            self.win.addstr(y, x, text, attr)
            return x + string_len_dwc(text)
        for is_emoji, run in groupby(clusters(text), _is_emoji):
            part = "".join(run)
            self.win.addstr(y, x, part, attr & ~dim if is_emoji else attr)
            x += string_len_dwc(part)
        return x

    def _put_right(self, y: int, end: int, text: str, attr: int) -> int:
        if not text.strip():
            return end
        x = max(0, end - string_len_dwc(text))
        self.win.addstr(y, x, truncate_to_len(text, end - x), attr)
        return x

    def draw(
        self, current: int, chats: list[dict[str, Any]], title: str = "Chats"
    ) -> None:
        if not self.w:
            self.win.drop_all_stamps()
            return
        self.win.erase()
        width = self.w - 1
        rows = self._rows()

        if not self.full:
            self.win.vline(0, width, curses.ACS_VLINE, self.h)
        self.win.addstr(0, 0, title.center(width)[:width], title_attr())

        date_width = max((string_len_dwc(get_date(chat)) for chat in chats), default=0)
        for i, chat in enumerate(chats):
            y = 1 + i * rows
            if y + rows > self.h:
                break
            is_selected = i == current
            if is_selected and SELECTED_BG is not None:
                for row in range(rows):
                    self.win.addstr(y + row, 0, " " * width, self._msg_color(True))
            if not config.CHAT_PREVIEW:
                self._draw_brief_row(y, width, chat, is_selected, date_width)
            elif rows == 2:
                self._draw_two_rows(y, width, chat, is_selected)
            else:
                self._draw_one_row(y, width, chat, is_selected, date_width)

        self._refresh()

    def _title_attr(self, chat: dict[str, Any], title: str, is_selected: bool) -> int:
        mine = self.model.is_me(chat["id"])
        kind = chat_kind(chat)
        type_colors = config.CHAT_TYPE_COLORS or {}
        if kind == "private" and "bot" in type_colors:
            kind = "bot" if self.model.users.is_bot(chat["id"]) else kind
        if kind == "private" and "online" in type_colors:
            kind = "online" if self.model.users.is_online(chat["id"]) else kind
        color = type_colors.get(kind)
        if color is None or (mine and config.MY_COLOR is not None):
            color = name_color(title, mine)
        attr = selected_color(color, is_selected)
        return attr | bold if self._is_unread(chat) else attr

    def _chat_icon(self, chat: dict[str, Any]) -> str:
        """Icon of the type of the chat and a space, as wide for every type so
        that titles line up; empty without CHAT_TYPE_ICONS"""
        type_icons = config.CHAT_TYPE_ICONS or {}
        if not type_icons:
            return ""
        kind = chat_kind(chat)
        if kind == "private" and "saved" in type_icons:
            kind = "saved" if self.model.is_me(chat["id"]) else kind
        if kind == "private" and "bot" in type_icons:
            kind = "bot" if self.model.users.is_bot(chat["id"]) else kind
        if kind == "secret" and kind not in type_icons:
            kind = "private"
        icon = type_icons.get(kind) or ""
        width = max(string_len_dwc(glyph) for glyph in type_icons.values())
        return icon + " " * (width - string_len_dwc(icon) + 1)

    def _sender_attr(self, chat: dict[str, Any], sender: str, is_selected: bool) -> int:
        msg = chat.get("last_message") or {}
        mine = self.model.is_me(msg.get("sender_id", {}).get("user_id"))
        return selected_color(name_color(sender, mine), is_selected)

    def _preview_attr(self, is_selected: bool) -> int:
        return self._msg_color(is_selected) | dim

    def _draw_two_rows(
        self, y: int, width: int, chat: dict[str, Any], is_selected: bool
    ) -> None:
        title = reshape_rtl(self.model.chat_title(chat))
        sender, text = self._get_last_msg_data(chat)

        end = self._put_right(
            y, width, f" {get_date(chat)}", selected_color(cyan, is_selected)
        )
        online = self._online_label(chat)
        end -= 1 + string_len_dwc(online)
        attr = self._title_attr(chat, title, is_selected)
        x = self._put(y, 0, self._chat_icon(chat), attr, end)
        x = self._put(y, x, title, attr, end)
        self._put(
            y, x, online, selected_color(green, is_selected), x + string_len_dwc(online)
        )

        y += 1
        action = _get_action_label(self.model.users, chat)
        prefix = f"{sender}: " if sender else ""
        preview = action or f"{prefix}{text or ''}"
        preview_room = min(string_len_dwc(preview), max(1, (width - 2) // 2))
        flags = self._status_flags(chat, counter=self._counter_flags(chat))
        status = self._fit_flags(flags, width - 2 - preview_room)
        end = self._put_right(y, width, status, self._unread_color(is_selected))
        if action:
            self._put(y, 2, action, self._unread_color(is_selected), end)
            return
        x = self._put(
            y, 2, prefix, self._sender_attr(chat, sender or "", is_selected), end
        )
        self._put(y, x, text or "", self._preview_attr(is_selected), end)

    def _draw_one_row(
        self,
        y: int,
        width: int,
        chat: dict[str, Any],
        is_selected: bool,
        date_width: int,
    ) -> None:
        title = reshape_rtl(self.model.chat_title(chat))
        sender, text = self._get_last_msg_data(chat)

        flags = self._status_flags(
            chat,
            _get_action_label(self.model.users, chat),
            self._counter_flags(chat),
        )
        end = self._put_right(
            y,
            width,
            f" {self._flags_label(flags)}",
            self._unread_color(is_selected),
        )
        end -= 1
        x = self._put(
            y,
            0,
            f"{get_date(chat):<{date_width}} ",
            selected_color(cyan, is_selected),
            end,
        )
        attr = self._title_attr(chat, title, is_selected)
        x = self._put(y, x, self._chat_icon(chat), attr, end)
        x = self._put(y, x, title, attr, end)
        x = self._put(
            y, x, self._online_label(chat), selected_color(green, is_selected), end
        )
        if sender:
            x = self._put(
                y, x, f" {sender}:", self._sender_attr(chat, sender, is_selected), end
            )
        self._put(y, x, f" {text or ''}", self._preview_attr(is_selected), end)

    def _draw_brief_row(
        self,
        y: int,
        width: int,
        chat: dict[str, Any],
        is_selected: bool,
        date_width: int,
    ) -> None:
        title = reshape_rtl(self.model.chat_title(chat))
        x = 0
        if mark := cursor_mark(config.CHAT_CURSOR_MARK):
            cursor = mark if is_selected else " " * string_len_dwc(mark)
            x = self._put(
                y, x, f"{cursor} ", selected_color(yellow, is_selected), width
            )
        x = self._put(
            y,
            x,
            f"{get_date(chat):<{date_width}} ",
            selected_color(BRIEF_DATE, is_selected),
            width,
        )
        seen = self.model.users.last_seen(chat["id"])
        x = self._put(y, x, f"{seen} ", selected_color(BRIEF_SEEN, is_selected), width)
        title_attr = self._title_attr(chat, title, is_selected)
        x = self._put(y, x, self._chat_icon(chat), title_attr, width)
        if _get_action_label(self.model.users, chat):
            title_attr |= bold | reverse
        x = self._put(y, x, title, title_attr, width)
        if unread := self._brief_unread(chat):
            if self.model.chats.is_muted(chat):
                attr = selected_color(BRIEF_MUTED, is_selected)
            else:
                attr = selected_color(yellow, is_selected) | bold
            self._put(y, x, f" {unread}", attr, width)

    def _brief_unread(self, chat: dict[str, Any]) -> str:
        if chat["unread_count"]:
            return f"[{chat['unread_count']}]"
        if chat["is_marked_as_unread"]:
            return "[*]"
        flags = self._status_flags(chat)
        for flag, label in BRIEF_FLAGS.items():
            if flag in flags:
                return config.CHAT_FLAGS.get(flag, label)
        return ""

    def _get_last_msg_data(self, chat: dict[str, Any]) -> tuple[str | None, str | None]:
        user, last_msg = get_last_msg(chat, self.model.users)
        last_msg = " ".join(last_msg.split())
        if user and not is_service(MsgProxy(chat["last_message"])):
            chat_type = get_chat_type(chat)
            if chat_type and is_group(chat_type):
                if self.model.is_me(user):
                    return "You", last_msg
                return self.model.users.get_user_label(user), last_msg

        return None, last_msg

    @staticmethod
    def _is_unread(chat: dict[str, Any]) -> bool:
        return bool(chat["is_marked_as_unread"] or chat["unread_count"])

    @staticmethod
    def _flags_label(flags: list[str]) -> str:
        glyphs = (config.CHAT_FLAGS.get(f, icons.CHAT_FLAGS.get(f, f)) for f in flags)
        return " ".join(glyph for glyph in glyphs if glyph)

    def _fit_flags(self, flags: list[str], room: int) -> str:
        label = f" {self._flags_label(flags)}"
        while flags and string_len_dwc(label) > room:
            flags = flags[1:]
            label = f" … {self._flags_label(flags)}".rstrip()
        return label if string_len_dwc(label) <= room else ""

    def _status_flags(
        self,
        chat: dict[str, Any],
        action: str | None = None,
        counter: list[str] | None = None,
    ) -> list[str]:
        flags = []

        msg = chat.get("last_message")
        if (
            msg
            and self.model.is_me(msg["sender_id"].get("user_id"))
            and msg["id"] > chat["last_read_outbox_message_id"]
            and not self.model.is_me(chat["id"])
        ):
            flags.append("unseen")
        elif (
            msg
            and self.model.is_me(msg["sender_id"].get("user_id"))
            and msg["id"] <= chat["last_read_outbox_message_id"]
        ):
            flags.append("seen")

        if action:
            flags.append(action)

        if chat.get("is_pinned"):
            flags.append("pinned")

        if self.model.chats.is_muted(chat):
            flags.append("muted")

        if chat.get("unread_reaction_count"):
            flags.append("reactions")

        flags.extend(counter or [])

        if get_chat_type(chat) == ChatType.chatTypeSecret:
            flags.append("secret")

        return flags

    def _online_label(self, chat: dict[str, Any]) -> str:
        if get_chat_type(chat) != ChatType.chatTypePrivate:
            return ""
        if self.model.is_me(chat["id"]) or not self.model.users.is_online(chat["id"]):
            return ""
        mark = config.CHAT_FLAGS.get("online", icons.CHAT_FLAGS["online"])
        return f" {mark}" if mark else ""

    @staticmethod
    def _counter_flags(chat: dict[str, Any]) -> list[str]:
        if chat["is_marked_as_unread"]:
            return ["unread"]
        if chat["unread_count"]:
            return [str(chat["unread_count"])]
        return []


class MsgView:
    reserved = 0
    top = 1
    last_chat = 0
    last_y: Mapping[int, int] = MappingProxyType({})
    last_at_bottom = True
    last_sel = 0
    read_mark: tuple[int, int] = (0, 0)
    msg_notes: Mapping[int, list[str]] = MappingProxyType({})
    # (column, text): what is around the name of the chat in the title
    title_parts: tuple[tuple[int, str], ...] = ()
    # (chat id, msg id): the msg shown in full on request, msgs with lines left out
    expanded: tuple[int, int] | None = None
    expand_all = False
    cut_msgs: frozenset[tuple[int, int]] = frozenset()
    # those of them that the pane is too small for, even in full
    tall_msgs: frozenset[tuple[int, int]] = frozenset()

    def __init__(
        self,
        stdscr: window,
        model: Model,
    ) -> None:
        self.model = model
        self.stdscr = stdscr
        self.h = 0
        self.w = 0
        self.x = 0
        self.win = Win(self.stdscr.subwin(self.h, self.w, 0, self.x), self.stdscr)
        self._refresh = self.win.refresh
        self.images = images.Images(model.tg)
        self.states = {
            "messageSendingStateFailed": "failed",
            "messageSendingStatePending": "pending",
        }

    @property
    def body_h(self) -> int:
        return self.h - self.reserved

    def resize(self, rows: int, cols: int, width: int) -> None:
        self.h = rows - 1
        self.w = width
        self.x = cols - self.w
        if width:
            self.win.resize(self.h, self.w)
            self.win.mvwin(0, self.x)

    def _line_limit(self, msg_proxy: MsgProxy, is_selected: bool) -> int | None:
        """MSG_MAX_LINES, None for a msg that is shown in full"""
        key = (msg_proxy.chat_id, msg_proxy.msg_id)
        auto = config.AUTO_EXPAND_SELECTED_MSG
        if self.expand_all or (is_selected and (auto or self.expanded == key)):
            return None
        return config.MSG_MAX_LINES

    def _note_cut(self, msg_proxy: MsgProxy, tall: bool) -> None:
        key = (msg_proxy.chat_id, msg_proxy.msg_id)
        self.cut_msgs |= {key}
        if tall:
            self.tall_msgs |= {key}

    def _get_flags(self, msg_proxy: MsgProxy) -> str:
        return self._flag_glyphs(msg_proxy)

    def _flag_glyphs(self, msg_proxy: MsgProxy, forwarded: bool = True) -> str:
        flags = []
        chat = self.model.chats.chats[self.model.current_chat]

        if forwarded and msg_proxy.forward is not None:
            flags.append("forwarded")

        mine = self.model.is_me(msg_proxy.sender_id)
        if mine and msg_proxy.msg_id <= chat["last_read_outbox_message_id"]:
            flags.append("seen")
        elif mine and not self.model.is_me(chat["id"]):
            flags.append("unseen")
        if state := msg_proxy.msg.get("sending_state"):
            log.debug("state: %s", state)
            state_type = state["@type"]
            flags.append(self.states.get(state_type, state_type))
        if not flags:
            return ""
        glyphs = (config.MSG_FLAGS.get(f, icons.MSG_FLAGS.get(f, f)) for f in flags)
        return " ".join(glyph for glyph in glyphs if glyph)

    @staticmethod
    def _link_preview(msg_proxy: MsgProxy, width: int) -> list[Line]:
        content = msg_proxy.msg["content"]
        web = content.get("link_preview") or content.get("web_page")
        if not msg_proxy.is_text or not web:
            return []
        name, title = web.get("site_name", ""), web.get("title", "")
        description = (web.get("description") or {}).get("text") or ""
        parts = (
            (": ".join(part for part in (name, title) if part), 1, PREVIEW_TITLE, 0),
            (description, PREVIEW_ROWS, PREVIEW_DESCRIPTION, DIM),
        )
        lines: list[Line] = []
        row_width = max(width - 1, 4)
        for text, rows, chars, style in parts:
            if not (text := " ".join(text.split())):
                continue
            if string_len_dwc(text) > chars:
                text = truncate_to_len(text, chars - 3) + "..."
            if rows == 1 and string_len_dwc(text) > row_width:
                text = truncate_to_len(text, row_width - 3) + "..."
            wrapped = wrap_spans([(text, style)], row_width)
            if len(wrapped) > rows:
                wrapped = wrapped[:rows]
                last = "".join(part for part, _ in wrapped[-1])
                wrapped[-1] = [(truncate_to_len(last, row_width - 3) + "...", style)]
            lines += [[("▎", GUTTER)] + row for row in wrapped]
        return lines

    def _msg_lines(
        self, msg_proxy: MsgProxy, width: int, header: bool = False
    ) -> list[Line]:
        lines = [] if header else self._forward_line(msg_proxy, width)
        lines += self._reply_block(msg_proxy, width)
        body = len(lines)
        if msg_proxy.is_message and msg_proxy.is_text:
            lines += format_text(msg_proxy.text_content, msg_proxy.text_entities)
        elif msg_proxy.content_type == "emoji":
            lines.append([(msg_proxy["content"]["emoji"], 0)])
        elif msg_proxy.is_message and msg_proxy.content_type:
            if not header:
                lines.append(media_line(msg_proxy, self._play_state(msg_proxy)))
            lines += [[(line, 0)] for line in poll_lines(msg_proxy)]
        else:
            lines += [[(line, 0)] for line in self._parse_msg(msg_proxy).split("\n")]
        if caption := msg_proxy.caption:
            lines += format_text(caption, msg_proxy.caption_entities)
        if SELECTED_FG is not None:
            lines[body:] = body_lines(lines[body:])
        lines += self._link_preview(msg_proxy, width)
        return lines

    def _play_state(self, msg_proxy: MsgProxy) -> str | None:
        if self.model.playing != (msg_proxy.chat_id, msg_proxy.msg_id):
            return None
        return "paused" if self.model.paused else "playing"

    def _name_row(self, user: str) -> Line | None:
        if not user:
            return None
        return [(truncate_to_len(user, max(self.w - 1, 0)), NAME | BOLD)]

    def _msg_rows(
        self, msg_proxy: MsgProxy, is_selected: bool
    ) -> tuple[list[Line], str]:
        if text := service_text(msg_proxy, self.model.users):
            if self._is_marked(msg_proxy):
                mark = config.MSG_FLAGS.get("selected", icons.MSG_FLAGS["selected"])
                text = f"{mark} {text}"
            width = max(self.w - 1 - MSG_INDENT, 1)
            text = truncate_to_len(text, width)
            pad = " " * max((width - string_len_dwc(text)) // 2, 0)
            row: Line = [(" " * MSG_INDENT, INDENT), (pad, 0), (text, DIM | ITALIC)]
            return [row], ""
        time = msg_proxy.date.strftime("%H:%M")
        user = self.model.users.get_user_label(msg_proxy.sender_id)
        flags = self._get_flags(msg_proxy)
        meta: Line = []
        if flags:
            meta.append((flags + " ", FLAGS))
        if msg_proxy.msg.get("edit_date"):
            meta.append((edited_mark() + " ", FLAGS))
        if self._is_marked(msg_proxy):
            mark = config.MSG_FLAGS.get("selected", icons.MSG_FLAGS["selected"])
            meta.append((mark + " ", FLAGS | BOLD))
        meta.append((time, DIM))
        meta_w = sum(string_len_dwc(text) for text, _ in meta)
        full = self.w - 1 - MSG_INDENT
        body_width = max(full - meta_w - 2, 1)

        image_rows = self._image_rows(msg_proxy)
        lines = self._msg_lines(msg_proxy, body_width)
        glyph, glyph_line, glyph_style = "", -1, KIND
        for i, line in enumerate(lines):
            if line and line[0][1] & KIND:
                glyph, glyph_line, lines[i] = line[0][0].strip(), i, line[1:]
                glyph_style = line[0][1]
        body: list[Line] = []
        glyph_row = -1
        for i, line in enumerate(lines):
            glyph_row = len(body) if i == glyph_line else glyph_row
            body += wrap_spans(line, body_width)
        body = body or [[]]
        image_at = len(body)
        body += note_lines(self.msg_notes.get(msg_proxy.msg_id, []), body_width)
        reactions = reactions_line(msg_proxy.reactions)
        reaction_rows = wrap_spans(reactions, body_width) if reactions else []
        reaction_rows = buttons_rows(msg_buttons(msg_proxy), body_width) + reaction_rows
        reaction_rows = reaction_rows[: max(self.body_h - 2 - self.top, 0)]
        pane_limit = self.body_h - 1 - self.top - len(reaction_rows)
        limit = self._line_limit(msg_proxy, is_selected)
        if limit is None or limit > pane_limit:
            limit = pane_limit
        if limit >= 1 and len(body) > limit:
            self._note_cut(msg_proxy, len(body) > pane_limit)
            hidden = len(body) - limit + 1
            more = truncate_to_len(f"… +{hidden} lines", body_width)
            body = body[: limit - 1] + [[(more, DIM)]]
        if len(body) + len(image_rows) <= pane_limit:
            body[image_at:image_at] = image_rows
        used = sum(string_len_dwc(text) for text, _ in body[0])
        body[0] = body[0] + [(" " * max(full - used - meta_w, 1), 0)] + meta
        body += reaction_rows
        return [
            gutter(row, glyph if i == glyph_row else "", glyph_style)
            for i, row in enumerate(body)
        ], user

    def _header_flags(self, msg_proxy: MsgProxy) -> Line:
        glyphs = []
        mine = msg_proxy.msg.get("is_outgoing") or self.model.is_me(msg_proxy.sender_id)
        if not mine and msg_proxy.msg_id > self.read_mark[1]:
            glyphs.append(config.MSG_FLAGS.get("new", NEW_GLYPH))
        glyphs.append(self._flag_glyphs(msg_proxy, forwarded=False))
        if msg_proxy.msg.get("edit_date"):
            glyphs.append(edited_mark())
        flags: Line = [(" ".join(glyph for glyph in glyphs if glyph), FLAGS)]
        if self._is_marked(msg_proxy):
            mark = config.MSG_FLAGS.get("selected", icons.MSG_FLAGS["selected"])
            flags.append((f" {mark}" if flags[0][0] else mark, FLAGS | BOLD))
        return [(text, style) for text, style in flags if text]

    def _header_name(self, msg_proxy: MsgProxy, user: str) -> tuple[str, int]:
        """Name of the sender for a header, or the arrow that stands for it"""
        chat_id = msg_proxy.chat_id
        sender = (msg_proxy.msg.get("sender_id") or {}).get("user_id")
        mine = sender is not None and self.model.is_me(sender)
        if msg_proxy.sender_id == chat_id and (sender is None or mine):
            # a post of a channel or a saved msg: the title has the name
            return "", NAME | BOLD
        if mine:
            side = "outgoing"
        elif sender == chat_id:
            side = "incoming"
        else:
            return user, NAME | BOLD
        arrow = {**MSG_ARROWS, **(config.MSG_ARROWS or {})}.get(side)
        if not arrow:
            return user, NAME | BOLD
        color = (config.MSG_ARROW_COLORS or {}).get(side)
        if color is None:
            return arrow, NAME | BOLD
        return arrow, QUOTE | (color << VALUE_SHIFT) | BOLD

    def _header(self, msg_proxy: MsgProxy, user: str, width: int) -> Line:
        """Time, name, kind, who it is forwarded from and flags of a msg"""
        when = msg_date(msg_proxy.date, date.today())
        name, name_style = self._header_name(msg_proxy, user)
        kind: Line = []
        if is_media(msg_proxy):
            kind = strip_line(media_line(msg_proxy, self._play_state(msg_proxy)))
        fwd = self._forward_text(msg_proxy)
        if not fwd and msg_proxy.forward is not None:
            fwd = config.MSG_FLAGS.get("forwarded", icons.MSG_FLAGS["forwarded"])
        flags = self._header_flags(msg_proxy)

        def parts() -> list[Line]:
            found: list[Line] = [
                [(when, TIME)],
                [(name, name_style)],
                kind,
                [(fwd, DIM | ITALIC)],
            ]
            return [part for part in found if line_width(part)]

        def excess() -> int:
            return sum(line_width(p) + 1 for p in parts()) - 1 - room

        # flags are always shown, long names give way to them
        room = width - (line_width(flags) + 1 if flags else 0)
        if excess() > 0:
            kind = shorten_details(kind, msg_proxy.file_name, excess())
        if excess() > 0:
            fwd = shorten(fwd, excess())
        if excess() > 0:
            name = shorten(name, excess())
        header: Line = []
        for part in parts():
            header += [(" ", 0), *part] if header else part
        header = strip_line(clip_line(header, room), " ·")
        if flags:
            header += [(" ", 0), *flags] if header else flags
        return clip_line(header, width)

    def _header_rows(
        self, msg_proxy: MsgProxy, is_selected: bool
    ) -> tuple[list[Line], Line | None, str]:
        """Rows of a msg that starts with a header, the header alone, the sender"""
        indent = header_indent()
        head_w = max(self.w - 1 - indent, 1)
        body_w = max(self.w - 2 - indent, 1)
        lead: Line = [(" " * indent, INDENT)]
        text = service_text(msg_proxy, self.model.users)
        if text is None and msg_proxy.content_type == "call":
            text = "".join(part for part, _ in strip_line(media_line(msg_proxy)))
        if text:
            if self._is_marked(msg_proxy):
                mark = config.MSG_FLAGS.get("selected", icons.MSG_FLAGS["selected"])
                text = f"{mark} {text}"
            when = msg_date(msg_proxy.date, date.today())
            service: Line = [(when, TIME | DIM), (" ", 0), (text, DIM | ITALIC)]
            return [lead + clip_line(service, head_w)], None, ""
        user = self.model.users.get_user_label(msg_proxy.sender_id)
        header = self._header(msg_proxy, user, head_w)
        used = line_width(header)
        image_rows = self._image_rows(msg_proxy)
        lines = self._msg_lines(msg_proxy, body_w, header=True)
        flow = (
            bool(lines and line_width(lines[0]))
            and lines[0][0][0] != "▎"
            and not msg_proxy.is_poll
            and 0 < used < body_w - 1
        )
        text_rows: list[Line] = []
        for i, line in enumerate(lines):
            if i or not flow:
                text_rows += wrap_spans(line, body_w)
                continue
            # the first row has less room: it starts where the header ends
            filler: Line = [("x" * (used - 1) + " ", FILLER)]
            first, *rest = wrap_spans(filler + line, body_w)
            first = [span for span in first if span[1] != FILLER]
            flow = bool(line_width(first))
            text_rows += [first, *rest] if flow else rest
        image_at = len(text_rows)
        text_rows += note_lines(self.msg_notes.get(msg_proxy.msg_id, []), body_w)
        reactions = reactions_line(msg_proxy.reactions)
        extra = wrap_spans(reactions, body_w) if reactions else []
        extra = buttons_rows(msg_buttons(msg_proxy), body_w) + extra
        extra = extra[: max(self.body_h - 2 - self.top, 0)]
        pane_limit = self.body_h - self.top - len(extra) - (0 if flow else 1)
        limit = self._line_limit(msg_proxy, is_selected)
        if limit is None or limit > pane_limit:
            limit = pane_limit
        if limit >= 1 and len(text_rows) > limit:
            self._note_cut(msg_proxy, len(text_rows) > pane_limit)
            hidden = len(text_rows) - limit + 1
            more = truncate_to_len(f"… +{hidden} lines", body_w)
            text_rows = text_rows[: limit - 1] + [[(more, DIM)]]
        if len(text_rows) + len(image_rows) <= pane_limit:
            text_rows[image_at:image_at] = image_rows
        head = lead + header
        top = head
        if flow and text_rows:
            top = lead + clip_line(header + [(" ", 0), *text_rows.pop(0)], head_w)
        deeper = " " * (indent + 1)
        body = [[(deeper, INDENT), *row] for row in text_rows + extra]
        return [top, *body], head, user

    def _header_block(
        self, pos: int, current_msg_idx: int, msgs: list[tuple[int, dict[str, Any]]]
    ) -> tuple[list[Line], bool, int, int, Line | None]:
        msg_idx, msg = msgs[pos]
        proxy = MsgProxy(msg)
        selected = msg_idx == current_msg_idx
        rows, head, user = self._header_rows(proxy, selected)
        color = name_color(user, self.model.is_me(proxy.sender_id))
        return rows, selected, msg["id"], color, head

    def _image_rows(self, msg_proxy: MsgProxy) -> list[Line]:
        width, height = self.w - 1 - MSG_INDENT, self.body_h - self.top
        found = self.images.find(msg_proxy, width, height)
        if not found:
            return []
        file_id, (cols, rows) = found
        style = IMAGE | file_id << VALUE_SHIFT
        return [[(images.cells(row, cols), style)] for row in range(rows)]

    def _is_marked(self, msg_proxy: MsgProxy) -> bool:
        chat = self.model.chats.chats[self.model.current_chat]
        return msg_proxy.msg_id in self.model.selected[chat["id"]]

    def _forward_text(self, msg_proxy: MsgProxy) -> str:
        label = config.FORWARDED_FROM
        name = forwarded_from(msg_proxy, self.model.users) if label else ""
        if not name:
            return ""
        try:
            return label.format(name=name)
        except (KeyError, IndexError, ValueError):
            return f"{label} {name}"

    def _forward_line(self, msg_proxy: MsgProxy, width: int) -> list[Line]:
        text = self._forward_text(msg_proxy)
        if not text:
            return []
        row_width = max(width - 1, 4)
        if string_len_dwc(text) > row_width:
            text = truncate_to_len(text, row_width - 1) + "…"
        return [[(text, DIM | ITALIC)]]

    def _reply_block(self, msg_proxy: MsgProxy, width: int) -> list[Line]:
        reply_to = msg_proxy.reply_msg_id
        if not reply_to:
            return []
        _msg = self.model.msgs.reply_message(msg_proxy.chat_id, reply_to)
        if not _msg:
            return []
        reply_msg = MsgProxy(_msg)
        content = " ".join(self._parse_msg(reply_msg).split())
        if not content:
            return []
        sender = self.model.users.get_user_label(reply_msg.sender_id)
        mine = self.model.is_me(reply_msg.sender_id)
        color = QUOTE | (name_color(sender, mine) << VALUE_SHIFT)
        row_width = max(width - 1, 4)
        if string_len_dwc(content) > row_width:
            content = truncate_to_len(content, row_width - 1) + "…"
        block: list[Line] = []
        if sender:
            block.append([("▎", color), (truncate_to_len(sender, row_width), color)])
        block.append([("▎", color), (content, DIM)])
        return block

    def _msg_block(
        self, pos: int, current_msg_idx: int, msgs: list[tuple[int, dict[str, Any]]]
    ) -> tuple[list[Line], bool, int, int, Line | None]:
        if config.MSG_HEADER:
            return self._header_block(pos, current_msg_idx, msgs)
        msg_idx, msg = msgs[pos]
        proxy = MsgProxy(msg)
        older = MsgProxy(msgs[pos + 1][1]) if pos + 1 < len(msgs) else None
        show_name = (
            older is None
            or older.date.date() != proxy.date.date()
            or older.sender_id != proxy.sender_id
            or is_service(older)
        )
        selected = msg_idx == current_msg_idx
        body, user = self._msg_rows(proxy, selected)
        name_row = self._name_row(user)
        color = name_color(user, self.model.is_me(proxy.sender_id))
        rows = [name_row] + body if show_name and name_row else body
        return rows, selected, msg["id"], color, name_row

    def _msg_blocks(
        self, current_msg_idx: int, msgs: list[tuple[int, dict[str, Any]]], need: int
    ) -> list[tuple[list[Line], bool, int, int, Line | None]]:
        sel = next((p for p, (i, _) in enumerate(msgs) if i == current_msg_idx), None)
        if sel is None:
            return []
        rendered = {sel: self._msg_block(sel, current_msg_idx, msgs)}
        for step in (-1, 1):
            pos, height = sel + step, 0
            while 0 <= pos < len(msgs) and height < need:
                rendered[pos] = self._msg_block(pos, current_msg_idx, msgs)
                height += len(rendered[pos][0])
                pos += step
        today = date.today()
        blocks: list[tuple[list[Line], bool, int, int, Line | None]] = []
        newer_day: date | None = None
        first_unread = self._first_unread(msgs)
        if config.MSG_HEADER:
            # the header has the flag of an unread msg
            first_unread = -2
        for pos in sorted(rendered):
            if pos == first_unread + 1:
                blocks.append(
                    (self._unread_separator(), False, -1, self._unread_color(), None)
                )
            day = MsgProxy(msgs[pos][1]).date.date()
            if newer_day is not None and day != newer_day:
                blocks.append(
                    (self._day_separator(newer_day, today), False, -1, -1, None)
                )
            newer_day = day
            blocks.append(rendered[pos])
        if first_unread + 1 == len(msgs) and first_unread in rendered:
            blocks.append(
                (self._unread_separator(), False, -1, self._unread_color(), None)
            )
        if newer_day is not None:
            blocks.append((self._day_separator(newer_day, today), False, -1, -1, None))
        if config.MSG_HEADER and not config.MSG_HEADER_DAYS:
            # the header has the date
            blocks = [block for block in blocks if block[2] != -1]
        blocks.reverse()
        return blocks

    def _place_msgs(
        self,
        current_msg_idx: int,
        msgs: list[tuple[int, dict[str, Any]]],
        chat_id: int,
    ) -> list[tuple[list[Line], bool, int, int]]:
        top, bottom = self.top, self.body_h
        area = bottom - top
        blocks = self._msg_blocks(current_msg_idx, msgs, area)
        sel = next((i for i, block in enumerate(blocks) if block[1]), None)
        if sel is None:
            return []
        heights = [len(block[0]) for block in blocks]
        sel_h = min(heights[sel], area)
        same_chat = self.last_chat == chat_id
        last = self.last_y if same_chat else {}
        margin = min(SCROLL_OFF, max((area - sel_h) // 2, 0))
        lowest = bottom - margin - sel_h
        follow = False
        sel_id, gone = blocks[sel][2], self.last_sel
        if (
            gone != sel_id
            and gone in last
            and sel_id in last
            and gone not in self.model.msgs.msgs.get(chat_id, {})
        ):
            last = {sel_id: last[gone]}
        if config.MSG_SCROLL == "center":
            y = top + (area - sel_h) // 2
        elif (prev := last.get(sel_id)) is not None:
            y = min(max(prev, top + margin), max(lowest, top))
            follow = self.last_at_bottom
        else:
            y = top + (area - sel_h) // 2
        ys = [0] * len(blocks)
        ys[sel] = y
        for i in range(sel - 1, -1, -1):
            ys[i] = ys[i + 1] - heights[i]
        for i in range(sel + 1, len(blocks)):
            ys[i] = ys[i - 1] + heights[i - 1]
        shift = bottom - (ys[-1] + heights[-1])
        if shift < 0 and follow:
            shift = -min(-shift, max(ys[sel] - top - margin, 0))
        if shift > 0 or (shift < 0 and follow):
            ys = [value + shift for value in ys]
        placed: list[tuple[list[Line], bool, int, int]] = []
        first_msg = True
        for (rows, selected, msg_id, color, name_row), y_top in zip(blocks, ys):
            rows = rows[:area]
            end = y_top + len(rows)
            if end <= top or y_top >= bottom:
                continue
            clipped = y_top < top
            if clipped:
                rows = rows[top - y_top :]
                y_top = top
            if end > bottom:
                rows = rows[: bottom - y_top]
            if first_msg and msg_id != -1:
                first_msg = False
                # a header replaces a row only of a msg whose top is cut off
                sticky = clipped or not config.MSG_HEADER
                if name_row and rows[0] is not name_row and not selected and sticky:
                    rows = [name_row] + rows[1:]
            placed.append((rows, selected, y_top, color))
        self.last_chat = chat_id
        self.last_sel = sel_id
        self.last_y = {block[2]: y for block, y in zip(blocks, ys) if block[2] != -1}
        self.last_at_bottom = ys[-1] + heights[-1] <= bottom and msgs[0][0] == 0
        return placed

    def _note_rows(self, notes: list[str]) -> list[Line]:
        width = self.w - 1 - MSG_INDENT
        limit = min(config.HOOK_NOTE_MAX_LINES, self.h // 3)
        rows = note_lines(notes, width)
        if not rows or width < 6 or limit < 1:
            return []
        if len(rows) > limit:
            hidden = len(rows) - limit + 1
            more = truncate_to_len(f"… +{hidden} lines, press N", width)
            rows = rows[: limit - 1] + [[(more, DIM)]]
        return [[(" " * MSG_INDENT, INDENT)] + row for row in rows]

    def _first_unread(self, msgs: list[tuple[int, dict[str, Any]]]) -> int:
        chat_id, mark = self.read_mark
        first = -2
        for pos, (_, msg) in enumerate(msgs):
            if msg["id"] <= mark:
                break
            if msg.get("is_outgoing"):
                break
            first = pos
        if first == len(msgs) - 1 and chat_id not in self.model.history_end:
            return -2
        return first

    @staticmethod
    def _unread_color() -> int:
        return cyan if config.UNREAD_COLOR is None else config.UNREAD_COLOR

    def _unread_separator(self) -> list[Line]:
        width = max(self.w - 1, 0)
        label = f" {config.UNREAD_LABEL} " if config.UNREAD_LABEL else ""
        label = truncate_to_len(label, width)
        left = (width - string_len_dwc(label)) // 2
        right = width - left - string_len_dwc(label)
        return [
            [
                ("─" * left, GUTTER | HLINE),
                (label, GUTTER),
                ("─" * right, GUTTER | HLINE),
            ]
        ]

    def _day_line(self, label: str) -> Line:
        """Row of a day as a line with the day in the middle"""
        width = max(self.w - 1, 0)
        label = truncate_to_len(f" {label} " if label else "", width)
        left = (width - string_len_dwc(label)) // 2
        right = width - left - string_len_dwc(label)
        line = TIME | DIM | HLINE
        return [("─" * left, line), (label, TIME), ("─" * right, line)]

    def _day_separator(self, day: date, today: date) -> list[Line]:
        if config.DAY_LINE:
            return [self._day_line(day_label(day, today))]
        width = max(self.w - 1, 0)
        label = truncate_to_len(day_label(day, today), width)
        padding = (width - string_len_dwc(label)) // 2
        return [[(" " * padding + label, TIME)]]

    def draw(
        self,
        current_msg_idx: int,
        msgs: list[tuple[int, dict[str, Any]]],
        chat: dict[str, Any],
        notes: list[tuple[int | None, str]] | None = None,
        pinned: str = "",
    ) -> None:
        self.win.erase()
        self.cut_msgs = self.tall_msgs = frozenset()
        current = next((msg for i, msg in msgs if i == current_msg_idx), {})
        if self.expanded != (current.get("chat_id"), current.get("id")):
            # a msg is shown in full only while it is selected
            self.expanded = None
        self.images.begin()
        self.read_mark = (chat["id"], read_point(chat))
        self.top = 2 if pinned and self.h > 6 else 1
        msg_notes: dict[int, list[str]] = {}
        for msg_id, text in notes or []:
            if msg_id is not None:
                msg_notes.setdefault(msg_id, []).append(text)
        self.msg_notes = msg_notes
        note_rows = self._note_rows([t for i, t in notes or [] if i is None])
        self.reserved = len(note_rows)
        msgs_to_draw = self._place_msgs(current_msg_idx, msgs, chat["id"])
        if note_rows:
            msgs_to_draw.append((note_rows, False, self.body_h, -1))

        if not msgs_to_draw:
            log.error("Can't collect message for drawing!")

        for rows, selected, line_num, name in msgs_to_draw:
            for i, row in enumerate(rows):
                if selected and SELECTED_BG is not None:
                    fill = " " * max(self.w - 1, 0)
                    self.win.addstr(line_num + i, 0, fill, selected_color(white, True))
                column = 0
                for text, style in row:
                    if style & IMAGE:
                        attr = self._image_attr(style >> VALUE_SHIFT, selected)
                        if attr is not None:
                            self.win.addstr(line_num + i, column, text, attr)
                    elif text and not style & INDENT:
                        attr = self._style_attr(style, name, selected)
                        if style & HLINE:
                            width = string_len_dwc(text)
                            hline = curses.ACS_HLINE | attr
                            self.win.hline(line_num + i, column, hline, width)
                        else:
                            self.win.addstr(line_num + i, column, text, attr)
                    column += string_len_dwc(text)
            if selected and (mark_row := cursor_row(rows)) is not None:
                attr = selected_color(yellow, True)
                mark = cursor_mark(config.MSG_CURSOR_MARK)
                self.win.addstr(line_num + mark_row, 0, mark, attr)

        self.title_parts = ()
        self.win.addstr(0, 0, self._msg_title(chat), title_attr())
        if config.MSG_TITLE_STATUS_COLOR is not None:
            attr = get_color(config.MSG_TITLE_STATUS_COLOR, -1)
            for x, part in self.title_parts:
                self.win.addstr(0, x, part, attr)
        if self.top > 1:
            mark = config.CHAT_FLAGS.get("pinned", icons.CHAT_FLAGS["pinned"])
            label = truncate_to_len(f"{mark} {pinned}", max(self.w - 2, 0))
            self.win.addstr(1, 0, label, get_color(cyan, -1) | curses.A_DIM)

        self._refresh()
        self.images.end()

    def _msg_title(self, chat: dict[str, Any]) -> str:
        title = reshape_rtl(self.model.chat_title(chat))
        if self.model.is_me(chat["id"]) and not config.SAVED_MESSAGES_STATUS:
            return title.center(self.w)[: self.w]
        chat_type = get_chat_type(chat)
        status = ""

        if action_label := _get_action_label(self.model.users, chat):
            status = action_label
        elif chat_type == ChatType.chatTypePrivate:
            status = last_seen(self.model.users.get_status(chat["id"]))
        elif chat_type == ChatType.chatTypeBasicGroup:
            if group := self.model.users.get_group_info(chat["type"]["basic_group_id"]):
                status = f"{group['member_count']} members"
        elif chat_type in (ChatType.chatTypeSupergroup, ChatType.channel) and (
            supergroup := self.model.users.get_supergroup_info(
                chat["type"]["supergroup_id"]
            )
        ):
            label = "subscribers" if chat_type == ChatType.channel else "members"
            status = f"{supergroup['member_count']} {label}"

        return self._title_text(title, status)

    def _title_text(self, title: str, status: str) -> str:
        """Title of the msgs pane by MSG_TITLE, centered. Notes where the parts
        around the name of the chat are, for the color of the status"""
        fmt = config.MSG_TITLE or MSG_TITLE
        if not status and fmt != MSG_TITLE:
            # no empty brackets or the like for a chat without a status
            fmt = "{title}"
        head, _, tail = fmt.replace("{status}", status).partition("{title}")
        text = head + title + tail
        centered = text.center(self.w)[: self.w]
        pad = self.w - len(text)
        start = pad // 2 + (pad & self.w & 1) if pad > 0 else 0
        parts = []
        for begin, part in ((start, head), (start + len(head) + len(title), tail)):
            x = string_len_dwc(centered[:begin])
            part = truncate_to_len(centered[begin : begin + len(part)], self.w - x)
            if part.strip():
                parts.append((x, part))
        self.title_parts = tuple(parts)
        return centered

    def _image_attr(self, file_id: int, is_selected: bool) -> int | None:
        image_id = self.images.show(file_id)
        if not image_id:
            return None
        bg = SELECTED_BG if is_selected and SELECTED_BG is not None else -1
        attr = get_color(image_id, bg)
        fg, _ = curses.pair_content(curses.pair_number(attr))
        return attr if fg == image_id else None

    @staticmethod
    def _style_attr(style: int, name: int, is_selected: bool) -> int:
        if style & QUOTE:
            color = style >> VALUE_SHIFT
        elif style & TIME:
            color = cyan
        elif style & (NAME | GUTTER):
            color = name
        elif style & HEART:
            color = red
        elif style & FLAGS:
            color = yellow
        elif style & CODE:
            color = green
        else:
            color = white
        if style & BODY and is_selected and SELECTED_FG is not None and color == white:
            color = SELECTED_FG
        bg = config.REACTION_MINE_BG if style & MINE else config.REACTION_BG
        if style & REACTION and bg is not None:
            attr = get_color(color, bg)
            attr |= SELECTED if is_selected else 0
        else:
            attr = selected_color(color, is_selected)
        for flag, curses_attr in STYLE_ATTRS:
            if style & flag:
                attr |= curses_attr
        return attr

    def _parse_msg(self, msg: MsgProxy) -> str:
        if msg.is_message:
            return parse_content(msg, self.model.users)
        log.debug("Unknown message type: %s", msg)
        return "unknown msg type: " + str(msg["content"])


def _append_span(line: Line, text: str, style: int) -> None:
    if line and line[-1][1] == style:
        line[-1] = (line[-1][0] + text, style)
    else:
        line.append((text, style))


def note_lines(notes: list[str], width: int) -> list[Line]:
    bar: Line = [("▎", TIME), (" ", 0)]
    return [
        bar + row
        for note in notes
        for line in note.split("\n")
        for row in wrap_spans([(line, 0)], max(width - 2, 1))
    ]


def reaction_label(reaction_type: dict[str, Any]) -> str:
    kind = reaction_type.get("@type")
    if kind == "reactionTypeEmoji":
        emoji = reaction_type.get("emoji", "?")
        if len(emoji) > 1:
            return emoji if utils.EMOJI_CLUSTERS else emoji.replace("\ufe0f", "")
        if utils.EMOJI_CLUSTERS and char_width(emoji) == 1 and ord(emoji) >= 0x2000:
            emoji += "\ufe0f"
        return emoji
    return REACTION_LABELS.get(kind or "", "?")


def reactions_line(reactions: list[dict[str, Any]]) -> Line:
    line: Line = []
    for reaction in reactions:
        label = reaction_label(reaction.get("type") or {})
        count = reaction.get("total_count", 0)
        text = f"\xa0{label}\xa0{count}\xa0" if count > 1 else f"\xa0{label}\xa0"
        if line:
            line.append((" ", 0))
        mine = MINE | BOLD if reaction.get("is_chosen") else 0
        heart = HEART if label.replace("\ufe0f", "") == "❤" else 0
        line.append((text, REACTION | mine | heart))
    return line


def buttons_rows(buttons: list[Button], width: int) -> list[Line]:
    rows: list[Line] = []
    for row in itertools.groupby(buttons, key=lambda button: button.row):
        line: Line = []
        for button in row[1]:
            label = truncate_to_len(button.label, max(width - 2, 1))
            if line:
                line.append((" ", 0))
            line.append(("\xa0" + label.replace(" ", "\xa0") + "\xa0", REACTION))
        rows += wrap_spans(line, width)
    return rows


def format_text(text: str, entities: list[dict[str, Any]]) -> list[Line]:
    shaped = reshape_rtl(text)
    if shaped != text:
        text, entities = shaped, []
    styles = [0] * len(text)
    for start, end, _type in entity_ranges(text, entities):
        style = ENTITY_STYLES.get(_type.get("@type", ""), 0)
        for i in range(start, end):
            styles[i] |= style

    lines: list[Line] = [[]]
    for char, style in zip(text, styles):
        if char == "\n":
            lines.append([])
        elif char == "\t":
            _append_span(lines[-1], "    ", style)
        elif char != "\r":
            _append_span(lines[-1], char, style)
    return lines


def chat_kind(chat: dict[str, Any]) -> str:
    chat_type = get_chat_type(chat)
    if chat_type and is_group(chat_type):
        return "group"
    return chat_type.value if chat_type else ""


def name_color(name: str, mine: bool) -> int:
    if mine and config.MY_COLOR is not None:
        return config.MY_COLOR
    return get_color_by_str(name)


def get_last_msg(chat: dict[str, Any], users: UserModel) -> tuple[int | None, str]:
    last_msg = chat.get("last_message")
    if not last_msg:
        return None, "<No messages yet>"
    return (
        last_msg["sender_id"].get("user_id"),
        parse_content(MsgProxy(last_msg), users),
    )


def day_label(day: date, today: date) -> str:
    if day == today:
        return config.TODAY_LABEL
    return day.strftime(config.DATE_FORMAT)


def get_date(chat: dict[str, Any]) -> str:
    last_msg = chat.get("last_message")
    if not last_msg:
        return "<No date>"
    dt = datetime.fromtimestamp(last_msg["date"])
    formats = {**CHAT_DATE_FORMATS, **(config.CHAT_DATE_FORMATS or {})}
    recent = timedelta(days=config.CHAT_DATE_RECENT_DAYS or 0)
    day, today = dt.date(), date.today()
    date_fmt = formats["older"]
    if today == day:
        date_fmt = formats["today"]
    elif "yesterday" in formats and day == today - timedelta(days=1):
        date_fmt = formats["yesterday"]
    elif today.year == day.year or (recent and today - recent <= day <= today):
        date_fmt = formats["year"]
    return dt.strftime(date_fmt)


def parse_content(msg: MsgProxy, users: UserModel) -> str:
    if msg.is_text:
        return reshape_rtl(msg.text_content.replace("\n", " "))

    content = msg["content"]
    _type = content["@type"]

    if text := service_text(msg, users):
        return text
    if msg.content_type == "emoji":
        return msg["content"]["emoji"]
    text = "".join(part for part, _ in media_line(msg, preview=True))
    if caption := " ".join((msg.caption or "").split()):
        text += f" · {reshape_rtl(caption)}"
    return text + "".join(f"\n{line}" for line in poll_lines(msg))


def media_line(
    msg: MsgProxy, play_state: str | None = None, preview: bool = False
) -> Line:
    kind = msg.content_type or ""
    glyph = config.MSG_KIND_GLYPHS.get(
        kind, icons.MSG_KIND_GLYPHS.get(kind, msg.sticker_emoji)
    )
    line: Line = [(f"{glyph} ", KIND)] if glyph else []
    label = config.MSG_KIND_LABELS.get(kind, KIND_LABELS.get(kind, kind))
    sticker = msg.sticker_emoji if glyph != msg.sticker_emoji else None
    details: list[str | None] = [msg.file_name, sticker, msg.duration]
    if preview and (msg.caption or "").strip():
        details = []
    if kind == "call":
        label, details = call_info(msg)
    elif kind == "poll":
        details = [msg.poll_question, "closed" if msg.is_closed_poll else None]
    elif kind == "location":
        details = [msg["content"].get("venue", {}).get("title")]
    elif kind == "contact":
        contact = msg["content"]["contact"]
        details = [f"{contact['first_name']} {contact['last_name']}".strip()]
    elif kind == "game":
        details = [msg["content"].get("game", {}).get("title")]
    elif kind == "invoice":
        details = [msg["content"].get("product_info", {}).get("title")]
    elif kind == "dice":
        details = [str(msg["content"].get("value", ""))]
    if not preview:
        details.append(msg.human_size)
        download = get_download(msg.local, msg.size)
        details.append(
            "↓" if download == "no" else None if download == "yes" else download
        )
    if label:
        line.append((label, BOLD))
    if info := " ".join(" · ".join(part for part in details if part).split()):
        line.append((f" {info}" if label else info, DIM))
    if play_state:
        icon = config.MSG_KIND_GLYPHS.get(play_state, icons.MSG_KIND_GLYPHS[play_state])
        if line and line[0][1] & KIND:
            line[0] = (f"{icon} ", KIND)
        line = [(text, style | TIME) for text, style in line]
    elif msg.is_listened is False or msg.is_viewed is False:
        line = [(text, style | FLAGS) for text, style in line]
    return line


def poll_lines(msg: MsgProxy) -> list[str]:
    if not msg.is_poll:
        return []
    return [
        f" * {option['voter_count']} ({option['vote_percentage']}%) | "
        f"{' '.join(plain_text(option['text']).split())}"
        for option in msg.poll_options
    ]


def call_info(msg: MsgProxy) -> tuple[str, list[str | None]]:
    content = msg["content"]
    reason = content.get("discard_reason", {}).get("@type", "")
    video = "video call" if content.get("is_video") else "call"
    if reason == "callDiscardReasonMissed":
        state = "cancelled" if msg.msg.get("is_outgoing") else "missed"
    elif reason == "callDiscardReasonDeclined":
        state = "declined"
    else:
        state = "outgoing" if msg.msg.get("is_outgoing") else "incoming"
    duration = content.get("duration")
    return f"{state} {video}", [utils.humanize_duration(duration) if duration else None]


def is_service(msg: MsgProxy) -> bool:
    return msg.is_message and not msg.is_text and not msg.content_type


def service_text(msg: MsgProxy, users: UserModel) -> str | None:
    if not is_service(msg):
        return None
    content = msg["content"]
    _type = content["@type"]
    if _type == "messageCustomServiceAction":
        return " ".join(content.get("text", "").split()) or "service message"
    who = users.get_user_label(msg.sender_id) or "Someone"
    if _type in ("messageBasicGroupChatCreate", "messageSupergroupChatCreate"):
        return f"{who} created «{content.get('title', '')}»"
    if _type == "messageChatAddMembers":
        user_ids = content["member_user_ids"]
        if user_ids[0] == msg.sender_id:
            return f"{who} joined"
        names = ", ".join(users.get_user_label(user_id) for user_id in user_ids)
        return f"{who} added {names}"
    if _type == "messageChatDeleteMember":
        if content["user_id"] == msg.sender_id:
            return f"{who} left"
        return f"{who} removed {users.get_user_label(content['user_id'])}"
    if _type == "messageChatChangeTitle":
        return f"{who} renamed the chat to «{content['title']}»"
    action = SERVICE_ACTIONS.get(_type)
    if action is None:
        action = " ".join(re.findall("[A-Z][a-z]*", _type)).lower()
    return f"{who} {action}"


SERVICE_ACTIONS = {
    "messageChatJoinByLink": "joined via invite link",
    "messageChatJoinByRequest": "joined",
    "messageChatChangePhoto": "changed the chat photo",
    "messageChatDeletePhoto": "removed the chat photo",
    "messagePinMessage": "pinned a message",
    "messageScreenshotTaken": "took a screenshot",
    "messageContactRegistered": "joined Telegram",
    "messageChatUpgradeTo": "upgraded the group",
    "messageChatUpgradeFrom": "upgraded the group",
    "messageVideoChatStarted": "started a video chat",
    "messageVideoChatEnded": "ended the video chat",
    "messageChatSetMessageAutoDeleteTime": "changed auto-delete",
    "messageChatSetTheme": "changed the chat theme",
}


def read_point(chat: dict[str, Any]) -> int:
    mark = chat.get("last_read_inbox_message_id", 0)
    if chat.get("unread_count"):
        return mark
    return max(mark, (chat.get("last_message") or {}).get("id", 0))


def forwarded_from(msg: MsgProxy, users: UserModel) -> str:
    """Name of the user, chat or channel a forwarded msg comes from"""
    origin = (msg.forward or {}).get("origin") or {}
    kind = origin.get("@type")
    if kind == "messageOriginUser":
        name = users.get_user_label(origin.get("sender_user_id") or 0)
    elif kind == "messageOriginHiddenUser":
        name = origin.get("sender_name") or ""
    elif kind in ("messageOriginChat", "messageOriginChannel"):
        chat_id = origin.get("sender_chat_id") or origin.get("chat_id") or 0
        name = users.get_user_label(chat_id)
        if name and (signature := origin.get("author_signature")):
            name = f"{name} ({signature})"
    else:
        name = ""
    return " ".join(CONTROL_RE.sub(" ", name).split())


def body_lines(lines: list[Line]) -> list[Line]:
    """Lines of the text of a msg with the mark for the color of the selected
    msg; the line of a file is not text"""
    return [
        line
        if line and line[0][1] & KIND
        else [(text, style if style & QUOTE else style | BODY) for text, style in line]
        for line in lines
    ]


def last_seen(status: str) -> str:
    """Status of a user with "last seen" worded by MSG_TITLE_LAST_SEEN"""
    fmt = config.MSG_TITLE_LAST_SEEN
    if fmt is None or not status.startswith(LAST_SEEN):
        return status
    return fmt.replace("{ago}", status[len(LAST_SEEN) :])


def msg_date(when: datetime, today: date) -> str:
    """Time of a msg for its header, with the date unless it is of today or
    the days have their rows"""
    defaults = MSG_TIME_FORMATS if config.MSG_HEADER_DAYS else MSG_DATE_FORMATS
    formats = {**defaults, **(config.MSG_DATE_FORMATS or {})}
    if when.date() == today:
        return when.strftime(formats["today"])
    return when.strftime(formats["year" if when.year == today.year else "older"])


def is_media(msg: MsgProxy) -> bool:
    """Whether a msg has a kind to name: a photo, a call, a document"""
    if (msg.is_message and msg.is_text) or msg.content_type == "emoji":
        return False
    return bool(msg.is_message and msg.content_type)


def line_width(line: Line) -> int:
    return sum(string_len_dwc(text) for text, _ in line)


def strip_line(line: Line, chars: str = " ") -> Line:
    """A line without the spaces at its end"""
    line = list(line)
    while line and not line[-1][0].strip(chars):
        line.pop()
    if line:
        line[-1] = (line[-1][0].rstrip(chars), line[-1][1])
    return line


def clip_line(line: Line, width: int) -> Line:
    """A line cut to at most `width` columns"""
    clipped: Line = []
    for text, style in line:
        text = truncate_to_len(text, max(width, 0))
        if text:
            clipped.append((text, style))
        width -= string_len_dwc(text)
    return clipped


def shorten(text: str, excess: int, least: int = 4) -> str:
    """Text that is `excess` columns shorter, with … for what is cut"""
    width = string_len_dwc(text)
    keep = max(width - excess, least)
    if keep >= width:
        return text
    return truncate_to_len(text, keep - 1) + "…"


def shorten_details(line: Line, file_name: str | None, excess: int) -> Line:
    """Media line with a shorter file name: the size and the download mark
    after it stay"""
    if not line or not file_name or file_name not in line[-1][0]:
        return line
    text, style = line[-1]
    return [*line[:-1], (text.replace(file_name, shorten(file_name, excess), 1), style)]


def cursor_row(rows: list[Line]) -> int | None:
    """The first msg row with room for the cursor mark in front of it"""
    need = string_len_dwc(cursor_mark(config.MSG_CURSOR_MARK))
    for i, row in enumerate(rows if need else []):
        if row and row[0][1] & INDENT:
            return i if string_len_dwc(row[0][0]) >= need else None
    return None


def gutter(row: Line, glyph: str, style: int = KIND) -> Line:
    if not glyph:
        return [(" " * MSG_INDENT, INDENT)] + row
    glyph = truncate_to_len(glyph, MSG_INDENT - 1)
    pad = " " * max(MSG_INDENT - 1 - string_len_dwc(glyph), 0)
    return [(pad, INDENT), (glyph, style), (" ", INDENT)] + row


def get_download(local: dict[str, str | bool | int], size: int | None) -> str | None:
    if not size:
        return None
    elif local["is_downloading_completed"]:
        return "yes"
    elif local["is_downloading_active"]:
        d = int(local["downloaded_size"])
        percent = int(d * 100 / size)
        return f"{percent}%"
    return "no"


def _get_action_label(users: UserModel, chat: dict[str, Any]) -> str | None:
    actioner, action = users.get_user_action(chat["id"])
    if actioner and action:
        label = f"{action}..."
        chat_type = get_chat_type(chat)
        if chat_type and is_group(chat_type):
            user_label = users.get_user_label(actioner)
            label = f"{user_label} {label}"

        return label

    return None
