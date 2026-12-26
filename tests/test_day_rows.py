import curses
import unittest
from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import row_text
from tests.test_msg_header import CHAT, NOON, HeaderCase, text
from tg import config
from tg.views import DIM, HLINE, TIME, MsgView, msg_date

TODAY = date(2026, 12, 25)
YESTERDAY = (NOON - timedelta(days=1)).strftime("%d.%m.%Y")


class DayRowsCase(HeaderCase):
    def setUp(self) -> None:
        super().setUp()
        for name, value in (
            ("MSG_HEADER_DAYS", False),
            ("DAY_LINE", False),
            ("TODAY_LABEL", "Today"),
            ("DATE_FORMAT", "%d.%m.%Y"),
        ):
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def msgs(self, days_ago: list[int]) -> list[tuple[int, dict[str, Any]]]:
        found = []
        for i, ago in enumerate(days_ago):
            message = text(f"m{i}", id=200 - i)
            message["date"] = int((NOON - timedelta(days=ago)).timestamp())
            found.append((i, message))
        return found

    def placed(self, view: MsgView, days_ago: list[int]) -> list[str]:
        items = view._place_msgs(0, self.msgs(days_ago), CHAT)
        lines = []
        for rows, _, _, _ in sorted(items, key=lambda item: item[2]):
            lines += [row_text(row) for row in rows]
        return lines


class HeaderDaysTest(DayRowsCase):
    def test_header_has_no_rows_for_days_by_default(self) -> None:
        lines = self.placed(self.view(read=1000), [0, 1])
        self.assertEqual(len(lines), 2)

    def test_days_keep_their_rows(self) -> None:
        with patch.object(config, "MSG_HEADER_DAYS", True):
            lines = self.placed(self.view(read=1000), [0, 0, 1, 1])
        self.assertEqual(
            [line.strip() if "Alice" not in line else line for line in lines],
            [
                YESTERDAY,
                "  12:00 Alice m3",
                "  12:00 Alice m2",
                "Today",
                "  12:00 Alice m1",
                "  12:00 Alice m0",
            ],
        )

    def test_unread_msgs_still_have_the_flag_and_no_row(self) -> None:
        with patch.object(config, "MSG_HEADER_DAYS", True):
            lines = self.placed(self.view(read=198), [0, 0, 0, 0])
        self.assertEqual(
            [line.strip() if "Alice" not in line else line for line in lines],
            [
                "Today",
                "  12:00 Alice m3",
                "  12:00 Alice m2",
                "  12:00 Alice N m1",
                "  12:00 Alice N m0",
            ],
        )

    def test_selected_msg_is_not_a_day_row(self) -> None:
        with patch.object(config, "MSG_HEADER_DAYS", True):
            items = self.view(read=1000)._place_msgs(0, self.msgs([0, 1]), CHAT)
        selected = [
            row_text(rows[0]) for rows, is_selected, _, _ in items if is_selected
        ]
        self.assertEqual(selected, ["  12:00 Alice m0"])


class HeaderTimeTest(DayRowsCase):
    def test_time_has_no_date_when_days_have_rows(self) -> None:
        with patch.object(config, "MSG_HEADER_DAYS", True):
            for when in (
                datetime(2026, 12, 25, 9, 5),
                datetime(2026, 3, 2, 9, 5),
                datetime(2025, 12, 31, 9, 5),
            ):
                self.assertEqual(msg_date(when, TODAY), "09:05")

    def test_time_has_the_date_without_rows_for_days(self) -> None:
        self.assertEqual(msg_date(datetime(2026, 3, 2, 9, 5), TODAY), "02Mar 09:05")

    def test_formats_from_the_config_win(self) -> None:
        formats = {"year": "%d.%m %H:%M"}
        with (
            patch.object(config, "MSG_HEADER_DAYS", True),
            patch.object(config, "MSG_DATE_FORMATS", formats),
        ):
            self.assertEqual(msg_date(datetime(2026, 3, 2, 9, 5), TODAY), "02.03 09:05")
            self.assertEqual(msg_date(datetime(2025, 3, 2, 9, 5), TODAY), "09:05")


