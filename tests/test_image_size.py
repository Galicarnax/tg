import os
from unittest import mock
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tests.test_images import ImagesCase, file, photo
from tg import config, controllers, images
from tg.images import Images, Thumb


class ResizeTest(ImagesCase):
    def content(self) -> dict:
        content = photo(sizes=((800, 600),))
        content["photo"]["sizes"][0]["photo"] = file(2, self.path)
        return content

    def test_size_is_of_the_config_until_resized(self) -> None:
        self.assertIsNone(self.images.rows)
        content = self.content()
        with patch.object(config, "IMAGE_ROWS", 5):
            self.find(content)
            self.work()
            self.assertEqual(self.find(content), (2, (15, 5)))

    def test_bigger_and_smaller_by_a_step(self) -> None:
        self.assertEqual(images.ROWS_STEP, 1)
        self.assertEqual(self.images.resize(images.ROWS_STEP), 11)
        self.assertEqual(self.images.resize(-images.ROWS_STEP), 10)
        self.assertEqual(self.images.resize(-images.ROWS_STEP), 9)
        self.assertEqual(self.images.rows, 9)

    def test_resized_size_wins_over_the_config(self) -> None:
        content = self.content()
        self.images.resize(-2)
        with patch.object(config, "IMAGE_ROWS", 5):
            self.find(content)
            self.work()
            self.assertEqual(self.find(content), (2, (24, 8)))

    def test_old_picture_stays_until_the_resized_one_is_ready(self) -> None:
        content = self.content()
        self.find(content)
        self.work()
        self.images.resize(2)
        self.assertEqual(self.find(content), (2, (30, 10)))
        self.work()
        self.assertEqual(self.find(content), (2, (36, 12)))

    def test_not_bigger_than_half_of_the_pane(self) -> None:
        self.find(photo())
        sizes = [self.images.resize(2) for _ in range(8)]
        self.assertEqual(sizes[:5], [12, 14, 16, 18, 20])
        self.assertEqual(set(sizes[5:]), {20})
        self.assertEqual(self.images.resize(-2), 18)

    def test_not_smaller_than_the_least(self) -> None:
        sizes = [self.images.resize(-2) for _ in range(6)]
        self.assertEqual(sizes, [8, 6, 4, 2, 1, 1])
        self.assertEqual(self.images.resize(1), 2)

    def test_odd_size_of_the_config(self) -> None:
        with patch.object(config, "IMAGE_ROWS", 3):
            self.assertEqual(self.images.resize(-2), 1)

    def test_config_bigger_than_the_pane_shrinks_from_what_is_seen(self) -> None:
        self.find(photo())
        with patch.object(config, "IMAGE_ROWS", 30):
            self.assertEqual(self.images.resize(-2), 18)

    def test_pane_not_drawn_yet_and_a_tiny_pane(self) -> None:
        self.assertEqual(self.images.pane, 0)
        self.assertEqual(self.images.resize(20), 30)
        self.images.find(MagicMock(), 100, 3)
        self.assertEqual(self.images.pane, 3)
        self.assertEqual(self.images.resize(2), images.ROWS_MIN)

    def test_hidden_pictures_keep_the_pane(self) -> None:
        self.images.hidden = True
        self.find(photo())
        self.assertEqual(self.images.pane, 0)


