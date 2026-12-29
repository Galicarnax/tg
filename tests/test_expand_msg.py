import unittest
from collections import defaultdict
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller, row_text, text_msg
from tg import config, controllers
from tg.controllers import Controller, msg_handler
from tg.images import Images
from tg.msg import MsgProxy
from tg.views import MsgView

CHAT = 7
KEY = (CHAT, 5)
LONG = "\n".join(f"line {i}" for i in range(1, 9))


def long_msg(msg_id: int = 5, body: str = LONG) -> dict[str, Any]:
    return text_msg(body, id=msg_id, chat_id=CHAT, sender_id={"user_id": 2})


def photo_content(caption: str) -> dict[str, Any]:
    content: dict[str, Any] = {"@type": "messagePhoto", "photo": {"sizes": []}}
    if caption:
        content["caption"] = {"text": caption, "entities": []}
    return content


def make_view(height: int = 20) -> MsgView:
    view = MsgView.__new__(MsgView)
    view.images = Images(MagicMock())
    view.h, view.w = height, 60
    model = MagicMock()
    model.users.get_user_label.return_value = "Alice"
    model.is_me.return_value = False
    model.chats.chats = [{"id": CHAT, "last_read_outbox_message_id": 0}]
    model.current_chat = 0
    model.selected = defaultdict(list)
    model.msgs.reply_message.return_value = None
    model.playing = None
    view.model = model
    view.read_mark = (CHAT, 100)
    return view


class ExpandCase(unittest.TestCase):
    header = False

    def setUp(self) -> None:
        for name, value in (
            ("MSG_HEADER", self.header),
            ("MSG_MAX_LINES", 4),
            ("AUTO_EXPAND_SELECTED_MSG", True),
        ):
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.view = make_view()

    def rows(self, selected: bool, message: dict[str, Any] | None = None) -> list[str]:
        proxy = MsgProxy(message or long_msg())
        if self.header:
            rows = self.view._header_rows(proxy, selected)[0]
        else:
            rows = self.view._msg_rows(proxy, selected)[0]
        return [row_text(row) for row in rows]

    def shown(self, selected: bool) -> tuple[int, bool]:
        """How many lines of the text are there and whether some are left out"""
        rows = self.rows(selected)
        return sum("line " in row for row in rows), any("… +" in row for row in rows)


class ViewTest(ExpandCase):
    def test_selected_msg_is_shown_in_full_by_default(self) -> None:
        self.assertEqual(self.shown(selected=True), (8, False))
        self.assertEqual(self.view.cut_msgs, frozenset())

    def test_other_msgs_are_collapsed_and_known_as_cut(self) -> None:
        self.assertEqual(self.shown(selected=False), (3, True))
        self.assertEqual(self.view.cut_msgs, {KEY})
        self.assertEqual(self.view.tall_msgs, frozenset())

    def test_selected_msg_stays_collapsed_when_turned_off(self) -> None:
        with patch.object(config, "AUTO_EXPAND_SELECTED_MSG", False):
            self.assertEqual(self.shown(selected=True), (3, True))
        self.assertEqual(self.view.cut_msgs, {KEY})

    def test_selected_msg_is_shown_in_full_on_request(self) -> None:
        self.view.expanded = KEY
        with patch.object(config, "AUTO_EXPAND_SELECTED_MSG", False):
            self.assertEqual(self.shown(selected=True), (8, False))
            # only while it is selected, and only that msg
            self.assertEqual(self.shown(selected=False), (3, True))
            other = self.rows(True, long_msg(msg_id=6))
        self.assertTrue(any("… +" in row for row in other))

    def test_all_msgs_are_shown_in_full_on_request(self) -> None:
        self.view.expand_all = True
        with patch.object(config, "AUTO_EXPAND_SELECTED_MSG", False):
            self.assertEqual(self.shown(selected=False), (8, False))
            self.assertEqual(self.shown(selected=True), (8, False))
        self.assertEqual(self.view.cut_msgs, frozenset())

    def test_msg_longer_than_the_pane_is_cut_even_in_full(self) -> None:
        self.view = make_view(height=8)
        rows = self.rows(selected=True)
        self.assertTrue(any("… +" in row for row in rows))
        self.assertEqual(self.view.cut_msgs, {KEY})
        self.assertEqual(self.view.tall_msgs, {KEY})

    def test_collapsed_msg_longer_than_the_pane_is_known_as_tall(self) -> None:
        self.view = make_view(height=8)
        with patch.object(config, "AUTO_EXPAND_SELECTED_MSG", False):
            self.rows(selected=True)
        self.assertEqual(self.view.tall_msgs, {KEY})

    def test_short_msg_is_not_cut(self) -> None:
        with patch.object(config, "AUTO_EXPAND_SELECTED_MSG", False):
            rows = self.rows(True, long_msg(body="hi"))
        self.assertFalse(any("… +" in row for row in rows))
        self.assertEqual(self.view.cut_msgs, frozenset())


