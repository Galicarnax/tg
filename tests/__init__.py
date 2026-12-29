"""Tests run with the personal config, as tg does. The tests of how msgs are
laid out expect the layout without the header, days as plain rows and a
selected msg shown in full, so these are set here, as are the title of the msgs
pane, playing the next voice msg for the tests of the player and no icons for
the tests of the chat list, and thumbnails in chats are not hidden; the tests
of the other ways set them themselves.
The color of the text of the selected msg is left out of SELECTED_STYLE: it
marks the text, and the tests compare the styles of the rows"""

from tg import config

config.MSG_HEADER = False
config.MSG_HEADER_DAYS = False
config.DAY_LINE = False
config.MSG_TITLE = "{title}: {status}"
config.MSG_TITLE_STATUS_COLOR = None
config.MSG_TITLE_LAST_SEEN = "last seen {ago}"
config.SAVED_MESSAGES_STATUS = False
config.MSG_KIND_LABELS = {}
config.CHAT_CURSOR_MARK = None
config.MSG_CURSOR_MARK = None
config.AUTO_EXPAND_SELECTED_MSG = True
config.PLAY_NEXT = ("voice", "audio")
config.CHAT_TYPE_ICONS = {}
config.CHAT_IMAGES = True
style = "+".join(
    name
    for name in config.SELECTED_STYLE.split("+")
    if not name.strip().lower().startswith("fg:")
)
config.SELECTED_STYLE = style  # ty: ignore[invalid-assignment]