class ProfileRowsTest(ImagesCase):
    def profile(self, lines: int = 60) -> Thumb | None:
        local = {"path": self.path, "is_downloading_completed": True}
        self.download.return_value.update = {"local": local}
        size = os.terminal_size((120, lines))
        with patch.object(images.shutil, "get_terminal_size", return_value=size):
            return self.images.profile({"small": {"id": 2}, "big": {"id": 3}})

    def rows(self, lines: int = 60) -> int:
        thumb = self.profile(lines)
        assert thumb is not None
        return thumb.box[1]

    def test_size_of_thumbnails_by_default(self) -> None:
        self.assertIsNone(config.PROFILE_IMAGE_ROWS)
        self.assertEqual(self.rows(), 10)
        with patch.object(config, "IMAGE_ROWS", 6):
            self.assertEqual(self.rows(), 6)

    def test_own_size(self) -> None:
        with patch.object(config, "PROFILE_IMAGE_ROWS", 16):
            self.assertEqual(self.rows(), 16)
            with patch.object(config, "IMAGE_ROWS", 6):
                self.assertEqual(self.rows(), 16)

    def test_own_size_leaves_thumbnails_alone(self) -> None:
        content = photo(sizes=((800, 600),))
        content["photo"]["sizes"][0]["photo"] = file(2, self.path)
        with patch.object(config, "PROFILE_IMAGE_ROWS", 16):
            self.find(content)
            self.work()
            self.assertEqual(self.find(content), (2, (30, 10)))

    def test_resized_thumbnails_leave_the_photo_alone(self) -> None:
        self.images.resize(-4)
        self.assertEqual(self.rows(), 10)
        with patch.object(config, "PROFILE_IMAGE_ROWS", 16):
            self.assertEqual(self.rows(), 16)

    def test_not_bigger_than_half_of_the_screen(self) -> None:
        with patch.object(config, "PROFILE_IMAGE_ROWS", 16):
            self.assertEqual(self.rows(lines=24), 12)

    def test_photo_is_not_enlarged(self) -> None:
        with patch.object(config, "PROFILE_IMAGE_ROWS", 50):
            self.assertEqual(self.rows(lines=200), 18)


class CommandsTest(ImagesCase):
    def run_command(self, name: str) -> tuple[MagicMock, MagicMock, MagicMock]:
        view = MagicMock()
        view.msgs.images = self.images
        ctrl = make_controller(view=view)
        with (
            patch.object(controllers.Controller, "render_msgs") as render,
            patch.object(controllers.Controller, "present_error") as error,
            patch.object(controllers.Controller, "present_info") as info,
        ):
            getattr(ctrl, name)()
        return render, error, info

    def test_bigger(self) -> None:
        render, error, info = self.run_command("bigger_images")
        self.assertEqual(self.images.rows, 11)
        info.assert_called_once_with("Pictures are up to 11 rows high")
        render.assert_called_once_with()
        error.assert_not_called()

    def test_smaller(self) -> None:
        render, _, info = self.run_command("smaller_images")
        self.assertEqual(self.images.rows, 9)
        info.assert_called_once_with("Pictures are up to 9 rows high")
        render.assert_called_once_with()

    def test_says_so_where_pictures_can_not_be_shown(self) -> None:
        self.images.enabled = False
        render, error, info = self.run_command("bigger_images")
        self.assertIsNone(self.images.rows)
        error.assert_called_once()
        info.assert_not_called()
        render.assert_not_called()

    def test_hidden_pictures_are_not_resized(self) -> None:
        self.images.hidden = True
        for name in ("bigger_images", "smaller_images"):
            render, error, info = self.run_command(name)
            self.assertIsNone(self.images.rows)
            info.assert_called_once_with("Images are off")
            error.assert_not_called()
            render.assert_not_called()
        self.images.hidden = False
        self.run_command("bigger_images")
        self.assertEqual(self.images.rows, 11)

    def test_new_pictures_start_with_the_size_of_the_config(self) -> None:
        self.run_command("bigger_images")
        self.assertIsNone(Images(MagicMock()).rows)

    def test_they_are_palette_commands_with_one_line_of_help(self) -> None:
        for name in ("bigger_images", "smaller_images"):
            self.assertIn(name, controllers.unbound_msg_commands)
            doc = controllers.unbound_msg_commands[name].__doc__ or ""
            self.assertTrue(doc)
            self.assertNotIn("\n", doc)

    def test_msg_keys_can_put_them_on_keys(self) -> None:
        with (
            mock.patch.dict(controllers.msg_handler, clear=False),
            mock.patch.dict(controllers.unbound_msg_commands, clear=False),
        ):
            for key in "=-":
                controllers.msg_handler.pop(key, None)
            controllers.bind_msg_keys({"=": "bigger_images", "-": "smaller images"})
            self.assertEqual(controllers.msg_handler["="].__name__, "bigger_images")
            self.assertEqual(controllers.msg_handler["-"].__name__, "smaller_images")
