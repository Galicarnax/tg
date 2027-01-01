import unittest
from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tg import controllers
from tg.controllers import Controller
from tg.models import Model, closest_msg
from tg.tdlib import Tdlib
from tg.utils import day_label, parse_day

TODAY = date(2027, 1, 1)
DAY = date(2026, 12, 24)
START = 1000
END = 2000


def sent(msg_id: int, when: int) -> dict[str, Any]:
    return {"id": msg_id, "date": when}


def stamp(day: date) -> int:
    return int(datetime.combine(day, datetime.min.time()).timestamp())


class RequestTest(unittest.TestCase):
    def test_asks_for_the_last_msg_till_a_time(self) -> None:
        tg = Tdlib.__new__(Tdlib)
        with patch.object(Tdlib, "_send_data") as send:
            tg.get_chat_message_by_date(7, 999)
        send.assert_called_once_with(
            {"@type": "getChatMessageByDate", "chat_id": 7, "date": 999}
        )


class ParseDayTest(unittest.TestCase):
    def day(self, text: str) -> date | None:
        return parse_day(text, TODAY)

    def test_full_dates(self) -> None:
        self.assertEqual(self.day("2026-12-24"), DAY)
        self.assertEqual(self.day("2026-2-3"), date(2026, 2, 3))
        self.assertEqual(self.day("24.12.2026"), DAY)
        self.assertEqual(self.day("24.12.26"), DAY)
        self.assertEqual(self.day(" 3.2.2026 "), date(2026, 2, 3))
        self.assertEqual(self.day("2030-01-01"), date(2030, 1, 1))

    def test_day_and_month_is_the_last_such_day(self) -> None:
        self.assertEqual(self.day("24.12"), DAY)
        self.assertEqual(self.day("1.1"), TODAY)
        self.assertEqual(self.day("2.1"), date(2026, 1, 2))
        self.assertEqual(self.day("29.02"), date(2024, 2, 29))

    def test_how_long_ago(self) -> None:
        self.assertEqual(self.day("0d"), TODAY)
        self.assertEqual(self.day("7d"), date(2026, 12, 25))
        self.assertEqual(self.day("363d"), date(2026, 1, 3))
        self.assertEqual(self.day("10w"), TODAY - timedelta(days=70))
        self.assertEqual(self.day("3M"), date(2026, 10, 1))
        self.assertEqual(self.day("1y"), date(2026, 1, 1))
        self.assertEqual(self.day("13M"), date(2025, 12, 1))

    def test_months_ago_stay_within_the_month(self) -> None:
        self.assertEqual(parse_day("1M", date(2026, 3, 31)), date(2026, 2, 28))
        self.assertEqual(parse_day("1y", date(2024, 2, 29)), date(2023, 2, 28))
        self.assertEqual(parse_day("2M", date(2026, 1, 15)), date(2025, 11, 15))

    def test_what_is_not_a_date(self) -> None:
        wrong = (
            "",
            "7",
            "-7",
            "-7d",
            "7m",
            "7h",
            "d",
            "7 d",
            "32.1",
            "1.13",
            "30.02",
            "2026-13-01",
            "2026-02-30",
            "24.12.126",
            "1.1.1900",
            "99999y",
            "9999999999d",
            "tomorrow",
        )
        for text in wrong:
            with self.subTest(text=text):
                self.assertIsNone(self.day(text))


class DayLabelTest(unittest.TestCase):
    def test_day_without_a_leading_zero(self) -> None:
        self.assertEqual(day_label(date(2026, 2, 3)), "3 Feb 2026")


