import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tg import config
from tg.images import Images
from tg.models import Model
from tg.views import MsgView, last_seen

ME = {"id": 7, "title": "Paul", "type": {"@type": "chatTypePrivate", "user_id": 7}}
ALICE = {"id": 1, "title": "Alice", "type": {"@type": "chatTypePrivate", "user_id": 1}}
TEAM = {
    "id": -5,
    "title": "Team",
    "type": {"@type": "chatTypeBasicGroup", "basic_group_id": 5},
}
BRACKETS = "{title} ({status})"


def make_view(
    status: str = "online",
    width: int = 40,
    action: tuple[int | None, str | None] = (None, None),
    label: str = "Bob",
) -> MsgView:
    model = Model.__new__(Model)
    model.users = MagicMock()
    model.users.get_me.return_value = {"id": 7}
    model.users.get_status.return_value = status
    model.users.get_user_action.return_value = action
    model.users.get_group_info.return_value = {"member_count": 3}
    model.users.get_user_label.return_value = label
    view = MsgView.__new__(MsgView)
    view.images = Images(MagicMock())
    view.model = model
    view.w = width
    return view


class TitleCase(unittest.TestCase):
    def setUp(self) -> None:
        for name, value in (
            ("MSG_TITLE", "{title}: {status}"),
            ("MSG_TITLE_STATUS_COLOR", None),
            ("MSG_TITLE_LAST_SEEN", "last seen {ago}"),
            ("CHAT_TITLES", {}),
            ("SAVED_MESSAGES", "Saved Messages"),
            ("SAVED_MESSAGES_STATUS", False),
        ):
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def title(self, chat: dict[str, Any] = ALICE, **kwargs: Any) -> str:
        return make_view(**kwargs)._msg_title(chat).strip()


class TitleTest(TitleCase):
    def test_default_title(self) -> None:
        self.assertEqual(self.title(), "Alice: online")
        self.assertEqual(
            self.title(status="last seen 2 minutes ago"),
            "Alice: last seen 2 minutes ago",
        )

    def test_title_is_centered_and_as_wide_as_the_pane(self) -> None:
        title = make_view(width=21)._msg_title(ALICE)
        self.assertEqual(title, "Alice: online".center(21))

    def test_title_from_the_config(self) -> None:
        with patch.object(config, "MSG_TITLE", BRACKETS):
            self.assertEqual(self.title(), "Alice (online)")
            self.assertEqual(self.title(TEAM), "Team (3 members)")

    def test_empty_format_is_the_default_one(self) -> None:
        with patch.object(config, "MSG_TITLE", ""):
            self.assertEqual(self.title(), "Alice: online")

    def test_typing_is_the_status(self) -> None:
        view = make_view(action=(3, "typing"))
        with patch.object(config, "MSG_TITLE", BRACKETS):
            self.assertEqual(view._msg_title(TEAM).strip(), "Team (Bob typing...)")
            self.assertEqual(view._msg_title(ALICE).strip(), "Alice (typing...)")

    def test_chat_without_a_status_has_only_its_name(self) -> None:
        with patch.object(config, "MSG_TITLE", BRACKETS):
            self.assertEqual(self.title(status=""), "Alice")

    def test_default_title_without_a_status_is_as_it_was(self) -> None:
        self.assertEqual(self.title(status=""), "Alice:")

    def test_saved_messages_have_only_the_title(self) -> None:
        with patch.object(config, "MSG_TITLE", BRACKETS):
            view = make_view()
            self.assertEqual(view._msg_title(ME).strip(), "Saved Messages")
        self.assertEqual(view.title_parts, ())

    def test_braces_in_a_name_or_a_format_are_plain_text(self) -> None:
        chat = {**ALICE, "title": "{status} {x}"}
        with patch.object(config, "MSG_TITLE", "{title} {y} [{status}]"):
            self.assertEqual(self.title(chat), "{status} {x} {y} [online]")

    def test_title_that_does_not_fit_is_cut(self) -> None:
        with patch.object(config, "MSG_TITLE", BRACKETS):
            self.assertEqual(self.title(width=9), "Alice (on")


