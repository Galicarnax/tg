import unittest
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import msg, row_text, text_msg
from tg import config
from tg.images import Images
from tg.msg import MsgProxy
from tg.views import (
    BOLD,
    DIM,
    FLAGS,
    INDENT,
    NAME,
    QUOTE,
    TIME,
    VALUE_SHIFT,
    MsgView,
    cursor_row,
    media_line,
    msg_date,
    shorten,
)

NAMES = {1: "Me", 2: "Alice", 3: "Bob"}
CHAT = 7
NOON = datetime.combine(date.today(), datetime.min.time()).replace(hour=12)
FLAG_GLYPHS = {"new": "N", "unseen": "U", "seen": "", "edited": "E", "selected": "*"}
MISSED = {"@type": "callDiscardReasonMissed"}
FWD = {
    "@type": "messageForwardInfo",
    "origin": {"@type": "messageOriginUser", "sender_user_id": 3},
}


def at(when: datetime, sender: int, content: dict[str, Any]) -> dict[str, Any]:
    return msg(
        content,
        chat_id=CHAT,
        date=int(when.timestamp()),
        sender_id={"user_id": sender},
        is_outgoing=sender == 1,
    )


def text(body: str, sender: int = 2, **fields: Any) -> dict[str, Any]:
    return {**at(NOON, sender, text_msg(body)["content"]), **fields}


def file(done: bool = False) -> dict[str, Any]:
    local = {
        "is_downloading_completed": done,
        "is_downloading_active": False,
        "downloaded_size": 0,
    }
    return {"id": 1, "size": 2048, "local": local}


def photo(caption: str = "", **fields: Any) -> dict[str, Any]:
    content: dict[str, Any] = {
        "@type": "messagePhoto",
        "photo": {"sizes": [{"photo": file()}]},
    }
    if caption:
        content["caption"] = {"text": caption, "entities": []}
    return {**at(NOON, 2, content), **fields}


def document(name: str, **fields: Any) -> dict[str, Any]:
    content = {
        "@type": "messageDocument",
        "document": {"file_name": name, "document": file()},
    }
    return {**at(NOON, 2, content), **fields}


class HeaderCase(unittest.TestCase):
    def setUp(self) -> None:
        for name, value in (
            ("MSG_HEADER", True),
            ("MSG_FLAGS", FLAG_GLYPHS),
            ("MSG_KIND_GLYPHS", {"photo": "P", "document": "D", "call": "C"}),
            ("MSG_KIND_LABELS", {"photo": ""}),
            ("MSG_DATE_FORMATS", {}),
            ("MSG_ARROWS", {}),
            ("MSG_ARROW_COLORS", {}),
            ("FORWARDED_FROM", "> {name}"),
            ("MSG_MAX_LINES", 4),
            ("CURSOR_MARK", ">"),
        ):
            patcher = patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def view(
        self,
        width: int = 60,
        height: int = 20,
        read: int = 100,
        reply: dict[str, Any] | None = None,
    ) -> MsgView:
        view = MsgView.__new__(MsgView)
        view.images = Images(MagicMock())
        view.h, view.w = height, width
        model = MagicMock()
        model.users.get_user_label.side_effect = lambda sender: NAMES.get(sender, "")
        model.is_me.side_effect = lambda sender: sender == 1
        model.chats.chats = [{"id": CHAT, "last_read_outbox_message_id": 0}]
        model.current_chat = 0
        model.selected = defaultdict(list)
        model.msgs.reply_message.return_value = reply
        model.playing = None
        view.model = model
        view.read_mark = (CHAT, read)
        view.msg_notes = {}
        return view

    def rows(self, message: dict[str, Any], **kwargs: Any) -> list[str]:
        selected = kwargs.pop("selected", False)
        rows, _, _ = self.view(**kwargs)._header_rows(MsgProxy(message), selected)
        return [row_text(row) for row in rows]


