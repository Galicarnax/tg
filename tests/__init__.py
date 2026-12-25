"""Tests run with the personal config, as tg does. The tests of how msgs are
laid out expect the layout without the header, so that one is always off here;
the tests of the header turn it on themselves"""

from tg import config

config.MSG_HEADER = False
config.MSG_KIND_LABELS = {}
