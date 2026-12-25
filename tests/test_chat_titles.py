import unittest
from unittest.mock import MagicMock, patch

from tg import config
from tg.models import Model
from tg.views import MsgView

ME = {"id": 7, "title": "Paul", "type": {"@type": "chatTypePrivate", "user_id": 7}}
ALICE = {"id": 1, "title": "Alice", "type": {"@type": "chatTypePrivate", "user_id": 1}}
GROUP = {"id": -100, "title": "A Very Long Name", "type": {"@type": "chatTypeSecret"}}


def model() -> Model:
    m = Model.__new__(Model)
    m.users = MagicMock()
    m.users.get_me.return_value = {"id": 7}
    m.users.get_status.return_value = "online"
    m.users.get_user_action.return_value = (None, None)
    return m


class ChatTitlesTest(unittest.TestCase):
    def test_titles_stay_as_they_are_by_default(self) -> None:
        for titles in ({}, None):
            with patch.object(config, "CHAT_TITLES", titles):
                self.assertEqual(model().chat_title(ALICE), "Alice")

    def test_renamed_by_title_or_by_id(self) -> None:
        with patch.object(config, "CHAT_TITLES", {"Alice": "Al", -100: "work"}):
            self.assertEqual(model().chat_title(ALICE), "Al")
            self.assertEqual(model().chat_title(GROUP), "work")

    def test_id_wins_over_title(self) -> None:
        with patch.object(config, "CHAT_TITLES", {"Alice": "by title", 1: "by id"}):
            self.assertEqual(model().chat_title(ALICE), "by id")

    def test_saved_messages_keeps_its_own_title(self) -> None:
        with (
            patch.object(config, "CHAT_TITLES", {"Paul": "me", 7: "me"}),
            patch.object(config, "SAVED_MESSAGES", "Notes"),
        ):
            self.assertEqual(model().chat_title(ME), "Notes")

    def test_msg_header_shows_the_new_title(self) -> None:
        view = MsgView.__new__(MsgView)
        view.model = model()
        view.w = 20
        with patch.object(config, "CHAT_TITLES", {"Alice": "Al"}):
            self.assertEqual(view._msg_title(ALICE).strip(), "Al: online")


if __name__ == "__main__":
    unittest.main()
