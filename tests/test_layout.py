import subprocess
import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tg import config, controllers, layout
from tg.layout import Keyboard

SET = "setxkb {new_layout}"


class LayoutTest(unittest.TestCase):
    def setUp(self) -> None:
        self.current = "us"
        self.calls: list[Any] = []
        for name, value in (
            ("DEFAULT_LAYOUT", "us"),
            ("CMD_GET_LAYOUT", "getxkb"),
            ("CMD_SET_LAYOUT", SET),
        ):
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(subprocess, "run", side_effect=self.fake_run)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_run(self, args: Any, **kwargs: Any) -> MagicMock:
        self.calls.append(args)
        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = f"{self.current}\n"
        if args != "getxkb":
            self.current = args.split()[-1] if isinstance(args, str) else args[-1]
        return proc

    def type_in(self, keyboard: Keyboard, layout_after: str | None = None) -> None:
        with keyboard.typing():
            if layout_after:
                self.current = layout_after

    def test_default_layout_is_left_alone(self) -> None:
        self.type_in(Keyboard())
        self.assertEqual(self.calls, ["getxkb"])
        self.assertEqual(self.current, "us")

    def test_default_comes_back_after_typing(self) -> None:
        keyboard = Keyboard()
        self.type_in(keyboard, "ru")
        self.assertEqual(self.calls, ["getxkb", "setxkb us"])
        self.assertEqual(keyboard.layout, "ru")

    def test_next_typing_starts_in_the_last_typing_layout(self) -> None:
        keyboard = Keyboard()
        self.type_in(keyboard, "ru")
        self.calls.clear()
        with keyboard.typing():
            self.assertEqual(self.current, "ru")
        self.assertEqual(self.calls, ["setxkb ru", "getxkb", "setxkb us"])
        self.assertEqual(self.current, "us")

    def test_switching_back_while_typing_is_remembered(self) -> None:
        keyboard = Keyboard()
        self.type_in(keyboard, "ru")
        self.type_in(keyboard, "us")
        self.calls.clear()
        self.type_in(keyboard)
        self.assertEqual(self.calls, ["getxkb"])

    def test_nested_typing_switches_once(self) -> None:
        keyboard = Keyboard()
        with keyboard.typing():
            self.type_in(keyboard, "ru")
            self.assertEqual(self.calls, [])
        self.assertEqual(self.calls, ["getxkb", "setxkb us"])

    def test_off_unless_all_three_are_set(self) -> None:
        for name in ("DEFAULT_LAYOUT", "CMD_GET_LAYOUT", "CMD_SET_LAYOUT"):
            with patch.object(config, name, None):
                self.type_in(Keyboard(), "ru")
        self.assertEqual(self.calls, [])

    def test_set_command_as_a_list_runs_without_a_shell(self) -> None:
        with patch.object(config, "CMD_SET_LAYOUT", ["setxkb", "{new_layout}"]):
            self.type_in(Keyboard(), "ru")
        self.assertEqual(self.calls, ["getxkb", ["setxkb", "us"]])

    def test_layout_is_quoted_for_the_shell(self) -> None:
        with patch.object(config, "DEFAULT_LAYOUT", "us; rm -rf x"):
            layout.set_layout("us; rm -rf x")
        self.assertEqual(self.calls, ["setxkb 'us; rm -rf x'"])

    def test_number_as_the_default_layout(self) -> None:
        self.current = "0"
        with patch.object(config, "DEFAULT_LAYOUT", 0):
            self.type_in(Keyboard(), "1")
        self.assertEqual(self.calls, ["getxkb", "setxkb 0"])


class FailingCommandsTest(unittest.TestCase):
    def setUp(self) -> None:
        for name, value in (
            ("DEFAULT_LAYOUT", "us"),
            ("CMD_GET_LAYOUT", "getxkb"),
            ("CMD_SET_LAYOUT", SET),
        ):
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_failed_get_changes_nothing(self) -> None:
        keyboard = Keyboard()
        proc = MagicMock()
        proc.returncode = 1
        with (
            patch.object(subprocess, "run", return_value=proc) as run,
            self.assertLogs("tg.layout", "WARNING"),
            keyboard.typing(),
        ):
            pass
        run.assert_called_once()
        self.assertIsNone(keyboard.layout)

    def test_missing_or_slow_command_does_not_raise(self) -> None:
        for error in (OSError("no such file"), subprocess.TimeoutExpired("x", 2)):
            with (
                patch.object(subprocess, "run", side_effect=error),
                self.assertLogs("tg.layout", "ERROR"),
            ):
                self.assertIsNone(layout.get_layout())
                layout.set_layout("us")

    def test_typing_error_still_restores_the_default(self) -> None:
        keyboard = Keyboard()
        with (
            patch.object(layout, "get_layout", return_value="ru"),
            patch.object(layout, "set_layout") as set_layout,
            self.assertRaises(ValueError),
            keyboard.typing(),
        ):
            raise ValueError
        set_layout.assert_called_once_with("us")


class TypingPlacesTest(unittest.TestCase):
    def test_typing_a_msg_uses_the_typing_layout(self) -> None:
        view = MagicMock()
        inside: list[int] = []
        keyboard = Keyboard()
        view.status.get_input.side_effect = lambda *_: inside.append(keyboard.depth)
        ctrl = make_controller(view=view)
        with patch.object(controllers, "keyboard", keyboard):
            ctrl.type_msg(7)
        self.assertEqual(inside, [1])
        self.assertEqual(keyboard.depth, 0)

    def test_append_mode_keeps_the_layout_between_msgs(self) -> None:
        model = MagicMock()
        model.chats.id_by_index.return_value = 7
        model.send_message.return_value = ""
        keyboard = Keyboard()
        depths: list[int] = []
        texts = ["one", "two", None]

        def type_msg(*_: Any) -> str | None:
            depths.append(keyboard.depth)
            return texts.pop(0)

        ctrl = make_controller(model=model)
        with (
            patch.object(controllers, "keyboard", keyboard),
            patch.object(controllers.Controller, "can_send_msg", return_value=True),
            patch.object(controllers.Controller, "type_msg", side_effect=type_msg),
        ):
            ctrl.append_msgs()
        self.assertEqual(depths, [1, 1, 1])
        self.assertEqual(model.send_message.call_count, 2)


if __name__ == "__main__":
    unittest.main()
