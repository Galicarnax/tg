import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import make_controller
from tg import config, controllers


class StartTest(unittest.TestCase):
    def started(self, seconds: Any) -> MagicMock:
        ctrl = make_controller()
        with (
            patch.object(config, "REFRESH_SECONDS", seconds),
            patch.object(controllers, "Thread") as thread,
        ):
            ctrl.start_refresh()
        if thread.called:
            self.assertEqual(thread.call_args.kwargs["target"], ctrl._refresh)
            self.assertTrue(thread.call_args.kwargs["daemon"])
            thread.return_value.start.assert_called_once_with()
        return thread

    def test_nothing_by_default(self) -> None:
        self.assertIsNone(config.REFRESH_SECONDS)
        self.started(None).assert_not_called()

    def test_draws_again_every_so_many_seconds(self) -> None:
        self.assertEqual(self.started(60).call_args.kwargs["args"], (60.0,))
        self.assertEqual(self.started(2.5).call_args.kwargs["args"], (2.5,))

    def test_not_more_often_than_once_a_second(self) -> None:
        self.assertEqual(self.started(0.01).call_args.kwargs["args"], (1.0,))

    def test_values_that_are_not_a_time_turn_it_off(self) -> None:
        for seconds in (0, -5, "60", [60]):
            self.started(seconds).assert_not_called()

    def test_starts_with_the_tui(self) -> None:
        ctrl = MagicMock()
        controllers.Controller.run(ctrl)
        ctrl.start_refresh.assert_called_once_with()


class RefreshTest(unittest.TestCase):
    def test_draws_chats_and_msgs_after_each_wait_until_the_tui_closes(self) -> None:
        ctrl = make_controller(is_running=True)
        waits: list[float] = []

        def sleep(seconds: float) -> None:
            waits.append(seconds)
            if len(waits) == 3:
                ctrl.is_running = False

        with (
            patch.object(controllers.time, "sleep", sleep),
            patch.object(controllers.Controller, "render") as render,
        ):
            ctrl._refresh(60.0)
        self.assertEqual(waits, [60.0] * 3)
        self.assertEqual(render.call_count, 3)

    def test_draw_is_queued_for_the_draw_loop(self) -> None:
        queue = MagicMock()
        ctrl = make_controller(queue=queue)
        ctrl.render()
        queue.put.assert_called_once_with(ctrl._render)
