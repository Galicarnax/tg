import unittest
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tg import config
from tg.controllers import Controller, chat_handler, msg_handler


class EscTest(unittest.TestCase):
    def setUp(self) -> None:
        self.model = MagicMock()
        self.model.chats.id_by_index.return_value = 5
        self.model.selected = {5: [1, 2]}
        self.player = MagicMock()
        self.player.playing = True
        self.ctrl = make_controller(model=self.model, player=self.player)
        patches = [
            patch.object(Controller, "remember"),
            patch.object(Controller, "render_msgs"),
            patch.object(Controller, "present_info"),
        ]
        self.remember, *_ = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)

    def press(self, key: str, stops: bool, chats: bool = False) -> None:
        with patch.object(config, "ESC_STOPS_PLAYER", stops):
            (chat_handler if chats else msg_handler)[key](self.ctrl, 1)

    def test_esc_only_discards_the_selection_by_default(self) -> None:
        self.press("^[", stops=False)
        self.player.stop.assert_not_called()
        self.assertEqual(self.model.selected[5], [])

    def test_esc_stops_the_player_and_keeps_the_selection(self) -> None:
        self.press("^[", stops=True)
        self.player.stop.assert_called_once()
        self.remember.assert_called_once()
        self.assertEqual(self.model.selected[5], [1, 2])

    def test_esc_discards_the_selection_when_nothing_plays(self) -> None:
        self.player.playing = False
        self.press("^[", stops=True)
        self.player.stop.assert_not_called()
        self.assertEqual(self.model.selected[5], [])

    def test_second_esc_discards_the_selection(self) -> None:
        self.press("^[", stops=True)
        self.player.playing = False
        self.press("^[", stops=True)
        self.player.stop.assert_called_once()
        self.assertEqual(self.model.selected[5], [])

    def test_esc_stops_the_player_from_the_chat_list(self) -> None:
        self.press("^[", stops=True, chats=True)
        self.player.stop.assert_called_once()

    def test_esc_does_nothing_in_the_chat_list_by_default(self) -> None:
        self.press("^[", stops=False, chats=True)
        self.player.stop.assert_not_called()

    def test_esc_in_the_chat_list_with_nothing_to_stop(self) -> None:
        self.player.playing = False
        self.press("^[", stops=True, chats=True)
        self.player.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
