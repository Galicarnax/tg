import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tg import config, icons
from tg.views import ChatView

ICONS = {"group": "G", "channel": "C", "bot": "B", "private": "P"}
TYPES = {
    "private": {"@type": "chatTypePrivate"},
    "secret": {"@type": "chatTypeSecret"},
    "group": {"@type": "chatTypeBasicGroup"},
    "supergroup": {"@type": "chatTypeSupergroup", "is_channel": False},
    "channel": {"@type": "chatTypeSupergroup", "is_channel": True},
}


def chat(kind: str = "private", **fields: Any) -> dict[str, Any]:
    return {
        "id": 1,
        "title": "Alice",
        "unread_count": 0,
        "is_marked_as_unread": False,
        "last_read_outbox_message_id": 0,
        "type": TYPES[kind],
        **fields,
    }


def make_view(bot: bool = False, me: bool = False) -> ChatView:
    view = ChatView.__new__(ChatView)
    view.win = MagicMock()
    view.model = MagicMock()
    view.model.chat_title.side_effect = lambda chat: chat["title"]
    view.model.users.last_seen.return_value = "h"
    view.model.users.is_bot.return_value = bot
    view.model.users.is_online.return_value = False
    view.model.chats.is_muted.return_value = False
    view.model.is_me.return_value = me
    return view


class ChatIconTest(unittest.TestCase):
    def icon(self, kind: str, type_icons: Any = ICONS, **who: bool) -> str:
        with patch.object(config, "CHAT_TYPE_ICONS", type_icons):
            return make_view(**who)._chat_icon(chat(kind))

    def test_no_icons_by_default(self) -> None:
        self.assertEqual(self.icon("group", {}), "")
        self.assertEqual(self.icon("group", None), "")

    def test_icon_of_each_type(self) -> None:
        self.assertEqual(self.icon("private"), "P ")
        self.assertEqual(self.icon("group"), "G ")
        self.assertEqual(self.icon("supergroup"), "G ")
        self.assertEqual(self.icon("channel"), "C ")
        self.assertEqual(self.icon("private", bot=True), "B ")

    def test_secret_chat_has_its_own_icon_or_the_private_one(self) -> None:
        self.assertEqual(self.icon("secret"), "P ")
        self.assertEqual(self.icon("secret", {**ICONS, "secret": "S"}), "S ")

    def test_saved_messages_have_their_own_icon_or_the_private_one(self) -> None:
        self.assertEqual(self.icon("private", me=True), "P ")
        self.assertEqual(self.icon("private", {**ICONS, "saved": "*"}, me=True), "* ")
        self.assertEqual(self.icon("private", {**ICONS, "saved": "*"}), "P ")

    def test_bot_is_a_private_chat_without_an_icon_for_bots(self) -> None:
        self.assertEqual(self.icon("private", {"private": "P"}, bot=True), "P ")

    def test_titles_line_up_when_icons_differ_in_width(self) -> None:
        type_icons = {"group": "👥", "private": "p"}
        self.assertEqual(self.icon("group", type_icons), "👥 ")
        self.assertEqual(self.icon("private", type_icons), "p  ")
        # and when a type has no icon at all
        self.assertEqual(self.icon("channel", type_icons), "   ")

    def test_set_of_icons_to_start_from(self) -> None:
        self.assertEqual(self.icon("group", icons.CHAT_TYPE_ICONS), "👥 ")
        self.assertEqual(self.icon("channel", icons.CHAT_TYPE_ICONS), "📢 ")
        self.assertEqual(self.icon("private", icons.CHAT_TYPE_ICONS), "👤 ")
        self.assertEqual(self.icon("private", icons.CHAT_TYPE_ICONS, bot=True), "🤖 ")


class RowsTest(unittest.TestCase):
    def drawn(self, rows: str, type_icons: Any = ICONS, kind: str = "group") -> str:
        view, win = make_view(), MagicMock()
        view.win = win
        with (
            patch.object(config, "CHAT_TYPE_ICONS", type_icons),
            patch.object(config, "CURSOR_MARK", ""),
            patch.object(config, "CHAT_FLAGS", {}),
            patch("tg.views.selected_color", lambda color, _: color),
            patch("tg.views.get_date", return_value="12:30"),
            patch("tg.views._get_action_label", return_value=None),
            patch.object(ChatView, "_title_attr", return_value=7),
            patch.object(ChatView, "_sender_attr", return_value=0),
            patch.object(ChatView, "_get_last_msg_data", return_value=("Bob", "hi")),
            patch.object(ChatView, "_online_label", return_value=""),
            patch.object(ChatView, "_status_flags", return_value=[]),
            patch.object(ChatView, "_counter_flags", return_value=[]),
        ):
            if rows == "brief":
                view._draw_brief_row(1, 60, chat(kind), False, 5)
            elif rows == "one":
                view._draw_one_row(1, 60, chat(kind), False, 5)
            else:
                view._draw_two_rows(1, 60, chat(kind), False)
        calls = sorted(win.addstr.call_args_list, key=lambda c: c.args[:2])
        return "".join(c.args[2] for c in calls if c.args[0] == 1)

    def test_icon_is_before_the_title_in_every_layout(self) -> None:
        for rows in ("brief", "one", "two"):
            with self.subTest(rows=rows):
                self.assertIn("G Alice", self.drawn(rows))
                self.assertNotIn("G Alice", self.drawn(rows, {}))
                self.assertIn("Alice", self.drawn(rows, {}))

    def test_icon_has_the_color_of_the_title(self) -> None:
        view, win = make_view(), MagicMock()
        view.win = win
        with (
            patch.object(config, "CHAT_TYPE_ICONS", ICONS),
            patch.object(config, "CURSOR_MARK", ""),
            patch("tg.views.selected_color", lambda color, _: color),
            patch("tg.views.get_date", return_value="12:30"),
            patch("tg.views._get_action_label", return_value=None),
            patch.object(ChatView, "_title_attr", return_value=7),
        ):
            view._draw_brief_row(1, 60, chat("channel"), False, 5)
        drawn = [(c.args[2], c.args[3]) for c in win.addstr.call_args_list]
        self.assertIn(("C ", 7), drawn)


if __name__ == "__main__":
    unittest.main()