class ClosestMsgTest(unittest.TestCase):
    def test_first_msg_of_the_day(self) -> None:
        msgs = [sent(5, 2500), sent(4, 1500), sent(3, 1100), sent(2, 900)]
        self.assertEqual(closest_msg(msgs, START, END)["id"], 3)

    def test_first_msg_at_the_very_start(self) -> None:
        msgs = [sent(3, 1000), sent(2, 999)]
        self.assertEqual(closest_msg(msgs, START, END)["id"], 3)

    def test_empty_day_takes_the_nearer_side(self) -> None:
        later = [sent(3, 2100), sent(2, 500)]
        self.assertEqual(closest_msg(later, START, END)["id"], 3)
        earlier = [sent(3, 2900), sent(2, 900)]
        self.assertEqual(closest_msg(earlier, START, END)["id"], 2)
        same = [sent(3, 2100), sent(2, 900)]
        self.assertEqual(closest_msg(same, START, END)["id"], 2)

    def test_only_one_side(self) -> None:
        self.assertEqual(
            closest_msg([sent(3, 5000), sent(2, 4000)], START, END)["id"], 2
        )
        self.assertEqual(closest_msg([sent(3, 500), sent(2, 400)], START, END)["id"], 3)


class ModelTest(unittest.TestCase):
    def setUp(self) -> None:
        self.model = Model.__new__(Model)
        self.tg = MagicMock()
        self.model.tg = self.tg
        self.msgs = MagicMock()
        self.model.msgs = self.msgs
        self.msgs.jump_to_msg_by_id.return_value = False
        self.result = self.tg.get_chat_message_by_date.return_value
        self.result.error = False
        self.result.update = sent(2, 900)
        self.window = [sent(4, 1500), sent(3, 1100), sent(2, 900)]

    def jump(
        self, window: list[dict[str, Any]] | None, shown: bool = True
    ) -> tuple[dict[str, Any] | None, MagicMock, MagicMock]:
        with (
            patch.object(Model, "_load_window", return_value=window) as load,
            patch.object(Model, "_show_window", return_value=shown) as show,
        ):
            return self.model.jump_to_date(7, START, END), load, show

    def test_loads_msgs_around_the_last_one_before_the_day(self) -> None:
        msg, load, show = self.jump(self.window)
        self.tg.get_chat_message_by_date.assert_called_once_with(7, START - 1)
        load.assert_called_once_with(7, 2)
        show.assert_called_once_with(7, self.window, 3)
        self.assertEqual(msg, sent(3, 1100))

    def test_loaded_msg_is_selected_in_place(self) -> None:
        self.msgs.jump_to_msg_by_id.return_value = True
        msg, _, show = self.jump(self.window)
        self.msgs.jump_to_msg_by_id.assert_called_once_with(7, 3)
        show.assert_not_called()
        self.assertEqual(msg, sent(3, 1100))

    def test_day_before_the_chat_goes_to_the_oldest_msg(self) -> None:
        self.result.error = True
        self.result.error_info = {"code": 404, "message": "Not Found"}
        window = [sent(4, 5000), sent(3, 4000)]
        msg, load, show = self.jump(window)
        load.assert_called_once_with(7, 1)
        show.assert_called_once_with(7, window, 3)
        self.assertEqual(msg, sent(3, 4000))

    def test_day_after_the_chat_goes_to_the_newest_msg(self) -> None:
        window = [sent(2, 900), sent(1, 800)]
        msg, _, show = self.jump(window)
        show.assert_called_once_with(7, window, 2)
        self.assertEqual(msg, sent(2, 900))

    def test_other_errors_and_timeouts_load_nothing(self) -> None:
        self.result.error = True
        self.result.error_info = {"code": 400, "message": "Chat not found"}
        msg, load, _ = self.jump(self.window)
        self.assertIsNone(msg)
        load.assert_not_called()
        self.result.error = False
        self.result.wait.side_effect = TimeoutError
        msg, load, _ = self.jump(self.window)
        self.assertIsNone(msg)
        load.assert_not_called()

    def test_answer_without_a_msg_loads_nothing(self) -> None:
        self.result.update = None
        msg, load, _ = self.jump(self.window)
        self.assertIsNone(msg)
        load.assert_not_called()

    def test_window_that_did_not_load_or_show(self) -> None:
        for window in (None, []):
            msg, _, show = self.jump(window)
            self.assertIsNone(msg)
            show.assert_not_called()
        msg, _, _ = self.jump(self.window, shown=False)
        self.assertIsNone(msg)


