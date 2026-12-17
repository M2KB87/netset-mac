"""Presets, saved to a temporary file (your real presets are not touched)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import network as net
import presets


class Presets(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)          # app folder with no .env: built-in defaults
        self.file = self.root / "sub" / "presets.json"

    def tearDown(self):
        self.dir.cleanup()

    def targets(self):
        return [p["target"] for p in presets.load(self.root, self.file)]

    def test_defaults_until_something_is_saved(self):
        self.assertEqual(self.targets(), ["192.168.0", "169.254", "192.168.100"])
        self.assertFalse(self.file.exists())

    def test_env_ranges_are_the_starting_list(self):
        (self.root / ".env").write_text("RANGES=10.0.5, 172.16.1\nFIRST_HOST=150\n")
        self.assertEqual(self.targets(), ["10.0.5", "172.16.1"])
        self.assertEqual(presets.first_host(self.root), 150)

    def test_add_keeps_defaults_and_tidies(self):
        presets.add(self.root, "10.0.5.", "", " Barco E2 ", self.file)
        presets.add(self.root, "169.254.3", "", "", self.file)          # already there as 169.254
        presets.add(self.root, "192.168.1.50", "16", "", self.file)
        saved = presets.load(self.root, self.file)
        self.assertEqual([p["target"] for p in saved],
                         ["192.168.0", "169.254", "192.168.100", "10.0.5", "192.168.1.50"])
        self.assertEqual(saved[3]["name"], "Barco E2")
        self.assertEqual(saved[4]["mask"], "255.255.0.0")
        self.assertEqual(json.loads(self.file.read_text())[3]["target"], "10.0.5")

    def test_saving_again_renames(self):
        presets.add(self.root, "10.0.5", "", "Old", self.file)
        presets.add(self.root, "10.0.5", "", "New", self.file)
        presets.add(self.root, "10.0.5", "", "", self.file)              # no name: keeps "New"
        self.assertEqual([p["name"] for p in presets.load(self.root, self.file)].count("New"), 1)
        self.assertEqual(self.targets().count("10.0.5"), 1)

    def test_bad_input_saves_nothing(self):
        for target, mask in (("10.0", ""), ("10.0.5.300", ""), ("hello", ""), ("10.0.5", "255.0.255.0")):
            with self.assertRaises(net.NetError):
                presets.add(self.root, target, mask, "", self.file)
        self.assertFalse(self.file.exists())

    def test_remove(self):
        presets.remove(self.root, 1, self.file)
        self.assertEqual(self.targets(), ["192.168.0", "192.168.100"])
        presets.remove(self.root, 0, self.file)
        presets.remove(self.root, 0, self.file)
        self.assertEqual(self.targets(), [])                           # empty stays empty
        with self.assertRaises(net.NetError):
            presets.remove(self.root, 0, self.file)

    def test_damaged_file(self):
        self.file.parent.mkdir(parents=True)
        self.file.write_text("{nope")
        with self.assertRaises(net.NetError):
            presets.load(self.root, self.file)

    def test_labels_and_current(self):
        r = {"target": "192.168.0", "mask": "", "name": ""}
        named = {"target": "10.0.5.20", "mask": "255.255.0.0", "name": "Switcher"}
        self.assertEqual(presets.label(r), "192.168.0.x")
        self.assertEqual(presets.label({"target": "169.254", "mask": "", "name": ""}), "169.254.x.x")
        self.assertEqual(presets.label(named), "Switcher  (10.0.5.20 / 255.255.0.0)")
        self.assertTrue(presets.is_current(r, "Manual", ["192.168.0.201"]))
        self.assertFalse(presets.is_current(r, "DHCP", ["192.168.0.201"]))
        self.assertTrue(presets.is_current(named, "Manual", ["10.0.5.20"]))
        self.assertFalse(presets.is_current(named, "Manual", ["10.0.5.21"]))


if __name__ == "__main__":
    unittest.main()
