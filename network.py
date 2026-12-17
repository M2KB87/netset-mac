"""Changes the Mac's wired network port. macOS only. No menus or printing here.

Commands that need admin rights go through `sudo` (Touch ID once it's turned on).
"""

import ipaddress
import re
import subprocess
import time
from collections import Counter

SKIP_PORTS = ("Wi-Fi", "Thunderbolt Bridge", "iPhone USB", "Bluetooth PAN")


class NetError(Exception):
    """A problem worth showing to the user as is."""


class Mac:
    """Runs commands. With dry_run, admin commands are only reported."""

    def __init__(self, dry_run=False, report=lambda text: None):
        self.dry_run, self.report = dry_run, report

    def run(self, *cmd, sudo=False, check=True, timeout=60):
        if sudo and self.dry_run:
            self.report("would run: sudo " + " ".join(f'"{c}"' if " " in c or not c else c for c in cmd))
            return ""
        try:
            done = subprocess.run((["sudo"] if sudo else []) + list(cmd),
                                  capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise NetError(f"{cmd[0]} took too long.")
        if check and done.returncode:
            raise NetError((done.stderr or done.stdout).strip() or f"{cmd[0]} failed.")
        return done.stdout

    def authorize(self):
        """Ask for Touch ID or the password once, up front. sudo then remembers it for a few minutes."""
        if not self.dry_run and subprocess.run(["sudo", "-v"]).returncode:
            raise NetError("Admin rights are needed to change the network.")


# ----- Ranges -----

def parse_range(text):
    """"192.168.0" -> 192.168.0.0/24, "169.254" -> 169.254.0.0/16."""
    parts = text.strip().rstrip(".").split(".")
    if parts[:2] == ["169", "254"]:
        parts = parts[:2]   # link-local is always one big range
    if len(parts) != 3 and parts != ["169", "254"] \
            or not all(p.isdigit() and int(p) < 256 for p in parts):
        raise NetError(f'"{text}" isn\'t a range. Use the first three numbers, like 192.168.0 (or 169.254).')
    padded = parts + ["0"] * (4 - len(parts))
    return ipaddress.ip_network(".".join(padded) + f"/{8 * len(parts)}")


def check_mask(text):
    try:
        return str(ipaddress.ip_network(f"0.0.0.0/{text}").netmask)
    except ValueError:
        raise NetError(f'"{text}" isn\'t a subnet mask, like 255.255.255.0.')


def range_label(network):
    return ".".join(str(network.network_address).split(".")[:network.prefixlen // 8]) + \
        ".x" * (4 - network.prefixlen // 8)


def candidates(network, first_host=200):
    """Addresses to try, high first (gear usually sits low). In a /16, the x.x.100.y block."""
    base = network.network_address + (100 * 256 if network.prefixlen == 16 else 0)
    order = list(range(first_host, 255)) + list(range(100, first_host)) + list(range(2, 100))
    return [base + n for n in order if 0 < n < 255]


# ----- Reading the current setup -----

def parse_service_order(text):
    """networksetup -listnetworkserviceorder -> [{name, port, device, enabled}] in order."""
    services = []
    for match in re.finditer(r"\((\d+|\*)\) (.+)\n\(Hardware Port: (.*?), Device: (.*?)\)", text):
        services.append({"name": match.group(2).strip(), "port": match.group(3),
                         "device": match.group(4), "enabled": match.group(1) != "*"})
    return services


def parse_ifconfig(text):
    """ifconfig <device> -> {"active": bool, "ips": [(ip, mask)]}."""
    ips = [(ip, str(ipaddress.ip_address(int(mask, 16))))
           for ip, mask in re.findall(r"\binet (\d+\.\d+\.\d+\.\d+) netmask 0x([0-9a-f]+)", text)]
    return {"active": "status: active" in text, "ips": ips}


def parse_info(text):
    """networksetup -getinfo -> {"method": "DHCP" | "Manual" | ..., "router": ...}."""
    info = {"method": text.split(" Configuration")[0].strip() if " Configuration" in text else "Unknown"}
    for key, label in (("ip", "IP address"), ("mask", "Subnet mask"), ("router", "Router")):
        match = re.search(rf"^{label}: (.*)$", text, re.M)
        value = match.group(1).strip() if match else ""
        info[key] = "" if value in ("(null)", "none") else value
    return info


def wired_ports(mac):
    """Plugged-in wired ports, each with the service macOS uses for it (the first enabled one)."""
    ports, seen = [], set()
    for s in parse_service_order(mac.run("networksetup", "-listnetworkserviceorder")):
        if not s["enabled"] or s["port"] in SKIP_PORTS or not s["device"].startswith("en") \
                or s["device"] in seen:
            continue
        seen.add(s["device"])
        state = parse_ifconfig(mac.run("ifconfig", s["device"], check=False))
        if state["active"]:
            ports.append({**s, **state})
    return ports


def status(mac, port):
    info = parse_info(mac.run("networksetup", "-getinfo", port["name"]))
    state = parse_ifconfig(mac.run("ifconfig", port["device"], check=False))
    return {**port, **state, "method": info["method"], "router": info["router"]}


# ----- Finding a free address -----

def in_use(mac, device, ips):
    """Which of these addresses answer on the cable. Uses ARP, so it sees gear that ignores ping."""
    temp_routes = []
    for ip in ips:
        # Off this Mac's current network, point the address at the cable for a moment.
        if "gateway:" in mac.run("route", "-n", "get", ip, check=False):
            mac.run("route", "-n", "add", "-host", ip, "-interface", device, sudo=True, check=False)
            temp_routes.append(ip)
        mac.run("arp", "-d", ip, sudo=True, check=False)
    try:
        pings = [subprocess.Popen(["ping", "-c", "1", "-t", "1", ip],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for ip in ips]
        for p in pings:
            p.wait()
        return {ip for ip in ips if re.search(r" at [0-9a-f:]+ ", mac.run("arp", "-n", ip, check=False))}
    finally:
        for ip in temp_routes:
            mac.run("route", "-n", "delete", "-host", ip, "-interface", device, sudo=True, check=False)


def find_free(mac, port, network, first_host=200, batch=8):
    mine = {ip for ip, _ in port["ips"]}
    todo = [str(ip) for ip in candidates(network, first_host) if str(ip) not in mine]
    for start in range(0, min(len(todo), 64), batch):
        group = todo[start:start + batch]
        busy = set() if mac.dry_run else in_use(mac, port["device"], group)
        free = [ip for ip in group if ip not in busy]
        if free:
            return free[0]
    raise NetError(f"Couldn't find a free address in {network}.")


def range_of(ip):
    """The range an address is in, like "192.168.0" or "169.254"."""
    return "169.254" if ip.startswith("169.254.") else ip.rsplit(".", 1)[0]


def choose_address(mac, port, target, mask=None, first_host=200):
    """target is a range (192.168.0) or an exact address. Returns (ip, mask)."""
    mask = check_mask(mask) if mask else None
    if target.count(".") == 3:
        try:
            ip = str(ipaddress.ip_address(target))
        except ValueError:
            raise NetError(f'"{target}" isn\'t an IP address.')
        network = parse_range(ip.rsplit(".", 1)[0])
        if not mac.dry_run and ip in in_use(mac, port["device"], [ip]):
            raise NetError(f"Something on the cable is already using {ip}. Nothing changed.")
    else:
        network = parse_range(target)
        ip = find_free(mac, port, network, first_host)
    return ip, mask or str(network.netmask)


# ----- Changing it -----

def set_manual(mac, port, ip, mask):
    mac.run("networksetup", "-setmanual", port["name"], ip, mask, "", sudo=True)


def set_dhcp(mac, port):
    mac.run("networksetup", "-setdhcp", port["name"], sudo=True)


def wait_for_address(mac, port, want=None, seconds=15):
    """Wait until the port has `want` (or any address, for DHCP)."""
    deadline = time.time() + seconds
    while True:
        ips = [ip for ip, _ in parse_ifconfig(mac.run("ifconfig", port["device"], check=False))["ips"]]
        if (want in ips) if want else ips and not ips[0].startswith("169.254."):
            return ips
        if time.time() > deadline:
            return ips
        time.sleep(0.5)


# ----- Listening for gear -----

def parse_traffic(text):
    """tcpdump lines -> addresses that sent something."""
    seen = []
    for line in text.splitlines():
        match = re.search(r"tell (\d+\.\d+\.\d+\.\d+)", line) or \
            re.search(r"ARP, Reply (\d+\.\d+\.\d+\.\d+) is-at", line) or \
            re.search(r"\bIP (\d+\.\d+\.\d+\.\d+)(?:\.\d+)? >", line)
        if match:
            seen.append(match.group(1))
    return seen


def group_ranges(addresses, mine=()):
    """Addresses -> [(range text, device count)], busiest first. Skips this Mac's own."""
    counts = Counter()
    for ip in set(addresses) - set(mine):
        address = ipaddress.ip_address(ip)
        if address.is_multicast or address.is_unspecified or ip.endswith(".255"):
            continue
        parts = ip.split(".")
        counts["169.254" if ip.startswith("169.254.") else ".".join(parts[:3])] += 1
    return counts.most_common()


def listen(mac, port, seconds=5):
    """Watch the cable briefly and report which ranges devices are using."""
    if mac.dry_run:
        mac.report(f"would run: sudo tcpdump -i {port['device']} for {seconds} seconds")
        return []
    sniff = subprocess.Popen(["sudo", "tcpdump", "-i", port["device"], "-n", "-l", "-p", "not ip6"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    time.sleep(seconds)
    sniff.terminate()
    out, _ = sniff.communicate(timeout=5)
    return group_ranges(parse_traffic(out), [ip for ip, _ in port["ips"]])