class SavedMessagesTest(TitleCase):
    def test_no_status_by_default(self) -> None:
        self.assertEqual(self.title(ME, status="last seen recently"), "Saved Messages")

    def test_my_status(self) -> None:
        with patch.object(config, "SAVED_MESSAGES_STATUS", True):
            self.assertEqual(
                self.title(ME, status="last seen recently"),
                "Saved Messages: last seen recently",
            )
            self.assertEqual(self.title(ME), "Saved Messages: online")

    def test_my_status_by_the_formats(self) -> None:
        view = make_view(status="last seen 2 minutes ago", width=44)
        with (
            patch.object(config, "SAVED_MESSAGES_STATUS", True),
            patch.object(config, "MSG_TITLE", BRACKETS),
            patch.object(config, "MSG_TITLE_LAST_SEEN", "{ago}"),
        ):
            title = view._msg_title(ME)
        self.assertEqual(title.strip(), "Saved Messages (2 minutes ago)")
        ((x, part),) = view.title_parts
        self.assertEqual(part, " (2 minutes ago)")
        self.assertEqual(title[x : x + len(part)], part)

    def test_only_the_title_while_my_status_is_not_known(self) -> None:
        with (
            patch.object(config, "SAVED_MESSAGES_STATUS", True),
            patch.object(config, "MSG_TITLE", BRACKETS),
        ):
            self.assertEqual(self.title(ME, status=""), "Saved Messages")


class LastSeenTest(TitleCase):
    def test_words_stay_by_default(self) -> None:
        self.assertEqual(last_seen("last seen recently"), "last seen recently")

    def test_words_are_left_out(self) -> None:
        with patch.object(config, "MSG_TITLE_LAST_SEEN", "{ago}"):
            self.assertEqual(last_seen("last seen 2 minutes ago"), "2 minutes ago")
            self.assertEqual(last_seen("last seen recently"), "recently")
            self.assertEqual(last_seen("last seen last week"), "last week")

    def test_other_words(self) -> None:
        with patch.object(config, "MSG_TITLE_LAST_SEEN", "seen {ago}"):
            self.assertEqual(last_seen("last seen yesterday"), "seen yesterday")

    def test_other_statuses_stay(self) -> None:
        with patch.object(config, "MSG_TITLE_LAST_SEEN", "{ago}"):
            for status in ("online", "bot", ""):
                self.assertEqual(last_seen(status), status)

    def test_none_keeps_the_status(self) -> None:
        with patch.object(config, "MSG_TITLE_LAST_SEEN", None):
            self.assertEqual(last_seen("last seen recently"), "last seen recently")

    def test_title_of_a_private_chat(self) -> None:
        with (
            patch.object(config, "MSG_TITLE", BRACKETS),
            patch.object(config, "MSG_TITLE_LAST_SEEN", "{ago}"),
        ):
            self.assertEqual(
                self.title(status="last seen 2 minutes ago"), "Alice (2 minutes ago)"
            )

    def test_members_of_a_group_are_not_reworded(self) -> None:
        view = make_view(action=(3, "typing"), label="last seen")
        with patch.object(config, "MSG_TITLE_LAST_SEEN", "{ago}"):
            self.assertEqual(view._msg_title(TEAM).strip(), "Team: last seen typing...")


