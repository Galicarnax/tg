import unittest
from datetime import date, datetime
from unittest.mock import patch

from tg import config
from tg.views import get_date

OLD_FORK = {"yesterday": "yestd", "year": "%d%b", "older": "%b%y"}


def label(
    day: datetime,
    today: date,
    formats: dict[str, str] | None = None,
    recent: int = 0,
) -> str:
    chat = {"last_message": {"date": int(day.timestamp())}}
    with (
        patch("tg.views.date") as clock,
        patch.object(config, "CHAT_DATE_FORMATS", formats or {}),
        patch.object(config, "CHAT_DATE_RECENT_DAYS", recent),
    ):
        clock.today.return_value = today
        return get_date(chat)


class ChatDateTest(unittest.TestCase):
    today = date(2026, 3, 10)

    def test_no_last_msg(self) -> None:
        self.assertEqual(get_date({}), "<No date>")

    def test_default_formats(self) -> None:
        self.assertEqual(label(datetime(2026, 3, 10, 9, 5), self.today), "09:05")
        self.assertEqual(label(datetime(2026, 3, 9, 9, 5), self.today), "09 Mar")
        self.assertEqual(label(datetime(2026, 1, 2, 9, 5), self.today), "02 Jan")
        self.assertEqual(label(datetime(2025, 12, 31, 9, 5), self.today), "31 Dec 25")

    def test_yesterday_label(self) -> None:
        day = datetime(2026, 3, 9, 23, 59)
        self.assertEqual(label(day, self.today, OLD_FORK), "yestd")
        self.assertEqual(label(day, date(2026, 3, 11), OLD_FORK), "09Mar")

    def test_given_formats_keep_the_other_defaults(self) -> None:
        formats = {"year": "%d%b"}
        self.assertEqual(
            label(datetime(2026, 3, 10, 9, 5), self.today, formats), "09:05"
        )
        self.assertEqual(label(datetime(2026, 1, 2), self.today, formats), "02Jan")
        self.assertEqual(label(datetime(2024, 1, 2), self.today, formats), "02 Jan 24")

    def test_recent_days_reach_into_last_year(self) -> None:
        day = datetime(2025, 12, 31, 9, 5)
        self.assertEqual(label(day, self.today, OLD_FORK), "Dec25")
        self.assertEqual(label(day, self.today, OLD_FORK, recent=330), "31Dec")
        old = datetime(2025, 3, 20, 9, 5)
        self.assertEqual(label(old, self.today, OLD_FORK, recent=330), "Mar25")

    def test_empty_settings_fall_back_to_defaults(self) -> None:
        chat = {"last_message": {"date": int(datetime(2020, 5, 6).timestamp())}}
        with (
            patch.object(config, "CHAT_DATE_FORMATS", None),
            patch.object(config, "CHAT_DATE_RECENT_DAYS", None),
        ):
            self.assertEqual(get_date(chat), "06 May 20")


if __name__ == "__main__":
    unittest.main()
