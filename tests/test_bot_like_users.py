import time
import unittest
from unittest.mock import MagicMock, patch

from tg import config
from tg.models import UserModel

SERVICE = 777000


def users(kind: str = "userTypeRegular") -> UserModel:
    model = UserModel(MagicMock())
    status = {"@type": "userStatusOffline", "was_online": time.time() - 600}
    model.users[SERVICE] = {"id": SERVICE, "status": status, "type": {"@type": kind}}
    return model


class BotLikeUsersTest(unittest.TestCase):
    def test_regular_user_by_default(self) -> None:
        for listed in ([], None):
            with patch.object(config, "BOT_LIKE_USERS", listed):
                model = users()
                self.assertFalse(model.is_bot(SERVICE))
                self.assertEqual(model.last_seen(SERVICE), "m")
                self.assertTrue(model.get_status(SERVICE).startswith("last seen"))

    def test_listed_user_shows_like_a_bot(self) -> None:
        with patch.object(config, "BOT_LIKE_USERS", [SERVICE]):
            model = users()
            self.assertTrue(model.is_bot(SERVICE))
            self.assertEqual(model.last_seen(SERVICE), "-")
            self.assertEqual(model.get_status(SERVICE), "bot")

    def test_real_bots_stay_bots(self) -> None:
        with patch.object(config, "BOT_LIKE_USERS", []):
            self.assertTrue(users("userTypeBot").is_bot(SERVICE))

    def test_listed_user_is_not_fetched(self) -> None:
        model = UserModel(MagicMock())
        with (
            patch.object(config, "BOT_LIKE_USERS", [SERVICE]),
            patch.object(UserModel, "get_user") as get_user,
        ):
            self.assertTrue(model.is_bot(SERVICE))
        get_user.assert_not_called()


if __name__ == "__main__":
    unittest.main()