class MsgDateTest(HeaderCase):
    today = date(2026, 12, 25)

    def test_today_has_only_the_time(self) -> None:
        self.assertEqual(msg_date(datetime(2026, 12, 25, 9, 5), self.today), "09:05")

    def test_this_year_has_the_day(self) -> None:
        when = datetime(2026, 3, 2, 9, 5)
        self.assertEqual(msg_date(when, self.today), "02Mar 09:05")

    def test_older_has_the_year(self) -> None:
        when = datetime(2025, 12, 31, 23, 59)
        self.assertEqual(msg_date(when, self.today), "31Dec25 23:59")

    def test_formats_from_the_config(self) -> None:
        with patch.object(config, "MSG_DATE_FORMATS", {"year": "%d.%m"}):
            when = datetime(2026, 3, 2, 9, 5)
            self.assertEqual(msg_date(when, self.today), "02.03")
            self.assertEqual(
                msg_date(datetime(2026, 12, 25, 9, 5), self.today), "09:05"
            )


class KindLabelTest(HeaderCase):
    def test_empty_label_leaves_the_glyph_and_the_details(self) -> None:
        line = media_line(MsgProxy(photo()))
        self.assertEqual(row_text(line), "P 2.0KB · ↓")

    def test_label_from_the_config(self) -> None:
        with patch.object(config, "MSG_KIND_LABELS", {"photo": "pic"}):
            self.assertEqual(row_text(media_line(MsgProxy(photo()))), "P pic 2.0KB · ↓")

    def test_default_label(self) -> None:
        with patch.object(config, "MSG_KIND_LABELS", {}):
            line = media_line(MsgProxy(photo()))
        self.assertEqual(row_text(line), "P photo 2.0KB · ↓")


