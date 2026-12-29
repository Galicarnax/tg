import os
from unittest import mock
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller, msg
from tests.test_images import CELL, ImagesCase, photo
from tg import config, controllers, images
from tg.images import Images, Thumb
from tg.msg import MsgProxy


class HiddenTest(ImagesCase):
    def test_shown_unless_the_config_hides_them(self) -> None:
        self.assertFalse(Images(MagicMock()).hidden)
        with patch.object(config, "CHAT_IMAGES", False):
            self.assertTrue(Images(MagicMock()).hidden)

    def test_hidden_pictures_are_not_found_or_downloaded(self) -> None:
        self.images.hidden = True
        self.add_thumb(2, 3)
        self.assertIsNone(self.find(photo()))
        self.assertEqual(self.images.wanted, {})
        self.download.assert_not_called()

    def test_pictures_are_back_at_once(self) -> None:
        self.add_thumb(2, 3)
        self.images.hidden = True
        self.images.begin()
        self.assertIsNone(self.find(photo()))
        self.images.hidden = False
        self.images.begin()
        self.assertEqual(self.find(photo()), (2, (3, 3)))

    def test_rows_of_a_msg_have_no_picture(self) -> None:
        view = MagicMock(w=60, body_h=39, top=1, images=self.images)
        self.images.thumbs[2] = Thumb(b"", (30, 3), CELL)
        item = MsgProxy(msg(photo()))
        self.assertEqual(len(controllers.views.MsgView._image_rows(view, item)), 3)
        self.images.hidden = True
        self.assertEqual(controllers.views.MsgView._image_rows(view, item), [])


class HiddenProfileTest(ImagesCase):
    def test_photos_in_info_stay(self) -> None:
        self.images.hidden = True
        local = {"path": self.path, "is_downloading_completed": True}
        self.download.return_value.update = {"local": local}
        size = os.terminal_size((80, 24))
        with patch.object(images.shutil, "get_terminal_size", return_value=size):
            thumb = self.images.profile({"small": {"id": 2}, "big": {"id": 3}})
        self.assertIsNotNone(thumb)
        self.assertEqual(self.download.call_args[0][0], 3)


class ToggleTest(ImagesCase):
    def toggle(self) -> tuple[MagicMock, MagicMock]:
        view = MagicMock()
        view.msgs.images = self.images
        ctrl = make_controller(view=view)
        with (
            patch.object(controllers.Controller, "render_msgs") as render,
            patch.object(controllers.Controller, "present_error") as error,
        ):
            ctrl.toggle_images()
        return render, error

    def test_hides_and_shows_again(self) -> None:
        render, error = self.toggle()
        self.assertTrue(self.images.hidden)
        render.assert_called_once_with()
        error.assert_not_called()
        self.toggle()
        self.assertFalse(self.images.hidden)

    def test_says_so_where_pictures_can_not_be_shown(self) -> None:
        self.images.enabled = False
        render, error = self.toggle()
        self.assertFalse(self.images.hidden)
        render.assert_not_called()
        error.assert_called_once()

    def test_it_is_a_palette_command(self) -> None:
        self.assertIn("toggle_images", controllers.unbound_msg_commands)

    def test_msg_keys_can_put_it_on_ctrl_i(self) -> None:
        with (
            mock.patch.dict(controllers.msg_handler, clear=False),
            mock.patch.dict(controllers.unbound_msg_commands, clear=False),
            patch.object(
                controllers.views,
                "MULTICHAR_KEYBINDINGS",
                list(controllers.views.MULTICHAR_KEYBINDINGS),
            ),
        ):
            controllers.msg_handler.pop("^I", None)
            controllers.bind_msg_keys({"^I": "toggle_images"})
            self.assertEqual(controllers.msg_handler["^I"].__name__, "toggle_images")
        self.assertEqual(controllers.views.key_name("\t"), "^I")