class TitlePartsTest(TitleCase):
    def test_part_after_the_name(self) -> None:
        view = make_view(width=24)
        with patch.object(config, "MSG_TITLE", BRACKETS):
            title = view._msg_title(ALICE)
        self.assertEqual(title, "     Alice (online)     ")
        self.assertEqual(view.title_parts, ((10, " (online)"),))

    def test_parts_on_both_sides_of_the_name(self) -> None:
        view = make_view(width=24)
        with patch.object(config, "MSG_TITLE", "[{status}] {title} ·"):
            title = view._msg_title(ALICE)
        self.assertEqual(title, "    [online] Alice ·    ")
        self.assertEqual(view.title_parts, ((4, "[online] "), (18, " ·")))

    def test_parts_are_where_the_text_has_them(self) -> None:
        for width in range(1, 40):
            for name in ("A", "Al", "Alice", "A long name of a chat"):
                view = make_view(width=width)
                with patch.object(config, "MSG_TITLE", BRACKETS):
                    title = view._msg_title({**ALICE, "title": name})
                self.assertEqual(title, f"{name} (online)".center(width)[:width])
                for x, part in view.title_parts:
                    self.assertEqual(title[x : x + len(part)], part, (width, name))

    def test_part_after_a_wide_name_is_at_its_column(self) -> None:
        view = make_view(width=20)
        with patch.object(config, "MSG_TITLE", BRACKETS):
            title = view._msg_title({**ALICE, "title": "日本"})
        self.assertEqual(title.strip(), "日本 (online)")
        left = len(title) - len(title.lstrip())
        self.assertEqual(view.title_parts, ((left + 4, " (online)"),))

    def test_part_that_does_not_fit_is_cut(self) -> None:
        view = make_view(width=9)
        with patch.object(config, "MSG_TITLE", BRACKETS):
            view._msg_title(ALICE)
        self.assertEqual(view.title_parts, ((5, " (on"),))

    def test_no_parts_when_only_the_name_fits(self) -> None:
        view = make_view(width=5)
        with patch.object(config, "MSG_TITLE", BRACKETS):
            view._msg_title(ALICE)
        self.assertEqual(view.title_parts, ())

    def test_no_parts_without_a_status(self) -> None:
        view = make_view(status="")
        with patch.object(config, "MSG_TITLE", BRACKETS):
            view._msg_title(ALICE)
        self.assertEqual(view.title_parts, ())


class DrawTest(TitleCase):
    def drawn(self, color: int | None) -> list[tuple[Any, ...]]:
        view = make_view(width=24)
        view.h = 10
        win = MagicMock()
        view.win = win
        view._refresh = MagicMock()
        chat = {**ALICE, "last_read_inbox_message_id": 0, "unread_count": 0}
        with (
            patch.object(config, "MSG_TITLE", BRACKETS),
            patch.object(config, "MSG_TITLE_STATUS_COLOR", color),
            patch.object(config, "TITLE_COLOR", 6),
            patch.object(MsgView, "_place_msgs", return_value=[]),
            patch("tg.views.log"),
            patch("tg.views.get_color", lambda fg, bg: fg * 1000),
        ):
            view.draw(0, [], chat)
        return [call.args for call in win.addstr.call_args_list]

    def test_status_has_the_color_of_the_title_by_default(self) -> None:
        drawn = self.drawn(None)
        self.assertEqual(len(drawn), 1)
        self.assertEqual(drawn[0][:3], (0, 0, "     Alice (online)     "))

    def test_status_has_its_color_over_the_title(self) -> None:
        drawn = self.drawn(245)
        self.assertEqual(drawn[0][:3], (0, 0, "     Alice (online)     "))
        self.assertEqual(drawn[1], (0, 10, " (online)", 245000))

    def test_parts_of_the_last_title_are_not_drawn_again(self) -> None:
        view = make_view(width=24)
        view.h = 10
        win = MagicMock()
        view.win = win
        view._refresh = MagicMock()
        view.title_parts = ((3, "old"),)
        chat = {**ME, "last_read_inbox_message_id": 0, "unread_count": 0}
        with (
            patch.object(config, "MSG_TITLE_STATUS_COLOR", 245),
            patch.object(MsgView, "_place_msgs", return_value=[]),
            patch("tg.views.log"),
            patch("tg.views.get_color", lambda fg, bg: 0),
        ):
            view.draw(0, [], chat)
        self.assertEqual(len(win.addstr.call_args_list), 1)


if __name__ == "__main__":
    unittest.main()