class DayLineTest(DayRowsCase):
    def row(self, width: int = 21, day: date = TODAY) -> list[tuple[str, int]]:
        (row,) = self.view(width=width)._day_separator(day, TODAY)
        return row

    def test_day_is_a_plain_row_by_default(self) -> None:
        self.assertEqual(self.row(), [("       Today", TIME)])

    def test_day_is_in_the_middle_of_a_line(self) -> None:
        with patch.object(config, "DAY_LINE", True):
            row = self.row()
        self.assertEqual(row_text(row), "────── Today ───────")

    def test_line_is_as_wide_as_the_pane_for_any_day(self) -> None:
        with patch.object(config, "DAY_LINE", True):
            row = self.row(width=41, day=date(2026, 12, 24))
        self.assertEqual(len(row_text(row)), 40)
        self.assertIn(" 24.12.2026 ", row_text(row))

    def test_line_is_dim_and_the_day_is_not(self) -> None:
        with patch.object(config, "DAY_LINE", True):
            left, label, right = self.row()
        self.assertEqual(left[1], TIME | DIM | HLINE)
        self.assertEqual(right[1], TIME | DIM | HLINE)
        self.assertEqual(label, (" Today ", TIME))

    def test_day_without_a_label_is_a_line(self) -> None:
        with (
            patch.object(config, "DAY_LINE", True),
            patch.object(config, "TODAY_LABEL", ""),
        ):
            self.assertEqual(row_text(self.row()), "─" * 20)

    def test_day_that_does_not_fit_is_cut(self) -> None:
        with patch.object(config, "DAY_LINE", True):
            row = self.row(width=5)
        self.assertEqual(row_text(row), " Tod")

    def test_line_in_the_layout_with_the_header(self) -> None:
        with (
            patch.object(config, "DAY_LINE", True),
            patch.object(config, "MSG_HEADER_DAYS", True),
        ):
            lines = self.placed(self.view(width=31, read=1000), [0, 1])
        self.assertEqual(
            lines,
            [
                f"───────── {YESTERDAY} ─────────",
                "  12:00 Alice m1",
                "─────────── Today ────────────",
                "  12:00 Alice m0",
            ],
        )

    def test_line_in_the_layout_without_the_header(self) -> None:
        view = self.view(width=31, read=1000)
        view._get_flags = lambda msg_proxy: ""
        with (
            patch.object(config, "DAY_LINE", True),
            patch.object(config, "MSG_HEADER", False),
        ):
            lines = self.placed(view, [0, 1])
        self.assertIn("─────────── Today ────────────", lines)
        self.assertIn(f"───────── {YESTERDAY} ─────────", lines)


class DrawTest(DayRowsCase):
    def test_line_is_drawn_around_the_day(self) -> None:
        view = self.view(width=31, height=10, read=1000)
        win = MagicMock()
        view.win = win
        view._refresh = MagicMock()
        chat = {"id": CHAT, "last_read_inbox_message_id": 1000, "unread_count": 0}
        with (
            patch.object(config, "DAY_LINE", True),
            patch.object(config, "MSG_HEADER_DAYS", True),
            patch.object(MsgView, "_msg_title", return_value="title"),
            patch.object(curses, "ACS_HLINE", 0, create=True),
            patch("tg.views.get_color", lambda fg, bg: 0),
        ):
            view.draw(0, self.msgs([0]), chat)
        lines = [call.args[:2] + call.args[3:] for call in win.hline.call_args_list]
        texts = [call.args[:3] for call in win.addstr.call_args_list]
        row = lines[0][0]
        self.assertEqual(lines, [(row, 0, 11), (row, 18, 12)])
        self.assertIn((row, 11, " Today "), texts)
        self.assertIn((row + 1, 2, "12:00"), texts)


if __name__ == "__main__":
    unittest.main()
