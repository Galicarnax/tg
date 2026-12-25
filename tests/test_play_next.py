import unittest
from typing import Any
from unittest.mock import patch

from tests.helpers import player_controller, voice
from tg import config

AUDIO = "audio"


class PlayNextTest(unittest.TestCase):
    def played_next(self, play_next: Any, kind: str = "voice") -> bool:
        """Whether the msg after the finished one starts by itself"""
        ctrl, m = player_controller([voice(9), voice(7)])
        m.player.key = (5, 7)
        ctrl.playing_kind = kind
        with (
            patch.object(config, "PLAY_NEXT", play_next),
            patch.object(type(ctrl), "play_neighbour") as play,
        ):
            ctrl.auto_next((5, 7))
        return play.called

    def test_next_one_plays_by_default(self) -> None:
        self.assertEqual(config.PLAY_NEXT, ("voice", "audio"))
        self.assertTrue(self.played_next(("voice", "audio")))
        self.assertTrue(self.played_next(("voice", "audio"), AUDIO))

    def test_voice_msg_can_be_the_last_one_played(self) -> None:
        self.assertFalse(self.played_next(("audio",)))
        self.assertTrue(self.played_next(("audio",), AUDIO))

    def test_nothing_plays_by_itself_when_empty(self) -> None:
        self.assertFalse(self.played_next(()))
        self.assertFalse(self.played_next((), AUDIO))

    def test_true_and_false_stand_for_all_and_none(self) -> None:
        self.assertTrue(self.played_next(True))
        self.assertFalse(self.played_next(False))
        self.assertFalse(self.played_next(None))

    def test_next_and_previous_still_work_by_hand(self) -> None:
        ctrl, m = player_controller([voice(9), voice(7)])
        m.player.key = (5, 7)
        ctrl.playing_kind = "voice"
        with patch.object(config, "PLAY_NEXT", ()):
            ctrl.play_neighbour(1)
        self.assertEqual(m.player.play.call_args.args[2], (5, 9))

    def test_finished_msg_is_not_resumed_later(self) -> None:
        ctrl, _ = player_controller([voice(9), voice(7)])
        ctrl.playing_kind = "voice"
        ctrl.resume = {"chat_id": 5, "msg_id": 7, "position": 3.0}
        with (
            patch.object(config, "PLAY_NEXT", ()),
            patch.object(type(ctrl), "forget_resume") as forget,
        ):
            ctrl.auto_next((5, 7))
        forget.assert_called_once()


if __name__ == "__main__":
    unittest.main()
