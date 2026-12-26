"""Tests run with the personal config, as tg does. The tests of how msgs are
laid out expect the layout without the header, days as plain rows and a
selected msg shown in full, so these are set here, as are the title of the msgs
pane, playing the next voice msg for the tests of the player and no icons for
the tests of the chat list; the tests of the other ways set them themselves"""

from tg import config

config.MSG_HEADER = False
config.MSG_HEADER_DAYS = False
config.DAY_LINE = False
config.MSG_TITLE = "{title}: {status}"
config.MSG_TITLE_STATUS_COLOR = None
config.MSG_TITLE_LAST_SEEN = "last seen {ago}"
config.MSG_KIND_LABELS = {}
config.AUTO_EXPAND_SELECTED_MSG = True
config.PLAY_NEXT = ("voice", "audio")
config.CHAT_TYPE_ICONS = {}
