import curses
import unittest
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tg import config
from tg.controllers import Controller
from tg.models import Model
from tg.views import ChatView, MsgView


class ChatsSizeTest(unittest.TestCase):
    def test_half_the_screen_by_default(self) -> None:
        with patch.object(config, "MSGS_IN_CHAT_LIST", True):
            self.assertEqual(Controller.chats_chat_size(), 0.5)

    def test_whole_screen_without_msgs(self) -> None:
        with patch.object(config, "MSGS_IN_CHAT_LIST", False):
            self.assertEqual(Controller.chats_chat_size(), 1)

    def test_back_from_msgs_restores_the_chat_list_size(self) -> None:
        model = MagicMock()
        model.chats.chats = []
        model.current_chat = 0
        ctrl = make_controller(model=model)
        with (
            patch.object(config, "MSGS_IN_CHAT_LIST", False),
            patch.object(Controller, "handle", return_value="BACK"),
        ):
            ctrl.handle_msgs()
        self.assertEqual(ctrl.chat_size, 1)


class HiddenMsgsTest(unittest.TestCase):
    def test_hidden_pane_loads_no_msgs_and_hides_the_chat(self) -> None:
        model, view = MagicMock(), MagicMock()
        view.msgs.w = 0
        make_controller(model=model, view=view)._render_msgs()
        model.hide_chat.assert_called_once_with()
        model.fetch_msgs.assert_not_called()
        view.msgs.draw.assert_not_called()

    def test_shown_pane_draws_msgs(self) -> None:
        model, view = MagicMock(), MagicMock()
        view.msgs.w = 40
        view.msgs.h = 20
        model.get_current_chat_msg_idx.return_value = 0
        model.pinned_msg.return_value = None
        make_controller(model=model, view=view)._render_msgs()
        model.hide_chat.assert_not_called()
        view.msgs.draw.assert_called_once()

    def test_hidden_pane_is_not_resized(self) -> None:
        view = MsgView.__new__(MsgView)
        view.win = MagicMock()
        view.resize(24, 80, 0)
        view.win.resize.assert_not_called()
        view.win.mvwin.assert_not_called()
        self.assertEqual(view.w, 0)

    def test_full_width_chat_list_has_no_divider(self) -> None:
        view = ChatView.__new__(ChatView)
        view.win = MagicMock()
        view._refresh = MagicMock()
        with (
            patch("tg.views.get_color", return_value=0),
            patch.object(curses, "ACS_VLINE", 0, create=True),
        ):
            view.resize(24, 80, 80)
            self.assertTrue(view.full)
            view.draw(0, [], "Chats")
            view.win.vline.assert_not_called()
            view.resize(24, 80, 40)
            view.draw(0, [], "Chats")
            view.win.vline.assert_called_once()


class HideChatTest(unittest.TestCase):
    def test_hiding_closes_the_open_chat(self) -> None:
        tg = MagicMock()
        model = Model(tg)
        model.shown_chat = 5
        model.open_chat(5)
        model.hide_chat()
        tg.close_chat.assert_called_once_with(5)
        self.assertIsNone(model.opened)
        self.assertIsNone(model.shown_chat)

    def test_hiding_twice_closes_once(self) -> None:
        tg = MagicMock()
        model = Model(tg)
        model.shown_chat = 5
        model.open_chat(5)
        model.hide_chat()
        model.hide_chat()
        tg.close_chat.assert_called_once_with(5)
        self.assertEqual(model.hidden_chat, 5)

    def test_chat_hidden_before_the_delay_is_not_opened(self) -> None:
        tg = MagicMock()
        model = Model(tg)
        model.shown_chat = 5
        model.hide_chat()
        model.open_chat(5)
        tg.open_chat.assert_not_called()

    def test_showing_the_hidden_chat_again_reopens_it(self) -> None:
        tg = MagicMock()
        model = Model(tg)
        model.chats.chats = [{"id": 5}]
        model.msgs.replace(5, [{"id": 1, "chat_id": 5}], 1)
        model.history_end.add(5)
        model.shown_chat = 5
        model.hide_chat()
        with (
            patch.object(model, "show_chat") as show,
            patch.object(model, "trim_msgs") as trim,
        ):
            model.fetch_msgs()
        show.assert_called_once_with(5)
        trim.assert_not_called()
        self.assertEqual(model.shown_chat, 5)
        self.assertIsNone(model.hidden_chat)

    def test_showing_another_chat_tidies_the_hidden_one(self) -> None:
        tg = MagicMock()
        model = Model(tg)
        model.chats.chats = [{"id": 7}]
        model.msgs.replace(7, [{"id": 1, "chat_id": 7}], 1)
        model.history_end.add(7)
        model.shown_chat = 5
        model.hide_chat()
        with (
            patch.object(model, "show_chat") as show,
            patch.object(model, "trim_msgs") as trim,
        ):
            model.fetch_msgs()
        show.assert_called_once_with(7)
        trim.assert_called_once_with(5)


if __name__ == "__main__":
    unittest.main()
