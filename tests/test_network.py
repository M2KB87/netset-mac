"""Run from the app folder:  python3 -m unittest discover tests  (changes nothing on the Mac)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import network as net

ORDER = """An asterisk (*) denotes that a network service is disabled.
(1) Wi-Fi
(Hardware Port: Wi-Fi, Device: en0)

(2) USB 10/100/1000 LAN 2
(Hardware Port: USB 10/100/1000 LAN, Device: en6)

(*) ATEM Mini Pro
(Hardware Port: ATEM Mini Pro, Device: en7)

(3) USB 10/100/1000 LAN
(Hardware Port: USB 10/100/1000 LAN, Device: en6)
"""


class FakeMac(net.Mac):
    def __init__(self, outputs):
        super().__init__()
        self.outputs, self.calls = outputs, []

    def run(self, *cmd, sudo=False, check=True, timeout=60):
        self.calls.append((sudo,) + cmd)
        return self.outputs.get(cmd, "")


class NetworkTest(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(str(net.parse_range("192.168.0")), "192.168.0.0/24")
        self.assertEqual(str(net.parse_range("169.254.")), "169.254.0.0/16")
        self.assertEqual(str(net.parse_range("169.254").netmask), "255.255.0.0")
        self.assertEqual(str(net.parse_range("169.254.100")), "169.254.0.0/16")
        self.assertEqual(net.range_label(net.parse_range("169.254")), "169.254.x.x")
        self.assertEqual(net.check_mask("255.255.0.0"), "255.255.0.0")
        with self.assertRaises(net.NetError):
            net.check_mask("x")
        for bad in ("192", "192.168", "1.2", "192.168.0.1.2", "300.1.1", "abc"):
            with self.assertRaises(net.NetError):
                net.parse_range(bad)
        first = net.candidates(net.parse_range("192.168.100"))
        self.assertEqual((str(first[0]), str(first[-1]), len(first)), ("192.168.100.200", "192.168.100.99", 253))
        self.assertEqual(str(net.candidates(net.parse_range("169.254"))[0]), "169.254.100.200")

    def test_picks_live_wired_service_first_for_each_device(self):
        mac = FakeMac({("networksetup", "-listnetworkserviceorder"): ORDER,
                       ("ifconfig", "en6"): "status: active\n\tinet 10.0.0.237 netmask 0xffffff00 broadcast x",
                       ("ifconfig", "en7"): "status: active"})
        ports = net.wired_ports(mac)
        self.assertEqual([(p["name"], p["device"]) for p in ports], [("USB 10/100/1000 LAN 2", "en6")])
        self.assertEqual(ports[0]["ips"], [("10.0.0.237", "255.255.255.0")])

    def test_info(self):
        info = net.parse_info("Manual Configuration\nIP address: 192.168.0.10\nSubnet mask: 255.255.255.0\nRouter: (null)\n")
        self.assertEqual(info, {"method": "Manual", "ip": "192.168.0.10", "mask": "255.255.255.0", "router": ""})
        self.assertEqual(net.parse_info("DHCP Configuration\nRouter: 10.0.0.1")["method"], "DHCP")

    def test_find_free_skips_busy_and_own(self):
        port = {"device": "en6", "ips": [("192.168.0.200", "255.255.255.0")]}
        mac = FakeMac({})
        net.in_use = lambda m, d, ips: {"192.168.0.201", "192.168.0.202"}
        try:
            self.assertEqual(net.find_free(mac, port, net.parse_range("192.168.0")), "192.168.0.203")
        finally:
            del net.in_use
            import importlib; importlib.reload(net)

    def test_set_manual_command(self):
        mac = FakeMac({})
        net.set_manual(mac, {"name": "USB 10/100/1000 LAN 2"}, "192.168.0.200", "255.255.255.0")
        self.assertEqual(mac.calls, [(True, "networksetup", "-setmanual", "USB 10/100/1000 LAN 2",
                                      "192.168.0.200", "255.255.255.0", "")])

    def test_traffic_to_ranges(self):
        dump = """12:00:00.1 ARP, Request who-has 192.168.0.1 tell 192.168.0.20, length 46
12:00:00.2 IP 169.254.100.20.5353 > 224.0.0.251.5353: 0*- [0q] 2/0/0 (Cache flush) A 169.254.100.20 (120)
12:00:00.3 IP 192.168.0.21.9990 > 192.168.0.255.9990: UDP, length 20
12:00:00.4 ARP, Reply 192.168.0.22 is-at 00:0c:17:0c:90:fa, length 46
12:00:00.5 IP 10.0.0.237.50000 > 10.0.0.1.53: UDP
12:00:00.6 IP 0.0.0.0.68 > 255.255.255.255.67: BOOTP"""
        seen = net.parse_traffic(dump)
        self.assertEqual(net.group_ranges(seen, ["10.0.0.237"]), [("192.168.0", 3), ("169.254", 1)])


if __name__ == "__main__":
    unittest.main()