class HeaderViewTest(ViewTest):
    header = True


class DrawTest(unittest.TestCase):
    def draw(self, view: MsgView, current: int) -> None:
        view.win = MagicMock()
        view._refresh = MagicMock()
        msgs = [(0, long_msg(5)), (1, long_msg(6))]
        chat = {"id": CHAT, "last_read_inbox_message_id": 0, "unread_count": 0}
        with (
            patch.object(MsgView, "_place_msgs", return_value=[]),
            patch.object(MsgView, "_msg_title", return_value="title"),
            patch("tg.views.get_color", lambda fg, bg: 0),
        ):
            view.draw(current, msgs, chat)

    def test_msg_stays_in_full_while_it_is_selected(self) -> None:
        view = make_view()
        view.expanded = KEY
        self.draw(view, 0)
        self.assertEqual(view.expanded, KEY)

    def test_msg_collapses_when_another_one_is_selected(self) -> None:
        view = make_view()
        view.expanded = KEY
        self.draw(view, 1)
        self.assertIsNone(view.expanded)

    def test_cut_msgs_are_those_of_the_last_draw(self) -> None:
        view = make_view()
        view.cut_msgs = view.tall_msgs = frozenset({(CHAT, 99)})
        self.draw(view, 0)
        self.assertEqual(view.cut_msgs, frozenset())
        self.assertEqual(view.tall_msgs, frozenset())


