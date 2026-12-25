import logging
import shlex
import subprocess
from collections.abc import Generator
from contextlib import contextmanager

from tg import config

log = logging.getLogger(__name__)

TIMEOUT = 2


def enabled() -> bool:
    return (
        config.DEFAULT_LAYOUT is not None
        and bool(config.CMD_GET_LAYOUT)
        and bool(config.CMD_SET_LAYOUT)
    )


def get_layout() -> str | None:
    try:
        proc = subprocess.run(
            config.CMD_GET_LAYOUT or "",
            shell=True,
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        log.exception("CMD_GET_LAYOUT failed")
        return None
    if proc.returncode:
        log.warning("CMD_GET_LAYOUT exited with %s", proc.returncode)
        return None
    return proc.stdout.strip() or None


def set_layout(layout: str) -> None:
    cmd = config.CMD_SET_LAYOUT or ""
    args: str | list[str]
    if isinstance(cmd, str):
        args = cmd.replace("{new_layout}", shlex.quote(layout))
    else:
        args = [str(part).replace("{new_layout}", layout) for part in cmd]
    try:
        subprocess.run(
            args,
            shell=isinstance(args, str),
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        log.exception("CMD_SET_LAYOUT failed")


class Keyboard:
    """Keeps the layout you type msgs in apart from DEFAULT_LAYOUT, the one
    the keys of tg need"""

    def __init__(self) -> None:
        self.layout: str | None = None
        self.depth = 0

    @contextmanager
    def typing(self) -> Generator[None]:
        default = str(config.DEFAULT_LAYOUT)
        outer = not self.depth and enabled()
        self.depth += 1
        try:
            if outer and self.layout not in (None, default):
                set_layout(self.layout or default)
            yield
        finally:
            self.depth -= 1
            if outer and (current := get_layout()):
                self.layout = current
                if current != default:
                    set_layout(default)


keyboard = Keyboard()
