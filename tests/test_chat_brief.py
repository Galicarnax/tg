import time
import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tg import config
from tg.colors import bold, reverse, yellow
from tg.models import UserModel
from tg.utils import short_ago
from tg.views import BRIEF_MUTED, ChatView

DAY = 86400


def user_model(status: dict[str, Any], bot: bool = False) -> UserModel:
    users = UserModel(MagicMock())
    kind = "userTypeBot" if bot else "userTypeRegular"
    users.users[1] = {"id": 1, "status": status, "type": {"@type": kind}}
    return users


class ShortAgoTest(unittest.TestCase):
    def test_letters_by_age(self) -> None:
        ages = {
            30: "s",
            600: "m",
            2 * 3600: "h",
            10 * 3600: "H",
            DAY + 60: "d",
            3 * DAY: "D",
            10 * DAY: "w",
            100 * DAY: "M",
            500 * DAY: "y",
        }
        now = int(time.time())
        for age, letter in ages.items():
            self.assertEqual(short_ago(now - age), letter, age)

    def test_future_is_blank(self) -> None:
        self.assertEqual(short_ago(int(time.time()) + 2 * DAY), "")


class LastSeenTest(unittest.TestCase):
    def test_online(self) -> None:
        status = {"@type": "userStatusOnline", "expires": time.time() + 60}
        self.assertEqual(user_model(status).last_seen(1), "*")

    def test_online_expired_counts_from_the_expiry(self) -> None:
        status = {"@type": "userStatusOnline", "expires": time.time() - 600}
        self.assertEqual(user_model(status).last_seen(1), "m")

    def test_offline_shows_how_long_ago(self) -> None:
        status = {"@type": "userStatusOffline", "was_online": time.time() - 3 * DAY}
        self.assertEqual(user_model(status).last_seen(1), "D")

    def test_hidden_status(self) -> None:
        for kind in ("userStatusRecently", "userStatusLastWeek", "userStatusLastMonth"):
            self.assertEqual(user_model({"@type": kind}).last_seen(1), "?")

    def test_empty_or_unknown_status(self) -> None:
        self.assertEqual(user_model({"@type": "userStatusEmpty"}).last_seen(1), "!")
        self.assertEqual(user_model({"@type": "userStatusNew"}).last_seen(1), "!")

    def test_bots_and_chats_without_a_user(self) -> None:
        status = {"@type": "userStatusOnline", "expires": time.time() + 60}
        self.assertEqual(user_model(status, bot=True).last_seen(1), "-")
        self.assertEqual(user_model(status).last_seen(-100), "-")


def chat(**fields: Any) -> dict[str, Any]:
    return {
        "id": 1,
        "title": "Alice",
        "unread_count": 0,
        "is_marked_as_unread": False,
        "last_read_outbox_message_id": 0,
        "type": {"@type": "chatTypePrivate"},
        **fields,
    }


class BriefRowTest(unittest.TestCase):
    def draw(
        self,
        chat: dict[str, Any],
        selected: bool = False,
        muted: bool = False,
        mark: str = "▶",
        me: bool = False,
        action: str | None = None,
    ) -> list[tuple[str, int]]:
        view = ChatView.__new__(ChatView)
        view.win = MagicMock()
        view.model = MagicMock()
        view.model.chat_title.side_effect = lambda chat: chat["title"]
        view.model.users.last_seen.return_value = "h"
        view.model.chats.is_muted.return_value = muted
        view.model.is_me.return_value = me
        with (
            patch.object(config, "CURSOR_MARK", mark),
            patch.object(config, "CHAT_FLAGS", {}),
            patch("tg.views.selected_color", lambda color, _: color),
            patch("tg.views.get_date", return_value="12:30"),
            patch.object(ChatView, "_title_attr", return_value=7),
            patch("tg.views._get_action_label", return_value=action),
        ):
            view._draw_brief_row(1, 60, chat, selected, 5)
        return [(c.args[2], c.args[3]) for c in view.win.addstr.call_args_list]

    def texts(self, *args: Any, **kwargs: Any) -> str:
        return "".join(text for text, _ in self.draw(*args, **kwargs))

    def test_one_row_without_preview(self) -> None:
        with patch.object(config, "CHAT_ROWS", 2):
            with patch.object(config, "CHAT_PREVIEW", False):
                self.assertEqual(ChatView._rows(), 1)
            with patch.object(config, "CHAT_PREVIEW", True):
                self.assertEqual(ChatView._rows(), 2)

    def test_row_parts_in_order(self) -> None:
        self.assertEqual(self.texts(chat(unread_count=3)), "  12:30 h Alice [3]")

    def test_cursor_marks_the_selected_chat(self) -> None:
        self.assertEqual(self.texts(chat(), selected=True), "▶ 12:30 h Alice")

    def test_no_cursor_column_without_a_mark(self) -> None:
        self.assertEqual(self.texts(chat(), selected=True, mark=""), "12:30 h Alice")

    def test_title_is_reversed_while_typing(self) -> None:
        self.assertIn(("Alice", 7), self.draw(chat()))
        parts = self.draw(chat(), action="typing...")
        self.assertIn(("Alice", 7 | bold | reverse), parts)

    def test_unread_count_is_bold_yellow(self) -> None:
        self.assertEqual(self.draw(chat(unread_count=3))[-1], (" [3]", yellow | bold))

    def test_muted_unread_count_is_grey(self) -> None:
        parts = self.draw(chat(unread_count=3), muted=True)
        self.assertEqual(parts[-1], (" [3]", BRIEF_MUTED))

    def test_marked_as_unread(self) -> None:
        self.assertEqual(self.texts(chat(is_marked_as_unread=True))[-4:], " [*]")

    def test_my_unread_msg_shows_u(self) -> None:
        with patch.object(ChatView, "_status_flags", return_value=["unseen", "muted"]):
            self.assertTrue(self.texts(chat()).endswith("Alice U"))

    def test_muted_without_unread_shows_m(self) -> None:
        with patch.object(ChatView, "_status_flags", return_value=["seen", "muted"]):
            self.assertTrue(self.texts(chat(), muted=True).endswith("Alice M"))

    def test_flag_labels_follow_chat_flags(self) -> None:
        view = ChatView.__new__(ChatView)
        with (
            patch.object(config, "CHAT_FLAGS", {"muted": "x"}),
            patch.object(ChatView, "_status_flags", return_value=["muted"]),
        ):
            self.assertEqual(view._brief_unread(chat()), "x")


if __name__ == "__main__":
    unittest.main()
