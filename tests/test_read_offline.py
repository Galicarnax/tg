import unittest
from typing import Any
from unittest import mock
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tg import config, controllers
from tg.controllers import Controller
from tg.models import Model
from tg.tdlib import Tdlib
from tg.update_handlers import update_message_send_succeeded


def model_with_msgs() -> tuple[Model, MagicMock]:
    tg = MagicMock()
    model = Model(tg)
    model.chats.chats = [{"id": 7, "last_message": {"id": 30}}]
    ids = [30, 20, 10]
    model.msgs.msg_ids[7] = ids
    model.msgs.msgs[7] = {i: {"id": i, "chat_id": 7} for i in ids}
    model.msgs.current_msgs[7] = 1
    return model, tg


class ReadOnMoveTest(unittest.TestCase):
    def viewed(self, read_on_move: bool, move: str) -> list[Any]:
        model, tg = model_with_msgs()
        with patch.object(config, "READ_ON_MOVE", read_on_move):
            getattr(model, move)()
        return [c.args for c in tg.view_messages.call_args_list]

    def test_moving_reads_by_default(self) -> None:
        self.assertEqual(self.viewed(True, "next_msg"), [(7, [30])])
        self.assertEqual(self.viewed(True, "prev_msg"), [(7, [10])])
        self.assertEqual(self.viewed(True, "jump_bottom"), [(7, [30])])

    def test_moving_reads_nothing_when_turned_off(self) -> None:
        for move in ("next_msg", "prev_msg", "jump_bottom"):
            self.assertEqual(self.viewed(False, move), [], move)

    def test_cursor_still_moves_when_turned_off(self) -> None:
        model, _ = model_with_msgs()
        with patch.object(config, "READ_ON_MOVE", False):
            self.assertTrue(model.next_msg())
        self.assertEqual(model.current_msg_id, 30)

    def test_bottom_of_a_detached_window(self) -> None:
        for read_on_move, viewed in ((True, [(7, [30])]), (False, [])):
            model, tg = model_with_msgs()
            model.detached.add(7)
            with patch.object(config, "READ_ON_MOVE", read_on_move):
                self.assertTrue(model.jump_bottom())
            calls = [c.args for c in tg.view_messages.call_args_list]
            self.assertEqual(calls, viewed)
            self.assertNotIn(7, model.detached)

    def test_sending_reads_the_chat_either_way(self) -> None:
        for read_on_move in (True, False):
            model, tg = model_with_msgs()
            with (
                patch.object(config, "READ_ON_MOVE", read_on_move),
                patch("tg.models.send_error", return_value=""),
            ):
                self.assertEqual(model.send_message("hi"), "")
            tg.view_messages.assert_called_once_with(7, [30])
            tg.send_message.assert_called_once_with(7, "hi", mentions=None)


class ReadChatTest(unittest.TestCase):
    def read(self, command: str, reactions: int = 0) -> tuple[MagicMock, MagicMock]:
        model, tg = MagicMock(), MagicMock()
        model.current_chat = 0
        model.chats.chats = [{"id": 7, "unread_reaction_count": reactions}]
        ctrl = make_controller(model=model, tg=tg)
        with patch.object(Controller, "go_offline") as go_offline:
            getattr(ctrl, command)()
        go_offline.assert_called_once_with()
        return model, tg

    def test_read_chat_reads_msgs_and_reactions(self) -> None:
        model, tg = self.read("read_chat", reactions=2)
        model.view_all_msgs.assert_called_once_with()
        tg.read_all_chat_reactions.assert_called_once_with(7)

    def test_read_chat_without_reactions(self) -> None:
        model, tg = self.read("read_chat")
        model.view_all_msgs.assert_called_once_with()
        tg.read_all_chat_reactions.assert_not_called()

    def test_reading_from_the_chat_list_goes_offline_too(self) -> None:
        model, _ = self.read("read_msgs")
        model.view_all_msgs.assert_called_once_with()

    def test_read_chat_is_a_palette_command(self) -> None:
        self.assertIn("read_chat", controllers.unbound_msg_commands)

    def test_msg_keys_can_put_it_on_a(self) -> None:
        with (
            mock.patch.dict(controllers.msg_handler, clear=False),
            mock.patch.dict(controllers.unbound_msg_commands, clear=False),
        ):
            before = controllers.msg_handler["a"].__name__
            controllers.bind_msg_keys({"a": "read_chat"})
            self.assertEqual(controllers.msg_handler["a"].__name__, "read_chat")
            self.assertIn(before, controllers.unbound_msg_commands)


class StayOfflineTest(unittest.TestCase):
    def test_nothing_by_default(self) -> None:
        tg = MagicMock()
        ctrl = make_controller(tg=tg)
        with (
            patch.object(config, "STAY_OFFLINE", False),
            patch.object(controllers, "Timer") as timer,
        ):
            ctrl.go_offline()
        timer.assert_not_called()
        tg.set_online.assert_not_called()

    def test_goes_online_then_offline_after_a_delay(self) -> None:
        tg = MagicMock()
        ctrl = make_controller(tg=tg)
        with (
            patch.object(config, "STAY_OFFLINE", True),
            patch.object(controllers, "Timer") as timer,
            patch.object(controllers.time, "sleep") as sleep,
        ):
            ctrl.go_offline()
            delay, run = timer.call_args.args
            self.assertEqual(delay, controllers.OFFLINE_DELAY)
            self.assertTrue(timer.return_value.daemon)
            timer.return_value.start.assert_called_once_with()
            tg.set_online.assert_not_called()
            run()
        self.assertEqual(
            tg.set_online.call_args_list, [mock.call(True), mock.call(False)]
        )
        sleep.assert_called_once_with(controllers.ONLINE_SECONDS)

    def test_sent_msg_goes_offline(self) -> None:
        controller = MagicMock()
        msg = {"id": 5, "chat_id": 7}
        update_message_send_succeeded(controller, {"message": msg, "old_message_id": 4})
        controller.go_offline.assert_called_once_with()

    def test_online_option_request(self) -> None:
        tg = Tdlib.__new__(Tdlib)
        with patch.object(Tdlib, "_send_data") as send:
            tg.set_online(False)
        self.assertEqual(
            send.call_args.args[0],
            {
                "@type": "setOption",
                "name": "online",
                "value": {"@type": "optionValueBoolean", "value": False},
            },
        )


if __name__ == "__main__":
    unittest.main()
