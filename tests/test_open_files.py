import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller, text_msg
from tg import config, controllers, utils
from tg.controllers import Controller
from tg.msg import MsgProxy
from tg.update_handlers import update_file


def photo(downloaded: bool = True) -> dict[str, Any]:
    local = {"path": "/tmp/p.jpg" if downloaded else "", "can_be_downloaded": True}
    local["is_downloading_completed"] = downloaded
    size = {"photo": {"id": 70, "size": 10, "local": local}}
    content = {"@type": "messagePhoto", "photo": {"sizes": [size]}}
    return {"id": 7, "chat_id": 5, "content": content}


class OpenTest(unittest.TestCase):
    def setUp(self) -> None:
        self.model, self.tg, self.view = MagicMock(), MagicMock(), MagicMock()
        self.model.chats.id_by_index.return_value = 5
        self.model.downloads = {}
        self.ctrl = make_controller(model=self.model, tg=self.tg, view=self.view)
        self.info = MagicMock()
        self.suspended = MagicMock()
        patches = [
            patch.object(Controller, "present_info", self.info),
            patch.object(controllers, "suspend", return_value=self.suspended),
            patch.object(controllers, "open_detached"),
        ]
        self.detached = [p.start() for p in patches][-1]
        for p in patches:
            self.addCleanup(p.stop)

    def open(
        self,
        msg: dict[str, Any],
        cmd: str | None = None,
        text: bool = True,
        detached: bool = False,
        download: bool = False,
    ) -> None:
        with (
            patch.object(config, "OPEN_TEXT_MSGS", text),
            patch.object(config, "OPEN_DETACHED", detached),
            patch.object(config, "DOWNLOAD_ON_OPEN", download),
        ):
            self.ctrl._open_msg(MsgProxy(msg), cmd)

    def opened_in_terminal(self) -> list[Any]:
        return self.suspended.__enter__.return_value.open_file.call_args_list

    def test_text_opens_by_default(self) -> None:
        self.open(text_msg("hi"))
        self.assertEqual(len(self.opened_in_terminal()), 1)

    def test_text_is_left_alone_when_turned_off(self) -> None:
        self.open(text_msg("hi"), text=False)
        self.assertEqual(self.opened_in_terminal(), [])

    def test_text_still_opens_with_a_given_cmd(self) -> None:
        self.open(text_msg("hi"), "less %s", text=False)
        self.assertEqual(len(self.opened_in_terminal()), 1)

    def test_file_opens_in_the_terminal_by_default(self) -> None:
        self.open(photo())
        self.assertEqual(self.opened_in_terminal()[0].args, ("/tmp/p.jpg", None))
        self.detached.assert_not_called()
        self.tg.open_message_content.assert_called_once_with(5, 7)

    def test_file_opens_detached(self) -> None:
        self.open(photo(), detached=True)
        self.detached.assert_called_once_with("/tmp/p.jpg")
        self.assertEqual(self.opened_in_terminal(), [])
        self.tg.open_message_content.assert_called_once_with(5, 7)

    def test_given_cmd_runs_in_the_terminal_even_when_detached(self) -> None:
        self.open(photo(), "feh %s", detached=True)
        self.assertEqual(self.opened_in_terminal()[0].args, ("/tmp/p.jpg", "feh %s"))
        self.detached.assert_not_called()

    def test_missing_file_asks_for_a_download_by_default(self) -> None:
        self.open(photo(downloaded=False))
        self.info.assert_called_once_with("File should be downloaded first")
        self.tg.download_file.assert_not_called()

    def test_missing_file_is_downloaded_on_open(self) -> None:
        self.open(photo(downloaded=False), download=True)
        self.tg.download_file.assert_called_once_with(file_id=70)
        self.assertEqual(self.model.downloads, {70: (5, 7)})
        self.assertEqual(self.ctrl.pending_open, set())
        self.assertIn("open it when", self.info.call_args.args[0])

    def test_missing_file_opens_once_downloaded_when_detached(self) -> None:
        self.open(photo(downloaded=False), download=True, detached=True)
        self.tg.download_file.assert_called_once_with(file_id=70)
        self.assertEqual(self.ctrl.pending_open, {70})
        self.detached.assert_not_called()
        self.ctrl.open_downloaded(70, MsgProxy(photo()))
        self.detached.assert_called_once_with("/tmp/p.jpg")
        self.tg.open_message_content.assert_called_once_with(5, 7)
        self.assertEqual(self.ctrl.pending_open, set())

    def test_given_cmd_does_not_start_a_download(self) -> None:
        self.open(photo(downloaded=False), "feh %s", download=True)
        self.tg.download_file.assert_not_called()

    def test_other_downloads_do_not_open(self) -> None:
        self.ctrl.open_downloaded(70, MsgProxy(photo()))
        self.detached.assert_not_called()
        self.tg.open_message_content.assert_not_called()


class UpdateFileTest(unittest.TestCase):
    def test_finished_download_is_handed_to_the_controller(self) -> None:
        msg = photo(downloaded=False)
        controller = MagicMock()
        controller.model.downloads = {70: (5, 7)}
        controller.model.msgs.msgs = {5: {7: msg}}
        local = {"path": "/tmp/p.jpg", "is_downloading_completed": False}
        update_file(controller, {"file": {"id": 70, "local": local}})
        controller.open_downloaded.assert_not_called()
        local = {"path": "/tmp/p.jpg", "is_downloading_completed": True}
        update_file(controller, {"file": {"id": 70, "local": local}})
        file_id, proxy = controller.open_downloaded.call_args.args
        self.assertEqual((file_id, proxy.local_path), (70, "/tmp/p.jpg"))


class OpenDetachedTest(unittest.TestCase):
    def test_runs_default_open_quietly_with_a_quoted_path(self) -> None:
        with (
            patch.object(config, "DEFAULT_OPEN", "xdg-open {file_path}"),
            patch.object(utils.threading, "Thread") as thread,
        ):
            utils.open_detached("/tmp/my file.jpg")
        kwargs = thread.call_args.kwargs
        self.assertIs(kwargs["target"], utils.run_quietly)
        self.assertEqual(
            kwargs["args"], ("xdg-open '/tmp/my file.jpg'", "DEFAULT_OPEN")
        )
        self.assertEqual(kwargs["kwargs"], {"shell": True})
        thread.return_value.start.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
