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

- **A preset** (like 192.168.0.x): finds a free address in that range and sets it. A tick shows the one you're on.
- **DHCP (automatic)**: back to normal.
- **Find gear on the cable…**: listens for 5 seconds and lists the ranges the gear on the cable is using.
- **Other address…**: type an exact address (like 192.168.0.50) or a range (like 10.0.5).
- **Remove a preset**: takes one out of the menu.

Each change asks for your Mac password, or for Touch ID if you've turned it on (below).

Good to know:
- "Free" means nothing answered on that address, so gear that ignores ping still counts as taken.
- Addresses start at .200 in each range.
- Manual addresses get no router, so Wi-Fi keeps the internet.
- With more than one wired port plugged in, the first one in macOS's network order is used.

## Presets

The menu starts with three: 192.168.0.x, 169.254.x.x and 192.168.100.x. To add your own, use
**Other address…** or **Find gear on the cable…** and tick **Save as preset in the menu** (or just
type a preset name, like "Barco E2"). It's saved once the address is set.

Presets are yours alone and survive updates: they live in
`~/Library/Application Support/NetSet/presets.json`. To start over, delete that file.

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
python3 netset.py presets          your presets
python3 netset.py save 10.0.5 --name "Barco E2"   add a preset (range or address, mask optional)
python3 netset.py remove 2         remove preset 2 (no number: pick from the list)
--dry-run                          show what it would do, change nothing
```

To type just `netset` from anywhere: `sudo ln -s "$PWD/netset.py" /usr/local/bin/netset`.
Or double-click `Network.command` for the menu.

## Starting presets for a build

To hand out a build with different starting presets, copy `.env.example` to `.env` and change
`RANGES` (in menu order) and `FIRST_HOST` (where to start looking for a free address), then build
it (below). People who have already saved or removed a preset keep their own list.

## Build it yourself

Needs Apple's command line tools (`xcode-select --install`). From the code folder:

```
./build.sh --install     build and put NetSet in ~/Applications (no security step needed)
./build.sh --release     build build/NetSet.zip to hand out
```

- `app/main.swift` is only the menu; `backend.py` does the work and answers in JSON.
- `presets.py` keeps the presets; `network.py` changes the network.
- Admin prompts go through `sudo`, so Touch ID works; `app/askpass.sh` is the password box when it can't.
- App icon: `app/icon/NetSet.icns`, drawn by `app/icon/make_icon.swift` (makes a PNG; turn it into .icns with `iconutil`).
- Tests: `python3 -m unittest discover tests`
