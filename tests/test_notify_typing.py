import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tg import config, controllers
from tg.tdlib import ChatAction


class LongMsgTypingTest(unittest.TestCase):
    def actions(self, notify: bool, text: str) -> list[ChatAction]:
        model, tg = MagicMock(), MagicMock()
        model.chats.id_by_index.return_value = 7
        ctrl = make_controller(model=model, tg=tg)

        def write(cmd: str) -> None:
            path = cmd.split()[-1]
            with open(path, "w") as f:
                f.write(text)

        suspended = MagicMock()
        suspended.__enter__.return_value.call.side_effect = write
        with (
            patch.object(config, "NOTIFY_TYPING", notify),
            patch.object(config, "LONG_MSG_CMD", "edit {file_path}"),
            patch.object(controllers.Controller, "can_send_msg", return_value=True),
            patch.object(controllers, "suspend", return_value=suspended),
        ):
            ctrl.write_long_msg()
        calls: list[Any] = tg.send_chat_action.call_args_list
        return [c.args[1] for c in calls]

    def test_typing_shown_while_the_editor_is_open(self) -> None:
        self.assertEqual(self.actions(True, "hi"), [ChatAction.chatActionTyping])
        self.assertEqual(
            self.actions(True, ""),
            [ChatAction.chatActionTyping, ChatAction.chatActionCancel],
        )

    def test_no_actions_when_turned_off(self) -> None:
        self.assertEqual(self.actions(False, "hi"), [])
        self.assertEqual(self.actions(False, ""), [])


if __name__ == "__main__":
    unittest.main()