class HeaderRowsTest(HeaderCase):
    def test_short_text_follows_the_header_on_its_row(self) -> None:
        self.assertEqual(self.rows(text("hello")), ["  12:00 Alice hello"])

    def test_text_goes_on_one_column_deeper(self) -> None:
        rows = self.rows(text("one two three four five six"), width=24)
        self.assertEqual(rows, ["  12:00 Alice one two", "   three four five six"])
        self.assertTrue(all(len(row) <= 23 for row in rows))

    def test_word_that_does_not_fit_after_the_header_starts_below(self) -> None:
        rows = self.rows(text("https://example.com/long"), width=30)
        self.assertEqual(rows, ["  12:00 Alice", "   https://example.com/long"])

    def test_lines_of_the_text_keep_their_breaks(self) -> None:
        rows = self.rows(text("one\n\nthree"))
        self.assertEqual(rows, ["  12:00 Alice one", "   ", "   three"])

    def test_styles_of_the_header(self) -> None:
        rows, head, user = self.view()._header_rows(MsgProxy(text("hi")), False)
        self.assertEqual(user, "Alice")
        self.assertEqual(
            rows[0],
            [("  ", INDENT), ("12:00", TIME), (" ", 0), ("Alice", NAME | 1)]
            + [(" ", 0), ("hi", 0)],
        )
        self.assertEqual(head, rows[0][:4])

    def test_media_without_a_caption_is_one_row(self) -> None:
        self.assertEqual(self.rows(photo()), ["  12:00 Alice P 2.0KB · ↓"])

    def test_caption_is_the_body(self) -> None:
        self.assertEqual(
            self.rows(photo("Sunset")), ["  12:00 Alice P 2.0KB · ↓ Sunset"]
        )

    def test_call(self) -> None:
        call = at(NOON, 2, {"@type": "messageCall", "is_video": False, "duration": 65})
        self.assertEqual(self.rows(call), ["  12:00 C incoming call 1:05"])

    def test_call_is_one_dim_row_without_a_header(self) -> None:
        call = at(NOON, 1, {"@type": "messageCall", "discard_reason": MISSED})
        rows, head, user = self.view()._header_rows(MsgProxy(call), False)
        self.assertEqual([row_text(row) for row in rows], ["  12:00 C cancelled call"])
        self.assertTrue(all(style & DIM for _, style in rows[0][1:] if style))
        self.assertIsNone(head)
        self.assertEqual(user, "")

    def test_forwarded_from_is_in_the_header_and_not_in_the_body(self) -> None:
        rows = self.rows(text("hello", forward_info=FWD))
        self.assertEqual(rows, ["  12:00 Alice > Bob hello"])

    def test_forwarded_without_a_name_gets_the_flag(self) -> None:
        with patch.object(config, "FORWARDED_FROM", ""):
            rows = self.rows(text("hello", forward_info=FWD))
        with patch.object(config, "MSG_FLAGS", {**FLAG_GLYPHS, "forwarded": "F"}):
            unknown = {"@type": "messageForwardInfo", "origin": {"@type": "x"}}
            flagged = self.rows(text("hello", forward_info=unknown))
        self.assertEqual(rows, ["  12:00 Alice ↪ hello"])
        self.assertEqual(flagged, ["  12:00 Alice F hello"])

    def test_sender_that_is_the_chat_has_no_name(self) -> None:
        post = text("news")
        post["sender_id"] = {"chat_id": CHAT}
        self.assertEqual(self.rows(post), ["  12:00 news"])

    def test_other_side_of_a_private_chat_has_an_arrow_for_a_name(self) -> None:
        theirs = {**text("hi"), "chat_id": 2}
        mine = {**text("hello", sender=1), "chat_id": 2}
        self.assertEqual(self.rows(theirs), ["  12:00 ← hi"])
        self.assertEqual(self.rows(mine), ["  12:00 → U hello"])
        header = self.view()._header(MsgProxy(theirs), "Alice", 40)
        self.assertEqual(header[2], ("←", NAME | BOLD))

    def test_arrow_of_the_other_side_is_configurable(self) -> None:
        theirs = {**text("hi"), "chat_id": 2}
        mine = text("hello", sender=1)
        with patch.object(config, "MSG_ARROWS", {"incoming": "<", "outgoing": ">"}):
            self.assertEqual(self.rows(theirs), ["  12:00 < hi"])
            self.assertEqual(self.rows(mine), ["  12:00 > U hello"])

    def test_empty_arrow_shows_the_name(self) -> None:
        theirs = {**text("hi"), "chat_id": 2}
        mine = text("hello", sender=1)
        with patch.object(config, "MSG_ARROWS", {"incoming": "", "outgoing": ""}):
            self.assertEqual(self.rows(theirs), ["  12:00 Alice hi"])
            self.assertEqual(self.rows(mine), ["  12:00 Me U hello"])
        with patch.object(config, "MSG_ARROWS", {"outgoing": ""}):
            self.assertEqual(self.rows(theirs), ["  12:00 ← hi"])

    def test_my_msgs_have_an_arrow_in_a_group_and_others_have_names(self) -> None:
        self.assertEqual(self.rows(text("hello", sender=1)), ["  12:00 → U hello"])
        self.assertEqual(self.rows(text("hi", sender=3)), ["  12:00 Bob hi"])

    def test_arrows_have_the_color_of_the_name_unless_one_is_set(self) -> None:
        view = self.view()
        theirs = MsgProxy({**text("hi"), "chat_id": 2})
        mine = MsgProxy(text("hello", sender=1))
        self.assertEqual(view._header(mine, "Me", 40)[2], ("→", NAME | BOLD))
        with patch.object(config, "MSG_ARROW_COLORS", {"incoming": 4, "outgoing": 2}):
            self.assertEqual(
                view._header(theirs, "Alice", 40)[2],
                ("←", QUOTE | (4 << VALUE_SHIFT) | BOLD),
            )
            self.assertEqual(
                view._header(mine, "Me", 40)[2],
                ("→", QUOTE | (2 << VALUE_SHIFT) | BOLD),
            )

    def test_saved_messages_have_no_name(self) -> None:
        saved = {**text("note", sender=1), "chat_id": 1}
        self.assertEqual(self.rows(saved), ["  12:00 U note"])

    def test_reply_quote_starts_below_the_header(self) -> None:
        view = self.view(reply=text("the question", sender=3))
        reply = text("the answer")
        reply["reply_to"] = {"@type": "messageReplyToMessage", "message_id": 5}
        rows, _, _ = view._header_rows(MsgProxy(reply), False)
        self.assertEqual(
            [row_text(row) for row in rows],
            ["  12:00 Alice", "   ▎Bob", "   ▎the question", "   the answer"],
        )

    def test_reactions_are_below(self) -> None:
        reaction = {
            "type": {"@type": "reactionTypeEmoji", "emoji": "+"},
            "total_count": 2,
            "is_chosen": False,
        }
        info = {"reactions": {"reactions": [reaction]}}
        rows = self.rows(photo(interaction_info=info))
        self.assertEqual(rows[0], "  12:00 Alice P 2.0KB · ↓")
        self.assertEqual(rows[1].replace("\xa0", " ").rstrip(), "    + 2")

    def test_service_msg_is_one_dim_row_with_the_time(self) -> None:
        joined = at(NOON, 2, {"@type": "messageChatAddMembers", "member_user_ids": [2]})
        rows, head, user = self.view()._header_rows(MsgProxy(joined), False)
        self.assertEqual(
            rows,
            [
                [
                    ("  ", INDENT),
                    ("12:00", TIME | DIM),
                    (" ", 0),
                    ("Alice joined", DIM | 2),
                ]
            ],
        )
        self.assertIsNone(head)
        self.assertEqual(user, "")

    def test_older_msg_has_the_date(self) -> None:
        old = text("hi")
        old["date"] = int((NOON - timedelta(days=800)).timestamp())
        when = (NOON - timedelta(days=800)).strftime("%d%b%y %H:%M")
        self.assertEqual(self.rows(old), [f"  {when} Alice hi"])


