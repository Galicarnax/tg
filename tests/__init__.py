"""Tests run with the personal config, as tg does. The tests of how msgs are
laid out expect the layout without the header and a selected msg shown in full,
so these are set here, as is playing the next voice msg for the tests of the
player; the tests of the other ways set them themselves"""

from tg import config

config.MSG_HEADER = False
config.MSG_KIND_LABELS = {}
config.AUTO_EXPAND_SELECTED_MSG = True
config.PLAY_NEXT = ("voice", "audio")
