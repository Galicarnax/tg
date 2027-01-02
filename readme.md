# tg

[![Join telegram chat](https://img.shields.io/badge/telegram-join%20chat-black.svg)](https://t.me/tg_term)

Telegram terminal client: TUI, CLI and an agent skill

```sh
tg                   # the TUI
tg unread [--json]   # unread messages as plain text, for scripts and agents
tg skill install     # teach Claude Code to use it
```

More in [Command line and agents](#command-line-and-agents).

![tg screenshot](tg-screenshot.png)


## Features

- custom commands: your scripts in the `;` palette or on a key, run on the focused msg
- hooks: scripts that add notes under msgs, e.g. transcribe voice msgs locally or describe photos and stickers with a model
- command palette: `;` lists every command of the pane in fzf, so you don't need to remember keys
- background player for voice msgs and music: streams like Telegram Desktop (plays at once, downloads only what's played), next/prev, seek, speed (voice speed is remembered, 1.5× by default)
- record and send voice msgs from your default mic
- attach files with yazi, ranger or nnn: pictures, documents, audio, video, several at once
- secret chats and new groups
- reactions: shown under msgs, react with `+`, see who reacted with `w`, notified when someone reacts to yours
- bot buttons: press them with `x`
- reply, edit, forward, delete, send messages, write long ones in vim
- thumbnails of photos, videos, static stickers and link previews right in the chat (see optional dependencies)
- view media: photos, videos, voice/video notes, documents, stickers, polls, link previews
- mouse: click a chat to open it, scroll with the wheel
- Nerd Font or emoji icons for message kinds and chat flags, chat names colored by type (group, channel, secret, bot)
- notifications, unread count in the terminal title
- pin/unpin, mark as read/unread, mute/unmute chats, find a chat by name with fzf
- contacts, user status and info
- command line and agent skill: unread, history, search, download, send (close the TUI first)
- vim keys that also work in the Russian layout (Ukrainian with `KEY_ALIASES`)
- QR code login

## Requirements

To use tg, you'll need to have the following installed:

- [Python >= 3.10](https://www.python.org/downloads/)


## Optional dependencies

- [terminal-notifier](https://github.com/julienXX/terminal-notifier) - for Mac (used by default). You can change it to [dunst](https://github.com/dunst-project/dunst) for Linux or any other notifications program (see `NOTIFY_CMD` in configuration)
- [ffmpeg](https://ffmpeg.org/) - to record voice msgs, upload videos, show thumbnails in chats and photos in chat and user info (`c`, `u`; only with `less`). Pictures also need a terminal that draws kitty graphics placeholders: kitty, Ghostty or Gatito. `SHOW_IMAGES = False` turns them off.
- [tdlib](https://tdlib.github.io/td/build.html?language=Python) - only if the TDLib bundled with python-telegram doesn't work on your platform. Build it and set `TDLIB_PATH` in config (or `PYTHON_TELEGRAM_TDLIB_PATH` env var). Homebrew's `tdlib` is too old.
- to open `stickers` and `animated` ones (thumbnail preview) you need to set in mailcap appropriate handler and have app which will open `webp` file:
  ```ini
  image/webp; mpv %s
  ```
- [yazi](https://github.com/sxyazi/yazi), [ranger](https://github.com/ranger/ranger), [nnn](https://github.com/jarun/nnn) - choose files to send (the first one installed is used, otherwise you type a path), customizable with `FILE_PICKER_CMD`
- [fzf](https://github.com/junegunn/fzf) - to create groups and secret chats (used for single and multiple user selection)
- [arabic-reshaper](https://github.com/mpcabd/python-arabic-reshaper), [python-bidi](https://github.com/MeirKriheli/python-bidi) - to render Arabic/Persian text in terminals without native BiDi support: `pip install "tg[rtl]"` and set `RTL_RESHAPE = True` in config. Leave it off if your terminal already handles BiDi, otherwise text gets reversed twice.

## Installation

### From PyPI

This option is recommended for production:

```sh
pip3 install tg
tg
```

Or install it as an isolated tool with [pipx](https://pipx.pypa.io) or [uv](https://docs.astral.sh/uv/):

```sh
pipx install tg
uv tool install tg
```


### From sources

This option is recommended for development:

```sh
git clone https://github.com/paul-nameless/tg.git
cd tg
pip install .
tg
```

### Using Docker

> Note that voice recordings and notifications won't work when using Docker.

```sh
docker run -it --rm ghcr.io/paul-nameless/tg
```

## Command line and agents

Besides the TUI, `tg` has commands that print compact text (or JSON with `--json`) and exit, so scripts and AI agents can read your Telegram.

`tg skill install` copies a skill file that teaches agents these commands to `~/.claude/skills/tg/SKILL.md` (Claude Code) and `~/.agents/skills/tg/SKILL.md` (Codex, opencode). Pick one with `--agent claude|codex|opencode`.


```sh
tg unread                        # unread chats with their newest unread messages
tg chats --unread                # list chats
tg history @alice --limit 50     # messages of a chat
tg search "invoice" --chat me    # search messages
tg download @alice 12345 --out ~/Downloads
tg mark-read @alice
tg send @alice "on my way"       # disabled unless CLI_SEND = True
tg send me --file a.pdf "Q3"     # sends a file with a caption
tg watch --count 1 --timeout 600  # wait for the next new message
tg whoami
tg help                          # all commands; tg <command> -h for flags
```

- Commands use the same session as the TUI, so close the TUI first (they exit with code 6 while it runs). Log in once with `tg login` or by starting the TUI.
- Reading never marks messages as read. Sending is off by default; enable it in `conf.py` with `CLI_SEND = True`, and optionally limit it with `CLI_SEND_ALLOWLIST = ["@alice", 12345]`.
- `send --file` sends photos, videos, music and voice msgs (`.ogg`) the way Telegram shows them, anything else as a file; `--as-file` sends the original file as is. The text becomes the caption. A `pending` result means delivery is not confirmed; check the chat rather than resending.
- `TG_API_ID` and `TG_API_HASH` env vars override `API_ID`/`API_HASH`.


## Configuration

Config file should be stored at `~/.config/tg/conf.py`. This is simple python file.

### Simple config:

```python
# should start with + (plus) and contain country code
PHONE = "[phone number in international format]"
```

### Advanced configuration:

All configurable variables can be found [here](https://github.com/paul-nameless/tg/blob/master/tg/config.py)

```python
import os


# You can write anything you want here, file will be executed at start time
# You can keep you sensitive information in password managers or gpg
# encrypted files for example
def get_pass(key):
    # retrieves key from password store
    return os.popen("pass show {} | head -n 1".format(key)).read().strip()


PHONE = get_pass("i/telegram-phone")
# encrypt you local tdlib database with the key
ENC_KEY = get_pass("i/telegram-enc-key")

# log level for debugging, info by default
LOG_LEVEL = "DEBUG"
# path where logs will be stored (all.log and error.log)
LOG_PATH = os.path.expanduser("~/.local/share/tg/")

# If you have problems with tdlib shipped with the client, you can install and
# use your own, for example:
TDLIB_PATH = "/path/to/libtdjson.dylib"

# you can use any other notification cmd, it is simple python string which
# can format title, msg, subtitle and icon_path paramters
# In these exapmle, kitty terminal is used and when notification is pressed
# it will focus on the tab of running tg
NOTIFY_CMD = "terminal-notifier -title {title} -subtitle {subtitle} -message {msg} -appIcon {icon_path} -sound default -execute '/Applications/kitty.app/Contents/MacOS/kitty @ --to unix:/tmp/kitty focus-tab --no-response -m title:tg'"

# You can use your own voice recording cmd but it's better to use default one.
# The voice note must be encoded with the Opus codec, and stored inside an OGG
# container. Voice notes can have only a single audio channel.
VOICE_RECORD_CMD = (
    "ffmpeg -f avfoundation -i ':default' -c:a libopus -b:a 32k {file_path}"
)

# Chat and message flags and the icon left of media messages default to plain
# Unicode and emoji (all listed in tg/icons.py). Override any of them, e.g.
# one letter like mutt ("pinned": "P") or an empty string to hide one.
# Nerd Font icons look sharper: Ghostty, kitty and WezTerm draw them out of
# the box, other terminals need a Nerd Font installed
from tg.icons import NERD_CHAT_FLAGS, NERD_MSG_FLAGS, NERD_MSG_KIND_GLYPHS

CHAT_FLAGS = NERD_CHAT_FLAGS
MSG_FLAGS = NERD_MSG_FLAGS
MSG_KIND_GLYPHS = NERD_MSG_KIND_GLYPHS
# MSG_FLAGS = {**NERD_MSG_FLAGS, "seen": ""}  # Nerd icons, but hide "seen"

# click a chat to switch to it, scroll messages and chats with the wheel;
# while it's on, hold Shift (Option in some terminals) to select text
MOUSE = True

# play voice messages and audio files in the background with ffplay (part of
# ffmpeg), streamed through a local server; PLAYER_KEY opens the player menu:
# <Space> pause, n/p or j/k next/prev, h/l seek 10s, 0-9 jump to 0-90%, -/+ speed by 0.1,
# g go to the message, s stop. Voice speed is remembered, music plays at 1x.
# The last played msg and position are kept across restarts: PLAYER_KEY, then <Space> resumes it.
# False opens them via mailcap instead
BACKGROUND_AUDIO = True
VOICE_SPEED = 1.5

# kinds of msgs after which the next one of the same kind in the chat plays
# by itself; ("audio",) stops after a voice msg, () stops after any
PLAY_NEXT = ("voice", "audio")

# <Esc> stops what plays or is paused, in the chat list and in msgs, and
# forgets where it was: the line of the player goes away (`s` in the player
# menu keeps the position to resume from). In msgs it discards the selection
# as before when there is nothing to stop (so does ^G)
ESC_STOPS_PLAYER = False
PLAYER_KEY = "."

# opens the command palette in fzf
PALETTE_KEY = ";"

# colors for people's names; None draws every name in one color (blue),
# a tuple picks a color per person by their name
USERS_COLORS = None

# rainbow names with the base 16 colors
# USERS_COLORS = tuple(range(2, 16))

# to use 256 colors, set range appropriately
# though 233 looks better, because last colors are black and gray
# USERS_COLORS = tuple(range(233))

# color for your own name and Saved Messages, None colors it like others
MY_COLOR = 10

# chat list title colors by chat type: "group", "channel", "secret", "bot",
# "private", and "online" for a private chat whose user is online; types left
# out use the name colors above
CHAT_TYPE_COLORS = {"group": 13, "channel": 11, "secret": 9, "bot": 14}

# icons before the titles in the chat list, by chat type: "group", "channel",
# "bot", "private", "secret" (the one of "private" if left out) and "saved"
# for Saved Messages; empty shows none. tg.icons has a set to start from:
# from tg.icons import CHAT_TYPE_ICONS  # 👥 📢 🤖 👤
# CHAT_TYPE_ICONS = {**CHAT_TYPE_ICONS, "saved": "🔖"}
CHAT_TYPE_ICONS = {}

# user ids shown like bots (bot color and status, no last seen), e.g. [777000]
# for Telegram's service notifications
BOT_LIKE_USERS = []

FILE_PICKER_CMD = "yazi --chooser-file={file_path}"
# FILE_PICKER_CMD = "ranger --choosefiles={file_path}"
# FILE_PICKER_CMD = "nnn -p {file_path}"

MAILCAP_FILE = os.path.expanduser("~/.config/mailcap")

# Enter on a text msg opens it with the mailcap handler. With False it does
# nothing, unless some lines of the msg are not shown: then it opens the text
# in VIEW_TEXT_CMD
OPEN_TEXT_MSGS = True

# open files in the background with DEFAULT_OPEN (xdg-open or open) instead of
# the mailcap handler: tg stays on screen
OPEN_DETACHED = False
# DEFAULT_OPEN = "xdg-open {file_path}"

# Enter on a file that isn't downloaded yet starts the download; with
# OPEN_DETACHED the file also opens once it's here
DOWNLOAD_ON_OPEN = False

DOWNLOAD_DIR = os.path.expanduser("~/Downloads/")  # copy file to this dir

# max cache size, checked at start and after downloads at most once an hour, least recently opened go first; None for no limit. "storage usage" in the ; palette shows it
CACHE_SIZE = "5GB"

# date shown between messages of different days, e.g. "%m/%d/%Y" or "%x" for your locale
DATE_FORMAT = "%d.%m.%Y"
TODAY_LABEL = "Today"  # e.g. "Hoy", "Сегодня"

# True draws that date in the middle of a line across the pane
DAY_LINE = False

# chat list dates by the age of the last msg: "today", "year" (this year) and
# "older" default to the formats below, "yesterday" is optional
CHAT_DATE_FORMATS = {"today": "%H:%M", "year": "%d %b", "older": "%d %b %y"}
# CHAT_DATE_FORMATS = {"yesterday": "yestd", "year": "%d%b", "older": "%b%y"}
# use the "year" format for last year's dates too when they are newer than
# this many days, e.g. 330
CHAT_DATE_RECENT_DAYS = 0

# title of the chat with yourself
SAVED_MESSAGES = "Saved Messages"

# True shows your own status above the msgs of that chat, as for other users:
# "online" or, with STAY_OFFLINE, when you were last seen
SAVED_MESSAGES_STATUS = False

# other titles for chats, by chat title or chat id; they show in the chat list,
# above the msgs and when finding a chat
CHAT_TITLES = {}  # e.g. {"Some Very Long Group Name": "work", -1001234567890: "news"}

# title above the chat list; an empty one also drops the unread chats count
CHATS_TITLE = "Chats"

# let others see "typing..." while you write a msg
NOTIFY_TYPING = True

# keep a keyboard layout for typing msgs apart from the one the keys of tg need:
# typing starts in the layout you typed in last time and DEFAULT_LAYOUT comes
# back after it. CMD_GET_LAYOUT prints the current layout, CMD_SET_LAYOUT sets
# {new_layout} (a shell command, or a list of arguments); all three are needed
DEFAULT_LAYOUT = None
CMD_GET_LAYOUT = None
CMD_SET_LAYOUT = None
# DEFAULT_LAYOUT = "0"  # sway
# CMD_GET_LAYOUT = "swaymsg -t get_inputs | jq -r '[.[] | select(.type == \"keyboard\")][0].xkb_active_layout_index'"
# CMD_SET_LAYOUT = "swaymsg input type:keyboard xkb_switch_layout {new_layout}"

# prompt for writing a msg, and a color (0-255) for the prompts of the input
# line, None leaves them uncolored
PROMPT = "❯ "
PROMPT_COLOR = None

# hooks run for the open chat: they get its last msgs as JSON on stdin and
# print {"type": "note", "msg_id": 123, "text": "..."} lines shown under msgs
HOOKS = [
    {
        "cmd": "~/.config/tg/hooks/tldr.py",
        "types": ["voice", "recording", "photo", "sticker"],
        "timeout": 600,
    },
]

# commands in ; (or on "key"): get the focused msg as JSON on stdin and $TG_MSG_TEXT;
# "background": False runs one in the terminal with the JSON in the file $TG_JSON
COMMANDS = [
    {"name": "show msg", "cmd": "~/.config/tg/commands/show-msg.sh", "key": "tm"},
]

# terminal title, None leaves it alone. TERMINAL_TITLE_UNREAD is used while
# something is unread: {unread} is the number of unread chats, {last_event} the
# newest unread message or reaction to yours ("Bob: hi", "Bob 👍 «msg»"), it goes
# away once read. An empty field drops with its separator, remove a field to hide it
TERMINAL_TITLE = "tg"
TERMINAL_TITLE_UNREAD = "tg • {unread} • {last_event:.40}"
# run a shell command with the title instead of setting the terminal's: the
# title is "$1", empty when tg quits
# TERMINAL_TITLE_CMD = 'tmux rename-window -t "$TMUX_PANE" "${1:-tg}"'

# show the chat list next to messages, toggle with z
CHAT_LIST_IN_MSGS = True

# show messages next to the chat list while browsing chats, False gives the
# chat list the whole screen
MSGS_IN_CHAT_LIST = True

# chat list width next to messages, in percent of the screen (0-80, 0 hides it)
CHAT_LIST_WIDTH = 25

# how msgs scroll: "smooth" scrolls only near the edges, "center" keeps the
# selected msg in the middle; "toggle msg scroll" in ; switches them
MSG_SCROLL = "smooth"

# line above unread msgs: its label ("" for a plain line) and color (None is cyan)
UNREAD_LABEL = "Unread"
UNREAD_COLOR = None

# show and open a chat at its first unread msg instead of the newest one; moving to a msg
# reads it and all msgs above it, and sending a msg reads the whole chat
OPEN_AT_UNREAD = False

# moving through msgs marks them read; with False a chat stays unread until you
# send a msg to it, press r on it in the chat list or run "read chat" from ;
# (bind it with MSG_KEYS, e.g. {"a": "read_chat"})
READ_ON_MOVE = True

# go offline right after a msg of yours is sent or you mark a chat read, so
# others see "last seen just now" instead of "online"
STAY_OFFLINE = False

# draw chats and msgs again every so many seconds, e.g. 60, so that times such
# as "last seen" stay right while nothing happens; None draws only when
# something happens or a key is pressed
REFRESH_SECONDS = None

# lines per chat in the chat list: 2 puts the preview under the title, 1 is compact
CHAT_ROWS = 2

# False drops the message preview: one line per chat with the date, one char for
# last seen (* online, s m h H d D w M y for how long ago, ? hidden, - none),
# the title and [unread count] (U your msg is not read yet, M muted); the title
# is reversed while someone is typing
CHAT_PREVIEW = True

# mark in front of the selected msg, and of the selected chat when CHAT_PREVIEW
# is off, e.g. "▶"
CURSOR_MARK = ""

# marks for the chat list and for the msgs when they are to differ: None is
# CURSOR_MARK, "" is no mark. A pane without a mark has no column for it, so
# with MSG_HEADER the headers start at the edge of the pane
CHAT_CURSOR_MARK = None
MSG_CURSOR_MARK = None

# color (0-255) of the titles above the chat list and the msgs
TITLE_COLOR = 6

# title above the msgs: {title} is the name of the chat, {status} is "online",
# "12 members", "typing..." and so on, e.g. "{title} ({status})". Other than
# with the default, a chat without a status shows what stands for {title} only
MSG_TITLE = "{title}: {status}"

# color (0-255) of that title around the name of the chat, e.g. 245 for a
# grey status; None is TITLE_COLOR and bold, as the name
MSG_TITLE_STATUS_COLOR = None

# status of a user who is not online, {ago} is "recently", "2 minutes ago",
# "last week" and so on; "{ago}" leaves out the words
MSG_TITLE_LAST_SEEN = "last seen {ago}"

# highlight of the selected chat/message: reverse, bold, underline, dim, standout,
# bg:N for a background color (0-255, e.g. "bg:236" for dark grey), or combined like "bg:236+bold".
# fg:N is the color of the text and the caption of the selected message, not
# of its header, quotes, code and the like, e.g. "bg:236+fg:255"
SELECTED_STYLE = "reverse"

# background color (0-255) of reactions under messages, None for no background
REACTION_BG = 238
# background of your own reactions
REACTION_MINE_BG = 24

# fzf command of all pickers (f, +, x, ng, ns)
FZF = "fzf --layout=reverse"

# extra fzf options of the bot button picker (x)
BUTTON_FZF_OPTS = (
    "--layout=reverse --border=rounded --prompt='number or search, Enter › '"
)

# collapse longer messages unless selected, None shows them in full
MSG_MAX_LINES = 10

# False keeps the selected msg collapsed as well: `l` shows it in full until
# `h` collapses it or another msg is selected, the next `l` opens it as usual.
# When the pane is too small for the msg, `l` shows its text or the caption
# of its file in VIEW_TEXT_CMD instead; Enter opens the file.
# `L` shows all msgs in full and `H` collapses them again, with either value
AUTO_EXPAND_SELECTED_MSG = True

# start every msg with a header: time, name, kind of the msg with its size,
# who it is forwarded from, and flags. The text follows on the same row when
# it fits and goes on one column deeper. No rows for days and for unread msgs:
# the time has the date, and unread msgs get the "new" flag of MSG_FLAGS.
# Calls are one dim row, like msgs about joining or pinning
MSG_HEADER = False

# keep the rows for days with MSG_HEADER. The time in a header is then
# "%H:%M" for a msg of any day, unless MSG_DATE_FORMATS says otherwise
MSG_HEADER_DAYS = False

# arrows that stand for names in a msg header: "outgoing" for your msgs in
# any chat, "incoming" for the other side of a private chat. These are the
# defaults, an empty one shows the name instead
MSG_ARROWS = {"incoming": "←", "outgoing": "→"}

# colors of the arrows, e.g. {"incoming": 4, "outgoing": 2}; an arrow
# without a color has the color of the name
MSG_ARROW_COLORS = {}

# strftime formats for the time in a msg header, these are the defaults
# without MSG_HEADER_DAYS
MSG_DATE_FORMATS = {
    "today": "%H:%M",
    "year": "%d%b %H:%M",
    "older": "%d%b%y %H:%M",
}

# names for kinds of msgs, e.g. {"photo": ""} leaves only the icon of a photo
MSG_KIND_LABELS = {}

# line above a forwarded msg that names who it is from, e.g.
# "Forwarded from {name}" or "↪ {name}"; empty shows no such line
FORWARDED_FROM = ""

# thumbnails of photos, videos, stickers and links, needs ffmpeg and a terminal that can
# draw them; IMAGE_ROWS is their biggest height in lines, the width follows
SHOW_IMAGES = True
IMAGE_ROWS = 10

# biggest height in lines of the photo in chat and user info, None is IMAGE_ROWS
PROFILE_IMAGE_ROWS = None

# False starts with the thumbnails in chats hidden, photos in chat and user
# info are still shown. "toggle images" in ; shows and hides the thumbnails
# (bind it with MSG_KEYS, e.g. {"^I": "toggle_images"}, which is also Tab).
# "bigger images" and "smaller images" in ; resize the thumbnails in chats
# till tg is closed, e.g. {"=": "bigger_images", "-": "smaller_images"}
CHAT_IMAGES = True

# reshape Arabic/Persian text for terminals without BiDi support (needs tg[rtl])
RTL_RESHAPE = False

# key aliases: pressing the key on the left acts as the key on the right
KEY_ALIASES = {"о": "j", "л": "k"}

# extra keys in the msgs pane: key -> command name from the ; palette
MSG_KEYS = {"t": "forward_msgs"}
```

### Mailcap file

Mailcap file is used for deciding how to open telegram files (docs, pics, voice notes, etc.). Path to the file can be overriden with `MAILCAP_FILE` in config file.

Example: `~/.mailcap`

```ini
# media
video/*; mpv "%s"
audio/ogg; mpv --speed=1.33 "%s"
audio/mpeg; mpv --no-video "%s"
image/*; qview "%s"

# text
text/html; w3m "%s"
text/html; open -a Firefox "%s"
text/plain; less "%s"

# fallback to vim
text/*; vim "%s"
```


## Keybindings

vi like keybindings are used in the project. Can be used commands like `4j` - 4 lines down.

For navigation arrow keys also can be used.

Press `?` or `;` in the chats or msgs pane to list every command with its key in fzf; Enter runs the picked one (`PALETTE_KEY` in the config changes `;`). To add key aliases, set `KEY_ALIASES` in the configuration.

### Chats:

- `j,k`: move up/down
- `J,K`: move 10 chats up/down
- `g`: go to top chat
- `l`: open msgs of the chat
- `i`, `a`: open the chat and write a msg (`a` keeps typing msgs one after another)
- `m`: mute/unmute current chat
- `p`: pin/unpin current chat
- `u`: mark read/unread
- `r`: read current chat and the reactions to your msgs in it (opening a chat reads its reactions too)
- `c`: show list of contacts
- `dd`: delete chat or remove history
- `Cg`: create new group chat
- `Cs`: create new secret chat
- `/`: search in chats
- `f`: find a loaded chat by name in `fzf` and go to it (also works in msgs)
- `Ctrl+L`: clear the screen and draw it again (also works in msgs)
- `?`, `;`: list every command and its key in `fzf`, Enter runs it

## Msgs:

- `j,k`: move up/down
- `J,K`: move 10 msgs up/down
- `G`: move to the last msg (at the bottom)
- `z`: show/hide the chat list
- `D`: download file
- `L`, `H`: show all msgs in full, collapse long msgs again
- `l`, `<Enter>`: if video, pics or audio then open app specified in mailcap file, for example:
  ```ini
  # Images
  image/png; qView "%s"
  audio/*; mpv "%s"
  ```
  if text, open in `less` (to view multiline msgs)
- `e`: edit your msg in the input line (multi-line msgs open in vim)
- `E`: edit your msg in vim
- `<space>`: select msg and jump one msg down (use for deletion or forwarding)
- `<ctrl+space>`: same as space but jumps one msg up
- `y`: yank (copy) selected msgs with <space> to internal buffer and copy current msg text or path to file to clipboard; `forward msgs` in `;` pastes them into the open chat
- `F`: forward selected msgs (or the current one) to a chat picked in `fzf`
- `P`: jump to the pinned msg (shown under the chat title), pick one in `fzf` when there are several
- `p`: jump to the newest pinned msg, then to older ones on each press
- `g`: go to a date: type `2026-12-24`, `24.12.2026`, `24.12` (the last one), or how long ago: `7d`, `10w`, `3M`, `1y`; selects the first msg of that day, or the closest msg when the day has none
- `pin msg` in `;`: pin the msg for everyone without notifying them, `pin msg for me` pins it only for you (private chats only); `pin msg` on a pinned msg unpins it for everyone
- `dd`: delete msg for everybody (multiple messages will be deleted if selected)
- `i`: type and send one message
- `a`: type messages one after another (input stays open after each send, Esc or empty Enter to stop)
- `I or A`: open vim to write long msg and send
- while typing: `Up`/`Down` go through your sent msgs in the chat, `Ctrl+W`/`Alt+D` delete a word back/forward, `Ctrl+U`/`Ctrl+K` delete to start/end, `Alt+B`/`Alt+F` move by word, ` :` picks an emoji and ` @` a group member in fzf; pasted text isn't sent until Enter
- `v`: record and send voice message
- `r,R`: reply to a current msg
- `S`: calls a file picker
- `sv`: send video
- `sa`: send audio
- `sp`: send picture
- `sd`: send document
- `o`: open the url in the msg, pick one in `fzf` when there are several
- `x`: press a bot button of the msg, choose it in `fzf` by its number or text, or with arrows, then Enter; bot buttons are drawn under the msg like reactions
- `+`: react to msg, choose an emoji in `fzf` (choose your reaction again to remove it)
- `w`: who reacted to msg, where Telegram tells it (private chats and not too big groups)
- `]`: next chat
- `[`: prev chat
- `u`: show user info (username, bio, phone, etc.)
- `c`: show chat info (e.g. secret chat encryption key, chat id, state, etc.)
- `?`, `;`: list every command and its key in `fzf`, Enter runs it
- `!`: open msg with custom cmd

## Publish

Run task to automatically increase version and release (https://taskfile.dev):

```sh
task release
```