class HeaderFlagsTest(HeaderCase):
    def test_unread_msg_is_new(self) -> None:
        self.assertEqual(self.rows(text("hi", id=101)), ["  12:00 Alice N hi"])
        self.assertEqual(self.rows(text("hi", id=100)), ["  12:00 Alice hi"])

    def test_my_msg_is_never_new(self) -> None:
        self.assertEqual(self.rows(text("hi", sender=1, id=101)), ["  12:00 → U hi"])

    def test_my_msg_that_was_seen(self) -> None:
        view = self.view()
        view.model.chats.chats[0]["last_read_outbox_message_id"] = 101
        rows, _, _ = view._header_rows(MsgProxy(text("hi", sender=1, id=101)), False)
        self.assertEqual(row_text(rows[0]), "  12:00 → hi")

    def test_edited_and_new(self) -> None:
        rows = self.rows(text("hi", id=101, edit_date=5))
        self.assertEqual(rows, ["  12:00 Alice N E hi"])

    def test_flags_are_yellow_and_the_last_in_the_header(self) -> None:
        message = photo(id=101, edit_date=5, forward_info=FWD)
        rows, _, _ = self.view()._header_rows(MsgProxy(message), False)
        self.assertEqual(row_text(rows[0]), "  12:00 Alice P 2.0KB · ↓ > Bob N E")
        self.assertEqual(rows[0][-1], ("N E", FLAGS))

    def test_msg_picked_for_an_action_has_the_mark(self) -> None:
        view = self.view()
        view.model.selected[CHAT] = [1]
        rows, _, _ = view._header_rows(MsgProxy(text("hi", id=1)), False)
        self.assertEqual(row_text(rows[0]), "  12:00 Alice * hi")

    def test_default_glyph_of_a_new_msg(self) -> None:
        with patch.object(config, "MSG_FLAGS", {}):
            self.assertEqual(self.rows(text("hi", id=101)), ["  12:00 Alice ● hi"])


class HeaderWidthTest(HeaderCase):
    def test_long_file_name_gives_way_to_the_size_and_the_flags(self) -> None:
        message = document("a-very-long-name-of-a-report.pdf", id=101)
        rows = self.rows(message, width=44)
        self.assertEqual(rows, ["  12:00 Alice D document a-v… · 2.0KB · ↓ N"])
        self.assertEqual(len(rows[0]), 43)

    def test_flags_stay_in_a_narrow_pane(self) -> None:
        rows = self.rows(photo(id=101, edit_date=1, forward_info=FWD), width=24)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].endswith(" N E"), rows)
        self.assertLessEqual(len(rows[0]), 23)

    def test_header_that_takes_the_row_leaves_the_text_below(self) -> None:
        captioned = document("report.pdf", id=101)
        captioned["content"]["caption"] = {"text": "read it", "entities": []}
        header = "  12:00 Alice D document report.pdf · 2.0KB · ↓ N"
        self.assertEqual(self.rows(captioned, width=50), [header, "   read it"])
        self.assertEqual(self.rows(captioned, width=60), [header + " read it"])

    def test_cut_header_does_not_end_with_a_separator(self) -> None:
        rows = self.rows(document("report.pdf", id=101), width=42)
        self.assertEqual(rows, ["  12:00 Ali… D document rep… · 2.0KB N"])

    def test_shorten(self) -> None:
        self.assertEqual(shorten("abcdefgh", 3), "abcd…")
        self.assertEqual(shorten("abcdefgh", 30), "abc…")
        self.assertEqual(shorten("abc", 2), "abc")
        self.assertEqual(shorten("abcdefgh", 0), "abcdefgh")