class KeysTest(unittest.TestCase):
    def setUp(self) -> None:
        self.msgs = SimpleNamespace(
            cut_msgs=frozenset({KEY}),
            tall_msgs=frozenset(),
            expanded=None,
            expand_all=False,
        )
        self.model = MagicMock()
        self.model.current_msg = long_msg()
        self.view = MagicMock()
        self.view.msgs = self.msgs
        self.ctrl = make_controller(model=self.model, view=self.view)
        self.suspended = MagicMock()
        patches = [
            patch.object(controllers, "suspend", return_value=self.suspended),
            patch.object(Controller, "render_msgs"),
            patch.object(Controller, "_open_msg"),
        ]
        _, self.render, self.open = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)

    def press(self, key: str, expand: bool, open_text: bool = False) -> str | None:
        with (
            patch.object(config, "AUTO_EXPAND_SELECTED_MSG", expand),
            patch.object(config, "OPEN_TEXT_MSGS", open_text),
            patch.object(config, "VIEW_TEXT_CMD", "less"),
        ):
            return msg_handler[key](self.ctrl, 1)

    def test_h_collapses_a_msg_shown_in_full_on_request(self) -> None:
        self.msgs.expanded = KEY
        self.assertIsNone(self.press("h", expand=False))
        self.assertIsNone(self.msgs.expanded)
        self.render.assert_called_once()
        self.assertEqual(self.press("h", expand=False), "BACK")

    def test_left_does_the_same_as_h(self) -> None:
        self.msgs.expanded = KEY
        self.assertIsNone(self.press("<Left>", expand=False))
        self.assertEqual(self.press("<Left>", expand=False), "BACK")

    def test_h_goes_back_when_no_msg_is_shown_in_full_on_request(self) -> None:
        self.assertEqual(self.press("h", expand=False), "BACK")
        self.msgs.expand_all = True
        self.assertEqual(self.press("h", expand=False), "BACK")
        self.assertEqual(self.press("h", expand=True), "BACK")
        self.render.assert_not_called()

    def test_capital_l_shows_all_msgs_in_full_and_capital_h_collapses(self) -> None:
        for auto in (False, True):
            self.press("L", expand=auto)
            self.assertTrue(self.msgs.expand_all)
            self.msgs.expanded = KEY
            self.press("H", expand=auto)
            self.assertFalse(self.msgs.expand_all)
            self.assertIsNone(self.msgs.expanded)
        self.assertEqual(self.render.call_count, 4)

    def paged(self) -> list[Any]:
        return self.suspended.__enter__.return_value.run_with_input.call_args_list

    def test_l_shows_a_collapsed_msg_in_full(self) -> None:
        self.press("l", expand=False)
        self.assertEqual(self.msgs.expanded, KEY)
        self.render.assert_called_once()
        self.open.assert_not_called()
        self.assertEqual(self.paged(), [])

    def test_l_opens_a_msg_that_is_already_in_full(self) -> None:
        self.msgs.expanded = KEY
        self.press("l", expand=False)
        self.render.assert_not_called()
        self.assertEqual(len(self.paged()), 1)

    def test_l_shows_a_msg_too_tall_for_the_pane_in_the_pager(self) -> None:
        self.msgs.tall_msgs = frozenset({KEY})
        self.press("l", expand=False)
        self.assertIsNone(self.msgs.expanded)
        self.render.assert_not_called()
        self.assertEqual(self.paged()[0].args, ("less", LONG))
        self.open.assert_not_called()

    def test_l_shows_a_tall_caption_in_the_pager_and_enter_opens_the_file(self) -> None:
        self.msgs.tall_msgs = frozenset({KEY})
        self.model.current_msg = {**long_msg(), "content": photo_content(LONG)}
        self.press("l", expand=False)
        self.assertEqual(self.paged()[0].args, ("less", LONG))
        self.open.assert_not_called()
        self.press("^J", expand=False)
        self.assertEqual(len(self.paged()), 1)
        self.open.assert_called_once()

    def test_l_expands_a_caption_that_fits_the_pane(self) -> None:
        self.model.current_msg = {**long_msg(), "content": photo_content(LONG)}
        self.press("l", expand=False)
        self.assertEqual(self.msgs.expanded, KEY)
        self.assertEqual(self.paged(), [])
        self.open.assert_not_called()

    def test_l_opens_a_tall_msg_that_has_no_text(self) -> None:
        self.msgs.tall_msgs = frozenset({KEY})
        self.model.current_msg = {**long_msg(), "content": photo_content("")}
        self.press("l", expand=False)
        self.assertEqual(self.paged(), [])
        self.open.assert_called_once()

    def test_l_keeps_opening_tall_msgs_when_selected_msgs_expand(self) -> None:
        self.msgs.tall_msgs = frozenset({KEY})
        self.model.current_msg = {**long_msg(), "content": photo_content(LONG)}
        self.press("l", expand=True)
        self.assertEqual(self.paged(), [])
        self.open.assert_called_once()

    def test_l_opens_a_msg_that_is_not_cut(self) -> None:
        self.msgs.cut_msgs = frozenset()
        self.press("l", expand=False)
        self.assertIsNone(self.msgs.expanded)
        self.open.assert_called_once()

    def test_l_opens_when_selected_msgs_expand_by_themselves(self) -> None:
        self.press("l", expand=True, open_text=True)
        self.assertIsNone(self.msgs.expanded)
        self.render.assert_not_called()
        self.open.assert_called_once()

    def test_enter_shows_a_cut_text_msg_in_the_pager(self) -> None:
        self.press("^J", expand=False)
        self.assertIsNone(self.msgs.expanded)
        self.assertEqual(self.paged()[0].args, ("less", LONG))
        self.open.assert_not_called()

    def test_enter_on_a_msg_longer_than_the_pane_is_the_same(self) -> None:
        self.press("^J", expand=True)
        self.assertEqual(self.paged()[0].args, ("less", LONG))

    def test_enter_keeps_the_mailcap_handler_when_text_msgs_open(self) -> None:
        self.press("^J", expand=False, open_text=True)
        self.assertEqual(self.paged(), [])
        self.open.assert_called_once()

    def test_enter_leaves_a_text_msg_in_full_alone(self) -> None:
        self.msgs.cut_msgs = frozenset()
        self.press("^J", expand=False)
        self.assertEqual(self.paged(), [])
        self.open.assert_called_once()

    def test_enter_opens_the_file_of_a_msg_with_a_cut_caption(self) -> None:
        self.model.current_msg = {**long_msg(), "content": photo_content(LONG)}
        self.press("^J", expand=False)
        self.assertEqual(self.paged(), [])
        self.open.assert_called_once()


if __name__ == "__main__":
    unittest.main()
