import curses
import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tg import config, utils, views
from tg.colors import bold
from tg.models import ChatModel
from tg.update_handlers import update_connection_state
from tg.views import StatusView


class Win:
    def __init__(self) -> None:
        self.keys: list[str] = ["\n"]
        self.drawn: list[tuple[Any, ...]] = []

    def get_wch(self, *_: int) -> str:
        return self.keys.pop(0)

    def addstr(self, *args: Any) -> None:
        self.drawn.append(args)

    def erase(self) -> None:
        pass

    def move(self, *_: int) -> None:
        pass

    def refresh(self) -> None:
        pass

    def clear(self) -> None:
        pass


class PromptTest(unittest.TestCase):
    def typed_with(self, prompt: str | None = None) -> str:
        view = MagicMock()
        view.status.get_input.return_value = "hi"
        ctrl = make_controller(view=view)
        with patch.object(config, "PROMPT", "> "):
            if prompt is None:
                ctrl.type_msg(7)
            else:
                ctrl.type_msg(7, prompt)
        return view.status.get_input.call_args.args[0]

    def test_configured_prompt(self) -> None:
        self.assertEqual(self.typed_with(), "> ")

    def test_given_prompt_wins(self) -> None:
        self.assertEqual(self.typed_with("» "), "» ")

    def drawn(self, color: int | None) -> list[tuple[Any, ...]]:
        status = StatusView.__new__(StatusView)
        status.w = 40
        status.on_close = lambda: None
        win = Win()
        status.win = win  # ty: ignore[invalid-assignment]
        status.keys = win  # ty: ignore[invalid-assignment]
        with (
            patch.object(curses, "curs_set"),
            patch.object(curses, "cbreak"),
            patch.object(curses, "noecho"),
            patch.object(utils, "mouse"),
            patch.object(views, "paste_mode"),
            patch.object(config, "PROMPT_COLOR", color),
            patch("tg.views.get_color", lambda fg, bg: fg << 8),
        ):
            status.get_input("> ")
        return win.drawn

    def test_prompt_is_not_colored_by_default(self) -> None:
        self.assertEqual(self.drawn(None), [(0, 0, "> ")])

    def test_prompt_color(self) -> None:
        self.assertEqual(self.drawn(3), [(0, 0, "> "), (0, 0, "> ", 3 << 8 | bold)])


class ChatsTitleTest(unittest.TestCase):
    def test_model_starts_with_the_configured_title(self) -> None:
        with patch.object(config, "CHATS_TITLE", ""):
            self.assertEqual(ChatModel(MagicMock()).title, "")

    def test_ready_connection_shows_the_configured_title(self) -> None:
        controller = MagicMock()
        with patch.object(config, "CHATS_TITLE", "All"):
            for state, title in (
                ("connectionStateConnecting", "Connecting..."),
                ("connectionStateReady", "All"),
            ):
                update_connection_state(controller, {"state": {"@type": state}})
                self.assertEqual(controller.model.chats.title, title)

    def header(self, title: str, unread: int) -> str:
        mocks = MagicMock()
        mocks.view.chats.page_size.return_value = 9
        mocks.view.chats.w = 40
        mocks.model.current_chat = 0
        mocks.model.chats.title = title
        mocks.tg.unread_chat_count = unread
        ctrl = make_controller(model=mocks.model, view=mocks.view, tg=mocks.tg)
        ctrl._render_chats()
        return mocks.view.chats.draw.call_args.args[2]

    def test_empty_title_stays_empty_with_unread_chats(self) -> None:
        self.assertEqual(self.header("", 3), "")
        self.assertEqual(self.header("Chats", 3), "Chats (3 unread)")
        self.assertEqual(self.header("Connecting...", 3), "Connecting... (3 unread)")


if __name__ == "__main__":
    unittest.main()
