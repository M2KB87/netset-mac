#!/usr/bin/env python3
"""JSON bridge for the NetSet menu bar app: one command in, one JSON line out.

    backend.py status | set <range or address> [mask] | dhcp | find
               | save <range or address> <mask or ""> <name or ""> | remove <number from 0>

The app runs set, dhcp and find as admin through sudo (Touch ID, or a password box).
save and remove change the person's own presets file, so they never run as admin.
"""

import json
import sys
from pathlib import Path

import network as net
import presets

APP_ROOT = Path(__file__).resolve().parent


def summary(mac, port):
    s = net.status(mac, port)
    return {"name": s["name"], "device": s["device"], "method": s["method"], "router": s["router"],
            "ips": [{"ip": ip, "mask": mask} for ip, mask in s["ips"]],
            "range": net.range_of(s["ips"][0][0]) if s["ips"] else None}


def preset_list(saved, status=None):
    method = status["method"] if status else ""
    ips = [ip["ip"] for ip in status["ips"]] if status else []
    return [{"target": p["target"], "mask": p["mask"], "name": p["name"], "label": presets.label(p),
             "current": presets.is_current(p, method, ips)} for p in saved]


def handle(args):
    mac = net.Mac()
    command = args[0] if args else "status"
    if command == "save" and len(args) == 4:
        return {"presets": preset_list(presets.add(APP_ROOT, args[1], args[2], args[3]))}
    if command == "remove" and len(args) == 2 and args[1].isdigit():
        return {"presets": preset_list(presets.remove(APP_ROOT, int(args[1])))}
    ports = net.wired_ports(mac)
    if not ports:
        if command == "status":
            return {"status": None, "presets": preset_list(presets.load(APP_ROOT)),
                    "error": "No wired network port is plugged in."}
        raise net.NetError("No wired network port is plugged in.")
    port = ports[0]

    if command == "status":
        status = summary(mac, port)
        return {"status": status, "presets": preset_list(presets.load(APP_ROOT), status)}
    if command == "set" and len(args) in (2, 3):
        ip, mask = net.choose_address(mac, port, args[1], args[2] if len(args) == 3 else None,
                                       presets.first_host(APP_ROOT))
        net.set_manual(mac, port, ip, mask)
        if ip not in net.wait_for_address(mac, port, ip):
            raise net.NetError(f"macOS didn't take {ip}.")
        return {"status": summary(mac, port)}
    if command == "dhcp":
        net.set_dhcp(mac, port)
        net.wait_for_address(mac, port)
        return {"status": summary(mac, port)}
    if command == "find":
        mine = {net.range_of(ip) for ip, _ in port["ips"]}
        return {"found": [{"range": r, "label": net.range_label(net.parse_range(r)), "count": n,
                           "mine": r in mine} for r, n in net.listen(mac, port)]}
    raise net.NetError("Unknown request.")


if __name__ == "__main__":
    try:
        result = handle(sys.argv[1:])
    except net.NetError as e:
        result = {"error": str(e)}
    except Exception as e:   # always answer in JSON so the app can show it
        result = {"error": f"Unexpected problem: {e}"}
    print(json.dumps(result))
