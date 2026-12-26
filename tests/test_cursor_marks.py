import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import row_text
from tests.test_chat_brief import chat
from tests.test_msg_header import HeaderCase, text
from tg import config
from tg.colors import yellow
from tg.msg import MsgProxy
from tg.views import INDENT, ChatView, MsgView, cursor_mark, cursor_row, header_indent

LONG = "\n".join(f"line {i}" for i in range(1, 4))


def marks(common: str, chats: str | None = None, msgs: str | None = None) -> Any:
    return patch.multiple(
        config, CURSOR_MARK=common, CHAT_CURSOR_MARK=chats, MSG_CURSOR_MARK=msgs
    )


class CursorMarkTest(unittest.TestCase):
    def test_common_mark_by_default(self) -> None:
        with marks("▶"):
            self.assertEqual(cursor_mark(config.CHAT_CURSOR_MARK), "▶")
            self.assertEqual(cursor_mark(config.MSG_CURSOR_MARK), "▶")

    def test_mark_of_a_pane(self) -> None:
        with marks("▶", chats="→", msgs="»"):
            self.assertEqual(cursor_mark(config.CHAT_CURSOR_MARK), "→")
            self.assertEqual(cursor_mark(config.MSG_CURSOR_MARK), "»")

    def test_pane_without_a_mark(self) -> None:
        with marks("▶", msgs=""):
            self.assertEqual(cursor_mark(config.CHAT_CURSOR_MARK), "▶")
            self.assertEqual(cursor_mark(config.MSG_CURSOR_MARK), "")

    def test_mark_for_one_pane_only(self) -> None:
        with marks("", chats="▶"):
            self.assertEqual(cursor_mark(config.CHAT_CURSOR_MARK), "▶")
            self.assertEqual(cursor_mark(config.MSG_CURSOR_MARK), "")

    def test_no_mark_at_all(self) -> None:
        with marks(None):  # ty: ignore[invalid-argument-type]
            self.assertEqual(cursor_mark(config.MSG_CURSOR_MARK), "")


class HeaderIndentTest(HeaderCase):
    def test_indent_is_the_mark_and_a_space(self) -> None:
        for mark, indent in (("", 0), ("▶", 2), ("=>", 3), ("👉", 3)):
            with marks("", msgs=mark):
                self.assertEqual(header_indent(), indent, mark)

    def test_indent_by_the_common_mark(self) -> None:
        with marks("▶"):
            self.assertEqual(header_indent(), 2)
        with marks("▶", msgs=""):
            self.assertEqual(header_indent(), 0)

    def test_header_starts_at_the_edge_without_a_mark(self) -> None:
        with marks("▶", msgs=""):
            self.assertEqual(
                self.rows(text(LONG)), ["12:00 Alice line 1", " line 2", " line 3"]
            )

    def test_header_leaves_room_for_the_mark(self) -> None:
        with marks("▶"):
            self.assertEqual(
                self.rows(text(LONG)),
                ["  12:00 Alice line 1", "   line 2", "   line 3"],
            )

    def test_header_leaves_room_for_a_wide_mark(self) -> None:
        with marks("", msgs="=>"):
            self.assertEqual(
                self.rows(text(LONG)),
                ["   12:00 Alice line 1", "    line 2", "    line 3"],
            )

    def test_text_has_the_columns_of_the_mark(self) -> None:
        # 20 columns, one is spare; the text is one column deeper than the header
        message = text("x\naaaa bbbb cccc ddd")
        with marks("▶"):
            with_mark = self.rows(message, width=20)
        with marks("▶", msgs=""):
            without = self.rows(message, width=20)
        self.assertEqual(with_mark[1:], ["   aaaa bbbb cccc", "   ddd"])
        self.assertEqual(without[1:], [" aaaa bbbb cccc ddd"])

    def test_rows_still_start_with_the_indent_span(self) -> None:
        with marks("", msgs=""):
            rows, head, _ = self.view()._header_rows(MsgProxy(text(LONG)), True)
        self.assertEqual(
            [row[0] for row in rows], [("", INDENT), (" ", INDENT), (" ", INDENT)]
        )
        self.assertEqual(row_text(head or []), "12:00 Alice")

    def test_service_msg_starts_at_the_edge_too(self) -> None:
        pinned = text("x")
        pinned["content"] = {"@type": "messagePinMessage", "message_id": 5}
        with marks("▶", msgs=""):
            row = self.rows(pinned)[0]
        self.assertTrue(row.startswith("12:00 "))