class LongMsgTest(HeaderCase):
    body = "\n".join(f"line {i}" for i in range(1, 9))

    def test_long_msg_is_cut_with_the_count_of_hidden_rows(self) -> None:
        rows = self.rows(text(self.body))
        self.assertEqual(
            rows,
            ["  12:00 Alice line 1", "   line 2", "   line 3", "   … +5 lines"],
        )

    def test_selected_msg_is_shown_in_full(self) -> None:
        rows = self.rows(text(self.body), selected=True)
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[-1], "   line 8")

    def test_selected_msg_does_not_outgrow_the_pane(self) -> None:
        rows = self.rows(text(self.body), selected=True, height=6)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[-1], "   … +4 lines")


class PlacedMsgsTest(HeaderCase):
    def msgs(self, days_ago: list[int]) -> list[tuple[int, dict[str, Any]]]:
        found = []
        for i, ago in enumerate(days_ago):
            message = text(f"m{i}", id=200 - i)
            message["date"] = int((NOON - timedelta(days=ago)).timestamp())
            found.append((i, message))
        return found

    def placed(
        self, view: MsgView, msgs: list[tuple[int, dict[str, Any]]], current: int = 0
    ) -> list[str]:
        items = view._place_msgs(current, msgs, CHAT)
        lines = []
        for rows, _, _, _ in sorted(items, key=lambda item: item[2]):
            lines += [row_text(row) for row in rows]
        return lines

    def test_no_rows_for_days_and_for_unread_msgs(self) -> None:
        view = self.view(read=198)
        lines = self.placed(view, self.msgs([0, 0, 1, 1]))
        # on the first day of a year the day before has its year as well
        when = msg_date(NOON - timedelta(days=1), date.today())
        self.assertEqual(
            lines,
            [
                f"  {when} Alice m3",
                f"  {when} Alice m2",
                "  12:00 Alice N m1",
                "  12:00 Alice N m0",
            ],
        )

    def test_rows_for_days_and_unread_msgs_without_the_header(self) -> None:
        view = self.view(read=198)
        view._get_flags = lambda msg_proxy: ""
        with patch.object(config, "MSG_HEADER", False):
            lines = self.placed(view, self.msgs([0, 0, 1, 1]))
        self.assertGreater(len(lines), 4)
        self.assertTrue(any("─" in line for line in lines))
        self.assertFalse(any("12:00" in line[:8] for line in lines))

    def test_msg_cut_at_the_top_keeps_its_header(self) -> None:
        long = text("\n".join(f"line {i}" for i in range(1, 9)), id=198)
        msgs = [(0, text("last", id=200)), (1, text("mid", id=199)), (2, long)]
        lines = self.placed(self.view(height=6, read=1000), msgs)
        self.assertEqual(
            lines,
            [
                "  12:00 Alice",
                "   line 3",
                "   … +5 lines",
                "  12:00 Alice mid",
                "  12:00 Alice last",
            ],
        )

    def test_msg_at_the_top_that_is_whole_keeps_its_text(self) -> None:
        lines = self.placed(self.view(height=3, read=1000), self.msgs([0, 0]))
        self.assertEqual(lines, ["  12:00 Alice m1", "  12:00 Alice m0"])

    def test_cursor_mark_has_room_in_front_of_the_header(self) -> None:
        rows, _, _ = self.view()._header_rows(MsgProxy(text("hi")), True)
        self.assertEqual(cursor_row(rows), 0)


if __name__ == "__main__":
    unittest.main()
