import curses
import unittest
from typing import Any
from unittest.mock import patch

from tests.test_msg_header import HeaderCase, document, photo, text
from tg import config
from tg.colors import cyan, green, parse_bg, parse_fg, parse_style, white
from tg.msg import MsgProxy
from tg.views import BODY, CODE, DIM, KIND, QUOTE, TIME, VALUE_SHIFT, MsgView

FG = 229
CODE_ENTITY = {"type": {"@type": "textEntityTypeCode"}, "offset": 0, "length": 4}
PREVIEW = {"site_name": "Site", "title": "Page", "description": {"text": "About"}}


def marked(rows: list[list[tuple[str, int]]]) -> list[str]:
    """Text of the spans that have the mark of the text of a msg"""
    return [part for row in rows for part, style in row if style & BODY]


def unmarked(rows: list[list[tuple[str, int]]]) -> list[str]:
    return [part for row in rows for part, style in row if not style & BODY]


class ParseTest(unittest.TestCase):
    def test_foreground(self) -> None:
        self.assertEqual(parse_fg("bg:236+bold+fg:255"), 255)
        self.assertEqual(parse_fg("FG:7"), 7)

    def test_no_foreground(self) -> None:
        for style in ("reverse", "bg:236+bold", "fg:grey", "fg:", ""):
            self.assertIsNone(parse_fg(style))

    def test_foreground_is_not_an_unknown_style(self) -> None:
        self.assertEqual(parse_style("fg:255"), 0)
        self.assertEqual(parse_style("bg:236+fg:255+bold"), curses.A_BOLD)
        self.assertEqual(parse_style("reverse+fg:255"), curses.A_REVERSE)

    def test_background_is_apart(self) -> None:
        self.assertEqual(parse_bg("fg:255+bg:236"), 236)
        self.assertIsNone(parse_bg("fg:255"))


class FgCase(HeaderCase):
    fg: int | None = FG

    def setUp(self) -> None:
        super().setUp()
        patcher = patch("tg.views.SELECTED_FG", self.fg)
        patcher.start()
        self.addCleanup(patcher.stop)

    def lines(self, message: dict[str, Any], **kwargs: Any) -> list[Any]:
        header = kwargs.pop("header", True)
        return self.view(**kwargs)._msg_lines(MsgProxy(message), 50, header=header)


class BodyTest(FgCase):
    def test_text_is_marked(self) -> None:
        lines = self.lines(text("one\ntwo"))
        self.assertEqual(marked(lines), ["one", "two"])
        self.assertEqual(unmarked(lines), [])

    def test_caption_is_marked(self) -> None:
        self.assertEqual(marked(self.lines(photo("a caption"))), ["a caption"])

    def test_line_of_a_file_is_not_marked(self) -> None:
        lines = self.lines(document("a.pdf", id=5), header=False)
        self.assertEqual(marked(lines), [])
        self.assertTrue(lines[0][0][1] & KIND)

    def test_caption_below_the_line_of_a_file_is_marked(self) -> None:
        lines = self.lines(photo("a caption"), header=False)
        self.assertEqual(marked(lines), ["a caption"])
        self.assertGreater(len(unmarked(lines)), 0)

    def test_reply_quote_is_not_marked(self) -> None:
        reply = text("the answer")
        reply["reply_to"] = {"@type": "messageReplyToMessage", "message_id": 5}
        lines = self.lines(reply, reply=text("the question", sender=3))
        self.assertEqual(marked(lines), ["the answer"])
        self.assertIn("the question", unmarked(lines))

    def test_forwarded_from_is_not_marked(self) -> None:
        fwd = {
            "@type": "messageForwardInfo",
            "origin": {"@type": "messageOriginUser", "sender_user_id": 3},
        }
        lines = self.lines(text("hello", forward_info=fwd), header=False)
        self.assertEqual(marked(lines), ["hello"])
        self.assertEqual(len(unmarked(lines)), 1)

    def test_link_preview_is_not_marked(self) -> None:
        message = text("see https://example.org")
        message["content"]["link_preview"] = PREVIEW
        lines = self.lines(message)
        self.assertEqual(marked(lines), ["see https://example.org"])
        self.assertEqual(unmarked(lines), ["▎", "Site: Page", "▎", "About"])

    def test_code_keeps_its_style_with_the_mark(self) -> None:
        message = text("code and text")
        message["content"]["text"]["entities"] = [CODE_ENTITY]
        (line,) = self.lines(message)
        self.assertEqual(line, [("code", CODE | BODY), (" and text", BODY)])


