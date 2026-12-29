from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import row_text
from tests.test_images import CELL
from tests.test_images import photo as picture
from tests.test_msg_header import NOON, HeaderCase, at
from tg import config, images
from tg.images import PLACEHOLDER, Images, Thumb
from tg.msg import MsgProxy
from tg.views import BODY, IMAGE, INDENT, QUOTE, VALUE_SHIFT, MsgView

FILE_ID = 2


class HeaderImagesCase(HeaderCase):
    def setUp(self) -> None:
        super().setUp()
        for target, name, value in (
            (images, "cell_size", lambda: CELL),
            (config, "IMAGE_ROWS", 10),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.images = Images(MagicMock())
        self.images.enabled = True
        self.images.workers = [MagicMock()] * images.WORKERS
        self.images.begin()

    def add_thumb(self, rows: int = 3) -> None:
        self.images.thumbs[FILE_ID] = Thumb(b"", (30, rows), CELL)

    def image_view(self, height: int = 40) -> MsgView:
        view = self.view(height=height)
        view.images = self.images
        return view

    def spans(
        self, caption: str = "", view: MsgView | None = None, selected: bool = False
    ) -> list[list[tuple[str, int]]]:
        item = MsgProxy(at(NOON, 2, picture(caption=caption)))
        return (view or self.image_view())._header_rows(item, selected)[0]

    def shown(self, caption: str = "", **kwargs: Any) -> list[str]:
        rows = [row_text(row) for row in self.spans(caption, **kwargs)]
        return ["<image>" if PLACEHOLDER in row else row.strip() for row in rows]


class HeaderImageRowsTest(HeaderImagesCase):
    def test_picture_is_under_the_header(self) -> None:
        before = self.shown()
        self.assertEqual(len(before), 1)
        self.add_thumb()
        self.assertEqual(self.shown(), before + ["<image>"] * 3)

    def test_picture_follows_the_caption_on_the_header_row(self) -> None:
        self.add_thumb()
        rows = self.shown("Hi")
        self.assertTrue(rows[0].endswith(" Hi"))
        self.assertEqual(rows[1:], ["<image>"] * 3)

    def test_picture_is_between_the_caption_and_the_notes(self) -> None:
        view = self.image_view()
        view.msg_notes = {1: ["note"]}
        before = self.shown("one\ntwo", view=view)
        self.assertEqual(before[1:], ["two", "▎ note"])
        self.add_thumb()
        after = self.shown("one\ntwo", view=view)
        self.assertEqual(after, before[:2] + ["<image>"] * 3 + before[2:])

    def test_rows_of_the_picture_are_as_deep_as_the_text(self) -> None:
        self.add_thumb()
        rows = self.spans("one\ntwo")
        self.assertEqual(rows[1][0], rows[2][0])
        self.assertTrue(rows[2][0][1] & INDENT)
        cells, style = rows[2][1]
        self.assertEqual(cells, images.cells(0, 30))
        self.assertTrue(style & IMAGE)
        self.assertEqual(style >> VALUE_SHIFT, FILE_ID)

    def test_long_caption_collapses_without_the_picture(self) -> None:
        self.add_thumb(10)
        caption = "\n".join("abcdefghijklmnop")
        rows = self.shown(caption)
        self.assertEqual(rows[3], "… +13 lines")
        self.assertEqual(rows[4:], ["<image>"] * 10)
        rows = self.shown(caption, selected=True)
        self.assertEqual(rows[15:], ["p"] + ["<image>"] * 10)

    def test_no_picture_where_it_does_not_fit(self) -> None:
        self.add_thumb(10)
        fits = self.shown(view=self.image_view(height=12))
        self.assertEqual(fits[1:], ["<image>"] * 10)
        self.assertNotIn("<image>", self.shown(view=self.image_view(height=11)))

    def test_disabled_changes_nothing(self) -> None:
        self.images.enabled = False
        self.add_thumb()
        self.assertEqual(len(self.shown("Hi")), 1)
        self.assertEqual(self.images.wanted, {})


class StyleBitsTest(HeaderImagesCase):
    def test_mark_of_the_text_is_below_colors_and_files(self) -> None:
        self.assertLess(BODY, 1 << VALUE_SHIFT)
        self.assertGreater(BODY, IMAGE)
        self.assertFalse((QUOTE | 255 << VALUE_SHIFT) & BODY)
        self.assertFalse((IMAGE | 12345 << VALUE_SHIFT) & BODY)

    def test_rows_of_the_picture_are_not_the_text(self) -> None:
        self.add_thumb()
        with patch("tg.views.SELECTED_FG", 229):
            rows = self.spans("Hi")
        marked = [text for row in rows for text, style in row if style & BODY]
        self.assertEqual(marked, ["Hi"])


class DrawTest(HeaderImagesCase):
    def test_picture_is_drawn_where_the_text_starts(self) -> None:
        self.add_thumb(2)
        view = self.image_view()
        win = MagicMock()
        view.win = win
        view._refresh = MagicMock()
        rows = self.spans("one\ntwo", view=view, selected=True)
        chat = {"id": 7, "last_read_inbox_message_id": 0, "unread_count": 0}
        with (
            patch.object(MsgView, "_place_msgs", return_value=[(rows, True, 4, 7)]),
            patch.object(MsgView, "_msg_title", return_value="title"),
            patch.object(MsgView, "_style_attr", return_value=0),
            patch.object(MsgView, "_image_attr", return_value=9) as image_attr,
            patch("tg.views.SELECTED_BG", None),
            patch("tg.views.get_color", lambda fg, bg: fg),
            patch("tg.views.selected_color", lambda fg, _: fg),
        ):
            view.draw(0, [], chat)
        calls = [call.args for call in win.addstr.call_args_list]
        self.assertIn((5, 3, "two", 0), calls)
        self.assertIn((6, 3, images.cells(0, 30), 9), calls)
        self.assertIn((7, 3, images.cells(1, 30), 9), calls)
        image_attr.assert_called_with(FILE_ID, True)
