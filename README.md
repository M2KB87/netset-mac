# NetSet for Mac

Changes your Mac's wired (Ethernet) port to the IP address you need in one click, so you can talk
to gear on a show network, then puts it back to automatic (DHCP) when you're done. Wi-Fi is left
alone, so you keep the internet.

macOS 13 or later, Apple Silicon or Intel. Needs Python 3, which macOS offers to install the first
time it's needed (Apple's command line tools).

## Install the menu bar app

1. Download **NetSet.zip** from the [latest release](../../releases/latest) and open it.
2. Drag **NetSet** into your Applications folder and open it.
3. macOS will say it can't check the app (it isn't from the App Store). Click **Done**, then go to
   **System Settings > Privacy & Security**, scroll down, and click **Open Anyway** next to NetSet.
   You only do this once.
4. A network icon appears in the menu bar. To start it with your Mac, tick **Open at login** in its menu.

## Using it

Click the network icon in the menu bar:

- **A range** (like 192.168.0.x): finds a free address in that range and sets it.
- **DHCP (automatic)**: back to normal.
- **Find gear on the cable…**: listens for 5 seconds and lists the ranges the gear on the cable is using.
- **Other address…**: type an exact address (like 192.168.0.50) or a range (like 10.0.5).

Each change asks for your Mac password, or for Touch ID if you've turned it on (below).

Good to know:
- "Free" means nothing answered on that address, so gear that ignores ping still counts as taken.
- Addresses start at .200 in each range.
- Manual addresses get no router, so Wi-Fi keeps the internet.
- With more than one wired port plugged in, the first one in macOS's network order is used.

## Touch ID instead of a password (optional)

Turns on Touch ID for admin prompts in NetSet and in Terminal. Download the code (green **Code**
button > **Download ZIP**), open Terminal in that folder, and run:

```
python3 netset.py touchid
```

Enter your password once. To undo later: `sudo rm /etc/pam.d/sudo_local`.

## Terminal command

The same features without the menu bar app. From the code folder:

```
python3 netset.py                  menu: your ranges, DHCP, find
python3 netset.py 192.168.0        free address in that range
python3 netset.py 192.168.0.50     that exact address (add a mask after it if needed)
python3 netset.py dhcp             back to automatic
python3 netset.py find             listen 5 seconds, list ranges in use, pick one
python3 netset.py show             what you have now
--dry-run                          show what it would do, change nothing
```

To type just `netset` from anywhere: `sudo ln -s "$PWD/netset.py" /usr/local/bin/netset`.
Or double-click `Network.command` for the menu.

## Your own ranges

Copy `.env.example` to `.env` and change `RANGES` (in menu order) and `FIRST_HOST` (where to start
looking for a free address). The Terminal command reads it straight away; for the menu bar app,
build it yourself (below) so it picks the file up.

## Build it yourself

Needs Apple's command line tools (`xcode-select --install`). From the code folder:

```
./build.sh --install     build and put NetSet in ~/Applications (no security step needed)
./build.sh --release     build build/NetSet.zip to hand out
```

- `app/main.swift` is only the menu; `backend.py` does the work and answers in JSON.
- Admin prompts go through `sudo`, so Touch ID works; `app/askpass.sh` is the password box when it can't.
- App icon: `app/icon/NetSet.icns`, drawn by `app/icon/make_icon.swift` (makes a PNG; turn it into .icns with `iconutil`).
- Tests: `python3 -m unittest discover tests`
