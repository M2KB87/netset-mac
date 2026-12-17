#!/bin/sh
# sudo's backup password box for NetSet, used only when Touch ID can't be (lid closed, screen sharing).
exec /usr/bin/osascript -e 'text returned of (display dialog "NetSet wants to change your wired network. Enter your Mac password:" default answer "" with hidden answer with title "NetSet" with icon caution)'
