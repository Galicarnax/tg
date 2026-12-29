import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tg import config
from tg.colors import bold, cyan, yellow
from tg.images import Images
from tg.views import BOLD, NAME, MsgView, cursor_row, gutter, title_attr

NAME_ROW = [("Alice", NAME | BOLD)]
TEXT_ROW = gutter([("hi", 0)], "")
PHOTO_ROW = gutter([("photo", 0)], "▣")
WIDE_ROW = gutter([("photo", 0)], "📷")


class CursorRowTest(unittest.TestCase):
    def row(self, rows: list[Any], mark: str = "▶") -> int | None:
        with patch.object(config, "CURSOR_MARK", mark):
            return cursor_row(rows)

    def test_no_mark_by_default(self) -> None:
        self.assertIsNone(self.row([TEXT_ROW], mark=""))

    def test_first_row_of_the_msg(self) -> None:
        self.assertEqual(self.row([TEXT_ROW, TEXT_ROW]), 0)

    def test_row_under_the_name(self) -> None:
        self.assertEqual(self.row([NAME_ROW, TEXT_ROW, TEXT_ROW]), 1)

    def test_fits_next_to_a_narrow_kind_glyph(self) -> None:
        self.assertEqual(self.row([NAME_ROW, PHOTO_ROW]), 1)

    def test_skipped_when_the_glyph_fills_the_gutter(self) -> None:
        self.assertIsNone(self.row([NAME_ROW, WIDE_ROW, TEXT_ROW]))

    def test_skipped_when_the_mark_is_wider_than_the_gutter(self) -> None:
        self.assertIsNone(self.row([TEXT_ROW], mark="====>"))

    def test_name_alone_has_no_row_for_it(self) -> None:
        self.assertIsNone(self.row([NAME_ROW]))


class DrawTest(unittest.TestCase):
    def marks(self, mark: str) -> list[tuple[int, int, str]]:
        view = MsgView.__new__(MsgView)
        view.images = Images(MagicMock())
        view.win = MagicMock()
        view._refresh = MagicMock()
        view.h, view.w = 20, 60
        view.model = MagicMock()
        placed = [
            ([NAME_ROW, TEXT_ROW], False, 3, 7),
            ([NAME_ROW, TEXT_ROW, TEXT_ROW], True, 5, 7),
        ]
        chat = {"id": 1, "last_read_inbox_message_id": 0, "unread_count": 0}
        with (
            patch.object(config, "CURSOR_MARK", mark),
            patch.object(MsgView, "_place_msgs", return_value=placed),
            patch.object(MsgView, "_msg_title", return_value="title"),
            patch.object(MsgView, "_style_attr", return_value=0),
            patch("tg.views.SELECTED_BG", None),
            patch("tg.views.get_color", lambda fg, bg: fg),
            patch("tg.views.selected_color", lambda fg, _: fg),
        ):
            view.draw(0, [], chat)
        calls = [c.args for c in view.win.addstr.call_args_list]
        return [(y, x, text) for y, x, text, attr in calls if attr == yellow]

    def test_mark_in_front_of_the_selected_msg_only(self) -> None:
        self.assertEqual(self.marks("▶"), [(6, 0, "▶")])

    def test_nothing_drawn_without_a_mark(self) -> None:
        self.assertEqual(self.marks(""), [])


class TitleColorTest(unittest.TestCase):
    def attr(self, color: int | None) -> int:
        with (
            patch.object(config, "TITLE_COLOR", color),
            patch("tg.views.get_color", lambda fg, bg: fg << 8),
        ):
            return title_attr()

    def test_configured_color(self) -> None:
        self.assertEqual(self.attr(202), 202 << 8 | bold)

    def test_none_keeps_cyan(self) -> None:
        self.assertEqual(self.attr(None), cyan << 8 | bold)


if __name__ == "__main__":
    unittest.main()