class NoFgTest(FgCase):
    fg = None

    def test_nothing_is_marked_without_a_foreground(self) -> None:
        for message in (text("one\ntwo"), photo("a caption")):
            for header in (True, False):
                self.assertEqual(marked(self.lines(message, header=header)), [])

    def test_text_has_the_default_color(self) -> None:
        with patch("tg.views.get_color", lambda fg, bg: fg):
            self.assertEqual(MsgView._style_attr(BODY, 0, True) & 0xFF, white)


class RowsTest(FgCase):
    def test_header_is_not_marked_and_the_text_on_its_row_is(self) -> None:
        rows, _, _ = self.view()._header_rows(MsgProxy(text("hello")), True)
        self.assertEqual(marked(rows), ["hello"])
        self.assertIn("12:00", unmarked(rows))
        self.assertIn("Alice", unmarked(rows))

    def test_count_of_hidden_rows_is_not_marked(self) -> None:
        body = "\n".join(f"line {i}" for i in range(1, 9))
        rows, _, _ = self.view()._header_rows(MsgProxy(text(body)), False)
        self.assertEqual(marked(rows), ["line 1", "line 2", "line 3"])
        self.assertIn("… +5 lines", unmarked(rows))

    def test_wrapped_text_stays_marked(self) -> None:
        body = " ".join(["word"] * 30)
        rows, _, _ = self.view(width=40)._header_rows(MsgProxy(text(body)), True)
        self.assertGreater(len(rows), 2)
        self.assertEqual(" ".join(marked(rows)).split(), ["word"] * 30)

    def test_layout_without_the_header(self) -> None:
        view = self.view()
        view._get_flags = lambda msg_proxy: ""
        with patch.object(config, "MSG_HEADER", False):
            rows, _ = view._msg_rows(MsgProxy(text("hello")), True)
        self.assertEqual(marked(rows), ["hello"])
        self.assertIn("12:00", unmarked(rows))


class ColorTest(FgCase):
    def color(self, style: int, selected: bool = True) -> int:
        with (
            patch("tg.views.get_color", lambda fg, bg: fg << 8),
            patch("tg.views.SELECTED", 0),
            patch("tg.views.SELECTED_BG", None),
        ):
            return MsgView._style_attr(style, 0, selected) >> 8 & 0xFF

    def test_text_of_the_selected_msg_has_the_foreground(self) -> None:
        self.assertEqual(self.color(BODY), FG)

    def test_text_of_other_msgs_has_the_default_color(self) -> None:
        self.assertEqual(self.color(BODY, selected=False), white)

    def test_code_keeps_its_color(self) -> None:
        self.assertEqual(self.color(BODY | CODE), green)

    def test_parts_that_are_not_the_text_keep_their_colors(self) -> None:
        self.assertEqual(self.color(TIME), cyan)
        self.assertEqual(self.color(DIM), white)
        self.assertEqual(self.color(0), white)
        self.assertEqual(self.color(QUOTE | (5 << VALUE_SHIFT)), 5)

    def test_attributes_of_the_text_stay(self) -> None:
        with (
            patch("tg.views.get_color", lambda fg, bg: 0),
            patch("tg.views.SELECTED", curses.A_BOLD),
        ):
            attr = MsgView._style_attr(BODY | DIM, 0, True)
        self.assertEqual(attr, curses.A_BOLD | curses.A_DIM)


if __name__ == "__main__":
    unittest.main()
