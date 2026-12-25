# Personal build of https://github.com/paul-nameless/tg from this checkout.
#
# tg pins python-telegram to one exact version and relies on the TDLib bundled
# in its wheel, so python-telegram and its dependencies are installed from PyPI
# into the private directory /usr/lib/$pkgname rather than taken from system
# packages: no python-telegram or tdlib package is needed.
#
# Build and install from the repository root: makepkg -si

pkgname=telegram-tg-galicarnax
pkgver=0.34.0.r18.617a669
pkgrel=1
pkgdesc="Terminal Telegram client (personal fork of paul-nameless/tg)"
arch=('x86_64')
url="https://github.com/paul-nameless/tg"
license=('Unlicense')
depends=('python')
makedepends=('git' 'python-pip')
optdepends=(
	'fzf: command palette, finding chats, reactions, picking users, urls and emoji'
	'ffmpeg: record voice msgs, upload videos, play voice and audio in the background'
	'libnotify: notifications with notify-send, see NOTIFY_CMD in the config'
	'xdg-utils: open files and links with xdg-open'
	'wl-clipboard: copy msgs on Wayland'
	'xclip: copy msgs on X11'
	'yazi: choose files to send'
	'ranger: choose files to send'
	'nnn: choose files to send'
)
provides=('telegram-tg')
conflicts=('telegram-tg' 'telegram-tg-git')
# the TDLib inside the python-telegram wheel is prebuilt: leave it as it is
options=('!strip' '!debug')
source=()

_dest="/usr/lib/$pkgname"

pkgver() {
	cd "$startdir"
	git describe --long --tags | sed 's/\([^-]*-\)g/r\1/;s/-/./g;s/^v//'
}

build() {
	cd "$startdir"
	rm -rf "$srcdir/wheels"
	pip wheel --disable-pip-version-check --wheel-dir "$srcdir/wheels" .
}

package() {
	cd "$startdir"
	pip install --disable-pip-version-check --no-index --no-compile \
		--no-warn-script-location --root-user-action=ignore --find-links "$srcdir/wheels" \
		--target "$pkgdir$_dest" tg
	rm -rf "$pkgdir$_dest/bin"
	python -m compileall -q -d "$_dest" "$pkgdir$_dest"

	install -Dm755 /dev/stdin "$pkgdir/usr/bin/tg" <<-LAUNCHER
		#!/usr/bin/python
		import sys

		sys.path.insert(0, "$_dest")

		from tg.__main__ import main

		if __name__ == "__main__":
		    sys.exit(main())
	LAUNCHER
	install -Dm644 UNLICENSE "$pkgdir/usr/share/licenses/$pkgname/UNLICENSE"
}