class CursorRowTest(HeaderCase):
    def row(self, selected: bool = True) -> int | None:
        rows, _, _ = self.view()._header_rows(MsgProxy(text(LONG)), selected)
        return cursor_row(rows)

    def test_mark_of_the_msgs_is_on_the_header(self) -> None:
        with marks("", msgs="▶"):
            self.assertEqual(self.row(), 0)

    def test_no_row_for_a_mark_that_is_off_for_the_msgs(self) -> None:
        with marks("▶", msgs=""):
            self.assertIsNone(self.row())

    def test_wide_mark_has_its_room(self) -> None:
        with marks("", msgs="=>"):
            self.assertEqual(self.row(), 0)


class DrawTest(HeaderCase):
    def drawn(self) -> list[tuple[int, int, str]]:
        view = self.view()
        win = MagicMock()
        view.win = win
        view._refresh = MagicMock()
        rows, _, _ = view._header_rows(MsgProxy(text("hi")), True)
        chat_ = {"id": 7, "last_read_inbox_message_id": 0, "unread_count": 0}
        with (
            patch.object(MsgView, "_place_msgs", return_value=[(rows, True, 4, 7)]),
            patch.object(MsgView, "_msg_title", return_value="title"),
            patch.object(MsgView, "_style_attr", return_value=0),
            patch("tg.views.SELECTED_BG", None),
            patch("tg.views.get_color", lambda fg, bg: fg),
            patch("tg.views.selected_color", lambda fg, _: fg),
        ):
            view.draw(0, [], chat_)
        calls = [call.args for call in win.addstr.call_args_list]
        return [(y, x, part) for y, x, part, attr in calls if y == 4]

    def test_mark_of_the_msgs_is_drawn(self) -> None:
        with marks("▶", msgs="»"):
            drawn = self.drawn()
        self.assertIn((4, 0, "»"), drawn)
        self.assertIn((4, 2, "12:00"), drawn)

    def test_header_is_drawn_at_the_edge_without_a_mark(self) -> None:
        with marks("▶", msgs=""):
            drawn = self.drawn()
        self.assertIn((4, 0, "12:00"), drawn)
        self.assertNotIn("▶", [part for _, _, part in drawn])


class ChatListTest(unittest.TestCase):
    def row(self, selected: bool = True) -> list[tuple[str, int]]:
        view = ChatView.__new__(ChatView)
        win = MagicMock()
        view.win = win
        view.model = MagicMock()
        view.model.chat_title.side_effect = lambda chat: chat["title"]
        view.model.users.last_seen.return_value = "h"
        view.model.chats.is_muted.return_value = False
        view.model.is_me.return_value = False
        with (
            patch.object(config, "CHAT_FLAGS", {}),
            patch.object(config, "CHAT_TYPE_ICONS", {}),
            patch("tg.views.selected_color", lambda color, _: color),
            patch("tg.views.get_date", return_value="12:30"),
            patch.object(ChatView, "_title_attr", return_value=7),
            patch("tg.views._get_action_label", return_value=None),
        ):
            view._draw_brief_row(1, 60, chat(), selected, 5)
        return [(call.args[2], call.args[3]) for call in win.addstr.call_args_list]

    def text(self, selected: bool = True) -> str:
        return "".join(part for part, _ in self.row(selected))

    def test_common_mark(self) -> None:
        with marks("▶"):
            self.assertEqual(self.text(), "▶ 12:30 h Alice")
            self.assertEqual(self.text(selected=False), "  12:30 h Alice")

    def test_mark_of_the_chat_list(self) -> None:
        with marks("", chats="→"):
            self.assertEqual(self.row()[0], ("→ ", yellow))

    def test_no_column_when_the_mark_is_off_for_the_chat_list(self) -> None:
        with marks("▶", chats=""):
            self.assertEqual(self.text(), "12:30 h Alice")
            self.assertEqual(self.text(selected=False), "12:30 h Alice")

    def test_mark_of_the_msgs_is_not_the_one_of_the_chat_list(self) -> None:
        with marks("", msgs="▶"):
            self.assertEqual(self.text(), "12:30 h Alice")


if __name__ == "__main__":
    unittest.main()