class PromptTest(unittest.TestCase):
    def setUp(self) -> None:
        self.model = MagicMock()
        self.model.chats.id_by_index.return_value = 7
        self.ctrl = make_controller(model=self.model)
        self.view = MagicMock()
        self.ctrl.view = self.view

    def press(self, text: str | None) -> tuple[MagicMock, MagicMock, MagicMock]:
        self.view.status.get_input.return_value = text
        with (
            patch("tg.controllers.Thread") as thread,
            patch("tg.controllers.date") as today,
            patch.object(Controller, "present_error") as error,
            patch.object(Controller, "present_info") as info,
        ):
            today.today.return_value = TODAY
            self.ctrl.goto_date()
        return thread, error, info

    def test_g_is_bound(self) -> None:
        self.assertEqual(controllers.msg_handler["g"].__name__, "goto_date")

    def test_date_starts_the_jump(self) -> None:
        thread, error, info = self.press(" 24.12 ")
        self.view.status.get_input.assert_called_once_with("Date: ")
        self.assertEqual(thread.call_args.kwargs["args"], (7, DAY))
        thread.return_value.start.assert_called_once()
        info.assert_called_once_with("Loading msgs of 24 Dec 2026…")
        error.assert_not_called()

    def test_nothing_typed_does_nothing(self) -> None:
        for text in (None, "", "  "):
            thread, error, info = self.press(text)
            thread.assert_not_called()
            error.assert_not_called()
            info.assert_not_called()

    def test_wrong_date_tells_how_to_write_one(self) -> None:
        thread, error, _ = self.press("7m")
        thread.assert_not_called()
        self.assertIn("<7m>", error.call_args.args[0])
        self.assertIn("7d, 10w, 3M, 1y", error.call_args.args[0])

    def test_future_date_is_refused(self) -> None:
        thread, error, _ = self.press("2027-01-02")
        thread.assert_not_called()
        error.assert_called_once_with("2 Jan 2027 is in the future")

    def test_no_chat_asks_nothing(self) -> None:
        self.model.chats.id_by_index.return_value = None
        thread, _, _ = self.press("7d")
        self.view.status.get_input.assert_not_called()
        thread.assert_not_called()


class JumpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.model = MagicMock()
        self.model.current_chat_id = 7
        self.model.is_playing.return_value = False
        self.ctrl = make_controller(model=self.model)

    def jump(self, found: dict[str, Any] | None) -> tuple[MagicMock, ...]:
        self.model.jump_to_date.return_value = found
        with (
            patch.object(Controller, "present_error") as error,
            patch.object(Controller, "present_info") as info,
            patch.object(Controller, "render_msgs") as render,
        ):
            self.ctrl._goto_date(7, DAY)
        return error, info, render

    def test_asks_for_the_whole_local_day(self) -> None:
        self.jump(sent(3, stamp(DAY) + 60))
        self.model.jump_to_date.assert_called_once_with(
            7, stamp(DAY), stamp(DAY + timedelta(days=1))
        )

    def test_msg_of_the_day(self) -> None:
        error, info, render = self.jump(sent(3, stamp(DAY) + 60))
        info.assert_called_once_with("24 Dec 2026")
        render.assert_called_once()
        error.assert_not_called()

    def test_closest_msg_of_another_day(self) -> None:
        _, info, render = self.jump(sent(3, stamp(date(2026, 12, 27)) + 60))
        info.assert_called_once_with("No msgs on 24 Dec 2026, closest: 27 Dec 2026")
        render.assert_called_once()

    def test_msgs_that_did_not_load(self) -> None:
        error, info, render = self.jump(None)
        error.assert_called_once_with("Can't load msgs of 24 Dec 2026")
        info.assert_not_called()
        render.assert_not_called()

    def test_player_holds_the_chat(self) -> None:
        self.model.is_playing.return_value = True
        error, _, _ = self.jump(None)
        error.assert_called_once_with("Stop the player to jump to a date")

    def test_another_chat_was_opened(self) -> None:
        self.model.current_chat_id = 8
        error, info, render = self.jump(sent(3, stamp(DAY)))
        self.model.jump_to_date.assert_not_called()
        for call in (error, info, render):
            call.assert_not_called()
