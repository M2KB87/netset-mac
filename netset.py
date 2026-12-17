#!/usr/bin/env python3
"""netset: change the wired port's IP in one step.

    netset                  menu
    netset 192.168.0        free address in that range
    netset 192.168.0.50     that exact address (add a mask after it if needed)
    netset dhcp             back to automatic
    netset find             listen on the cable and list the ranges in use
    netset show             what you have now
    netset presets          your presets (the menu's list)
    netset save 10.0.5 --name "Barco E2"   add a preset (a range or address, mask optional)
    netset remove 2         remove preset 2 (no number: pick from the list)
    netset touchid          turn on Touch ID for admin prompts (once)
Add --dry-run to see what it would do without changing anything.
"""

import re
import subprocess
import sys
from pathlib import Path

import network as net
import presets

APP_ROOT = Path(__file__).resolve().parent


def pick_port(mac):
    ports = net.wired_ports(mac)
    if not ports:
        raise net.NetError("No wired network port is plugged in.")
    if len(ports) == 1:
        return ports[0]
    for i, p in enumerate(ports, 1):
        print(f"  {i}) {p['name']} ({p['device']})")
    choice = input("Which port? ").strip()
    if not choice.isdigit() or not 1 <= int(choice) <= len(ports):
        raise net.NetError("No port picked. Nothing changed.")
    return ports[int(choice) - 1]


def describe(mac, port):
    s = net.status(mac, port)
    ips = ", ".join(f"{ip} / {mask}" for ip, mask in s["ips"]) or "no address yet"
    note = " (no DHCP server answered)" if s["method"] == "DHCP" and ips.startswith("169.254.") else ""
    router = f", router {s['router']}" if s["router"] else ""
    return f"{s['name']} ({s['device']}): {ips}, {s['method']}{router}{note}"


def go_dhcp(mac, port):
    mac.authorize()
    net.set_dhcp(mac, port)
    if mac.dry_run:
        return
    print("Waiting for an address…")
    net.wait_for_address(mac, port)
    print("Now: " + describe(mac, port))


def go_address(mac, port, target, mask=None):
    """target is a range like 192.168.0 or a full address."""
    mac.authorize()
    if target.count(".") != 3:
        print(f"Looking for a free address in {net.range_label(net.parse_range(target))}…")
    ip, mask = net.choose_address(mac, port, target, mask, presets.first_host(APP_ROOT))
    net.set_manual(mac, port, ip, mask)
    if mac.dry_run:
        return print(f"Would set {ip} / {mask}")
    if ip not in net.wait_for_address(mac, port, ip):
        raise net.NetError("macOS didn't take the new address. Now: " + describe(mac, port))
    print(f"Now: {describe(mac, port)}")


def go_find(mac, port):
    mac.authorize()
    print("Listening on the cable for 5 seconds…")
    found = net.listen(mac, port)
    if not found:
        print("Heard nothing. Quiet gear may need a longer listen; try again or use a known range.")
        return None
    mine = {net.range_of(ip) for ip, _ in port["ips"]}
    for i, (rng, count) in enumerate(found, 1):
        print(f"  {i}) {net.range_label(net.parse_range(rng))}  ({count} device{'s' if count > 1 else ''})"
              + ("  ← you're on this one" if rng in mine else ""))
    choice = input("Pick one to join (Enter to stop): ").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(found):
        go_address(mac, port, found[int(choice) - 1][0])


def touch_id(mac):
    local, template = Path("/etc/pam.d/sudo_local"), Path("/etc/pam.d/sudo_local.template")
    if local.exists():
        on = re.search(r"^\s*auth\s+sufficient\s+pam_tid\.so", local.read_text(), re.M)
        print("Touch ID is already on." if on else
              f"{local} already exists, so it wasn't changed. Add this line at its top:\n"
              "auth       sufficient     pam_tid.so")
        return
    text = re.sub(r"^#(auth\s+sufficient\s+pam_tid\.so)", r"\1", template.read_text(), flags=re.M)
    if "\nauth" not in text:
        raise net.NetError("Apple's template looks different from expected. Nothing changed.")
    print("Turning on Touch ID for admin prompts in Terminal. Enter your password this one time.")
    if mac.dry_run:
        return print(f"would write {local}:\n{text}")
    if subprocess.run(["sudo", "tee", str(local)], input=text, text=True,
                      stdout=subprocess.DEVNULL).returncode:
        raise net.NetError("Couldn't write the setting.")
    print("✓ Done. Open a new Terminal window and admin prompts will use Touch ID.")


def show_presets():
    saved = presets.load(APP_ROOT)
    if not saved:
        print("No presets. Add one: netset save 192.168.0 --name \"Some name\"")
    for i, p in enumerate(saved, 1):
        print(f"  {i}) {presets.label(p)}")
    return saved


def save_preset(args):
    name = ""
    if "--name" in args:
        i = args.index("--name")
        name, args = " ".join(args[i + 1:]), args[:i]
    if not 1 <= len(args) <= 2:
        raise net.NetError('Use: netset save <range or address> [mask] [--name "Some name"]')
    presets.add(APP_ROOT, args[0], args[1] if len(args) == 2 else "", name)
    print("✓ Saved. Your presets:")
    show_presets()


def remove_preset(args):
    if not args:
        if not show_presets():
            return
        args = [input("Number to remove (Enter to stop): ").strip()]
        if not args[0]:
            return
    if not args[0].isdigit():
        raise net.NetError("Give the preset's number, like: netset remove 2")
    presets.remove(APP_ROOT, int(args[0]) - 1)
    print("✓ Removed. Your presets:")
    show_presets()


def menu(mac, port):
    print("Now: " + describe(mac, port) + "\n")
    options = [(presets.label(p), lambda p=p: go_address(mac, port, p["target"], p["mask"] or None))
               for p in presets.load(APP_ROOT)]
    options += [("DHCP (automatic)", lambda: go_dhcp(mac, port)),
                ("Find ranges on the cable", lambda: go_find(mac, port))]
    for i, (label, _) in enumerate(options, 1):
        print(f"  {i}) {label}")
    choice = input("\nPick a number, or type a range or address (Enter to quit): ").strip()
    if not choice:
        return
    if choice.isdigit() and 1 <= int(choice) <= len(options):
        return options[int(choice) - 1][1]()
    go_address(mac, port, choice)


def main(args):
    dry_run = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    mac = net.Mac(dry_run, report=print)
    if args[:1] in (["-h"], ["--help"], ["help"]):
        return print(__doc__)
    if args[:1] == ["touchid"]:
        return touch_id(mac)
    if args[:1] == ["presets"]:
        return show_presets()
    if args[:1] == ["save"]:
        return save_preset(args[1:])
    if args[:1] == ["remove"]:
        return remove_preset(args[1:])
    port = pick_port(mac)
    if not args:
        return menu(mac, port)
    word = args[0].lower()
    if word == "show":
        print(describe(mac, port))
    elif word == "dhcp":
        go_dhcp(mac, port)
    elif word == "find":
        go_find(mac, port)
    else:
        go_address(mac, port, args[0], args[1] if len(args) > 1 else None)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except net.NetError as e:
        sys.exit(f"✗ {e}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped. Nothing more was changed.")
