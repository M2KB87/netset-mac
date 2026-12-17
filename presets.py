"""Presets: the ranges and addresses that show in NetSet's menu, saved per person.

Kept in ~/Library/Application Support/NetSet/presets.json, so they survive app updates and are
shared by the menu bar app and the Terminal command. Until someone saves or removes one, the list is
RANGES from .env (or the built-in defaults).

A preset is {"target": "192.168.0" or "192.168.0.50", "mask": "" or "255.255.0.0", "name": ""}.
"""

import json
import os
import ipaddress
from pathlib import Path

import network as net

DEFAULTS = {"RANGES": "192.168.0,169.254,192.168.100", "FIRST_HOST": "200"}


def store_path():
    custom = os.environ.get("NETSET_PRESETS")
    return Path(custom) if custom else Path.home() / "Library" / "Application Support" / "NetSet" / "presets.json"


def read_env(app_root):
    values = dict(DEFAULTS)
    env = Path(app_root) / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                values[key.strip()] = value.strip()
    return values


def first_host(app_root):
    return int(read_env(app_root)["FIRST_HOST"])


def clean(target, mask=""):
    """Checks a preset and tidies it: "192.168.0." -> "192.168.0", "169.254.3" -> "169.254"."""
    target, mask = target.strip().rstrip("."), (mask or "").strip()
    if target.count(".") == 3:
        try:
            target = str(ipaddress.ip_address(target))
        except ValueError:
            raise net.NetError(f'"{target}" isn\'t an IP address.')
    else:
        network = net.parse_range(target)
        target = ".".join(str(network.network_address).split(".")[:network.prefixlen // 8])
    return target, net.check_mask(mask) if mask else ""


def load(app_root, path=None):
    path = path or store_path()
    if not path.exists():
        ranges = [r.strip() for r in read_env(app_root)["RANGES"].split(",") if r.strip()]
        return [{"target": r, "mask": "", "name": ""} for r in ranges]
    try:
        data = json.loads(path.read_text())
    except ValueError:
        raise net.NetError(f"The presets file is damaged: {path}. Delete it to go back to the default ranges.")
    return [{"target": str(p["target"]), "mask": str(p.get("mask") or ""), "name": str(p.get("name") or "")}
            for p in data if isinstance(p, dict) and p.get("target")]


def save_all(presets, path=None):
    path = path or store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(presets, indent=2) + "\n")
    temp.replace(path)


def add(app_root, target, mask="", name="", path=None):
    """Adds a preset at the end. Saving one that's already there just updates its name."""
    target, mask = clean(target, mask)
    presets = load(app_root, path)
    for p in presets:
        if p["target"] == target and p["mask"] == mask:
            p["name"] = name.strip() or p["name"]
            break
    else:
        presets.append({"target": target, "mask": mask, "name": name.strip()})
    save_all(presets, path)
    return presets


def remove(app_root, index, path=None):
    """index counts from 0."""
    presets = load(app_root, path)
    if not 0 <= index < len(presets):
        raise net.NetError("There's no preset with that number.")
    presets.pop(index)
    save_all(presets, path)
    return presets


def label(preset):
    """What the menu shows: "Barco E2  (192.168.0.x)" or just "192.168.0.x"."""
    target = preset["target"]
    where = target if target.count(".") == 3 else net.range_label(net.parse_range(target))
    if preset["mask"]:
        where += f" / {preset['mask']}"
    return f"{preset['name']}  ({where})" if preset["name"] else where


def is_current(preset, method, ips):
    """True when the port is set by hand to this preset's address or range."""
    if method != "Manual" or not ips:
        return False
    if preset["target"].count(".") == 3:
        return preset["target"] in ips
    return net.range_of(ips[0]) == preset["target"]
