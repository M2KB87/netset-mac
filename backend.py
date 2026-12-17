#!/usr/bin/env python3
"""JSON bridge for the NetSet menu bar app: one command in, one JSON line out.

    backend.py status | set <range or address> [mask] | dhcp | find

The app runs set, dhcp and find as admin through sudo (Touch ID, or a password box).
"""

import json
import sys
from pathlib import Path

import network as net


def settings():
    values = {"RANGES": "192.168.0,169.254,192.168.100", "FIRST_HOST": "200"}
    env = Path(__file__).resolve().parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                values[key.strip()] = value.strip()
    return [r.strip() for r in values["RANGES"].split(",") if r.strip()], int(values["FIRST_HOST"])


def summary(mac, port):
    s = net.status(mac, port)
    return {"name": s["name"], "device": s["device"], "method": s["method"], "router": s["router"],
            "ips": [{"ip": ip, "mask": mask} for ip, mask in s["ips"]],
            "range": net.range_of(s["ips"][0][0]) if s["ips"] else None}


def handle(args):
    mac = net.Mac()
    ranges, first_host = settings()
    command = args[0] if args else "status"
    ports = net.wired_ports(mac)
    if not ports:
        if command == "status":
            return {"status": None, "ranges": [], "error": "No wired network port is plugged in."}
        raise net.NetError("No wired network port is plugged in.")
    port = ports[0]

    if command == "status":
        return {"status": summary(mac, port),
                "ranges": [{"range": r, "label": net.range_label(net.parse_range(r))} for r in ranges]}
    if command == "set" and len(args) in (2, 3):
        ip, mask = net.choose_address(mac, port, args[1], args[2] if len(args) == 3 else None, first_host)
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
