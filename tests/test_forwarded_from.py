import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from tests.helpers import text_msg
from tg import config
from tg.images import Images
from tg.msg import MsgProxy
from tg.views import DIM, ITALIC, MsgView, forwarded_from

NAMES = {5: "Alice", -100: "News"}
ALICE = {"@type": "messageOriginUser", "sender_user_id": 5}


def forwarded(origin: dict[str, Any] | None) -> MsgProxy:
    msg = text_msg("hello")
    if origin is not None:
        msg["forward_info"] = {"@type": "messageForwardInfo", "origin": origin}
    return MsgProxy(msg)


def users() -> MagicMock:
    model = MagicMock()
    model.get_user_label.side_effect = lambda user_id: NAMES.get(user_id, "")
    return model


class ForwardedFromTest(unittest.TestCase):
    def name(self, origin: dict[str, Any] | None) -> str:
        return forwarded_from(forwarded(origin), users())

    def test_not_forwarded(self) -> None:
        self.assertEqual(self.name(None), "")

    def test_user(self) -> None:
        origin = {"@type": "messageOriginUser", "sender_user_id": 5}
        self.assertEqual(self.name(origin), "Alice")

    def test_user_who_hides_the_account(self) -> None:
        origin = {
            "@type": "messageOriginHiddenUser",
            "sender_name": "Bob\tthe\nBuilder",
        }
        self.assertEqual(self.name(origin), "Bob the Builder")

    def test_chat(self) -> None:
        origin = {"@type": "messageOriginChat", "sender_chat_id": -100}
        self.assertEqual(self.name(origin), "News")

    def test_channel_with_the_author_signature(self) -> None:
        origin = {"@type": "messageOriginChannel", "chat_id": -100, "message_id": 1}
        self.assertEqual(self.name(origin), "News")
        origin["author_signature"] = "Ann"
        self.assertEqual(self.name(origin), "News (Ann)")

    def test_unknown_origin_or_sender(self) -> None:
        self.assertEqual(self.name({"@type": "messageOriginNew"}), "")
        self.assertEqual(self.name({"@type": "messageOriginUser"}), "")
        origin = {"@type": "messageOriginChat", "sender_chat_id": -7}
        self.assertEqual(self.name(origin), "")


class ForwardLineTest(unittest.TestCase):
    def lines(self, label: str, origin: Any = ALICE, width: int = 60) -> list[Any]:
        view = MsgView.__new__(MsgView)
        view.images = Images(MagicMock())
        view.h, view.w = 20, width
        view.model = MagicMock()
        view.model.users = users()
        with patch.object(config, "FORWARDED_FROM", label):
            return view._msg_lines(forwarded(origin), width)

    def texts(self, *args: Any, **kwargs: Any) -> list[str]:
        return ["".join(t for t, _ in line) for line in self.lines(*args, **kwargs)]

    def test_no_line_by_default(self) -> None:
        self.assertEqual(self.texts(""), ["hello"])
        self.assertFalse(users().get_user_label.called)

    def test_line_above_the_text(self) -> None:
        self.assertEqual(
            self.texts("Forwarded from {name}"), ["Forwarded from Alice", "hello"]
        )
        self.assertEqual(self.lines("↪ {name}")[0], [("↪ Alice", DIM | ITALIC)])

    def test_label_without_a_name_field_gets_the_name_after_it(self) -> None:
        self.assertEqual(self.texts("fwd:")[0], "fwd:")
        self.assertEqual(self.texts("fwd {")[0], "fwd { Alice")

    def test_msg_that_is_not_forwarded_has_no_line(self) -> None:
        self.assertEqual(self.texts("↪ {name}", origin=None), ["hello"])

    def test_unknown_sender_has_no_line(self) -> None:
        origin = {"@type": "messageOriginUser", "sender_user_id": 9}
        self.assertEqual(self.texts("↪ {name}", origin=origin), ["hello"])

    def test_long_line_is_cut_to_the_width(self) -> None:
        text = self.texts("Forwarded from {name}", width=12)[0]
        self.assertEqual(text, "Forwarded …")

    def test_line_shows_in_the_drawn_rows_with_the_time(self) -> None:
        view = MsgView.__new__(MsgView)
        view.images = Images(MagicMock())
        view.h, view.w = 20, 40
        view.model = MagicMock()
        view.model.users = users()
        view._get_flags = lambda msg_proxy: ""
        with patch.object(config, "FORWARDED_FROM", "↪ {name}"):
            rows, _ = view._msg_rows(forwarded(ALICE), False)
        texts = ["".join(t for t, _ in row).strip() for row in rows]
        self.assertTrue(texts[0].startswith("↪ Alice"))
        self.assertTrue(texts[0].endswith("21:58"))
        self.assertEqual(texts[1], "hello")


if __name__ == "__main__":
    unittest.main()
