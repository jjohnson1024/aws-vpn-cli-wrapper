"""End-to-end tests for `vpn`, run against a fake aws-vpn-client.

    python3 -m unittest discover -s tests
"""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VPN = ROOT / "vpn"
FAKE = Path(__file__).resolve().parent / "fake_aws_vpn_client.py"

PROFILES = [
    {"name": "Prod VPN", "region": "us-east-1"},
    {"name": "Prod VPN - No DNS", "region": "us-east-1"},
    {"name": "Staging", "region": "us-west-2", "auth": "ma"},
]


class VpnTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.state_file = tmp / "state.json"
        self.state_file.write_text(json.dumps({"profiles": PROFILES, "saml_polls": 2}))
        shim = tmp / "aws-vpn-client"
        shim.write_text(f"#!/bin/sh\nexec {sys.executable} {FAKE} \"$@\"\n")
        shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
        self.env = {
            **os.environ,
            "AWS_VPN_CLIENT": str(shim),
            "FAKE_VPN_STATE": str(self.state_file),
            "XDG_CONFIG_HOME": str(tmp / "config"),
            "HOME": str(tmp / "home"),
            "NO_COLOR": "1",
            "VPN_CONNECT_TIMEOUT": "15",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def vpn(self, *args, stdin=""):
        return subprocess.run([sys.executable, str(VPN), *args], env=self.env, input=stdin,
                              capture_output=True, text=True, timeout=60)

    def state(self):
        return json.loads(self.state_file.read_text())

    # ------------------------------------------------------------------

    def test_list_shows_slugs_and_regions(self):
        r = self.vpn("list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("prod-vpn-no-dns", r.stdout)
        self.assertIn("Prod VPN - No DNS (us-east-1)", r.stdout)
        self.assertIn("Staging (us-west-2)", r.stdout)

    def test_list_names_and_cache_for_completion(self):
        r = self.vpn("ls", "--names")
        self.assertEqual(r.stdout.split(), ["prod-vpn", "prod-vpn-no-dns", "staging"])
        cache = json.loads((Path(self.env["XDG_CONFIG_HOME"]) / "aws-vpn-cli-wrapper/profiles.json").read_text())
        self.assertEqual(cache["staging"]["region"], "us-west-2")

    def test_region_lookup_is_cached(self):
        self.vpn("list")
        self.vpn("list")
        calls = [c[0] for c in self.state()["calls"]]
        self.assertEqual(calls.count("get-config"), len(PROFILES))

    def test_saml_connect_polls_until_connected(self):
        r = self.vpn("connect", "prod-vpn")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("browser", r.stdout)
        self.assertIn("Connected to Prod VPN", r.stdout)
        self.assertEqual(self.state()["connections"]["Prod VPN"]["status"], "Connected")

    def test_non_saml_connect_returns_immediately(self):
        r = self.vpn("staging")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("browser", r.stdout)
        self.assertIn("Connected to Staging", r.stdout)

    def test_profile_by_exact_name(self):
        r = self.vpn("connect", "Prod VPN - No DNS")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Prod VPN - No DNS", self.state()["connections"])

    def test_bare_profile_toggles(self):
        self.vpn("staging")
        r = self.vpn("staging")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Disconnected from Staging", r.stdout)
        self.assertEqual(self.state()["connections"], {})

    def test_connect_when_already_connected(self):
        self.vpn("staging")
        r = self.vpn("connect", "staging")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Already connected", r.stdout)

    def test_status(self):
        self.assertIn("Not connected", self.vpn("status").stdout)
        self.vpn("staging")
        r = self.vpn("status", "--details")
        self.assertIn("Connected to Staging (us-west-2)", r.stdout)
        self.assertIn("2.0 KB", r.stdout)

    def test_disconnect_single_without_arg(self):
        self.vpn("staging")
        r = self.vpn("disconnect")
        self.assertIn("Disconnected from Staging", r.stdout)

    def test_disconnect_all(self):
        self.vpn("staging")
        self.vpn("prod-vpn")
        r = self.vpn("down", "all")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["connections"], {})

    def test_disconnect_not_connected(self):
        self.vpn("staging")
        r = self.vpn("disconnect", "prod-vpn")
        self.assertEqual(r.returncode, 0)
        self.assertIn("is not connected", r.stdout)

    def test_disconnect_picker_fallback(self):
        self.vpn("staging")
        self.vpn("prod-vpn")
        r = self.vpn("disconnect", stdin="1\n")  # no tty -> numbered menu
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.state()["connections"]), 1)

    def test_select_picker_connects(self):
        r = self.vpn(stdin="3\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Staging", self.state()["connections"])

    def test_select_cancel(self):
        r = self.vpn(stdin="\n")
        self.assertIn("Cancelled", r.stdout)

    def test_all_respects_max_connections(self):
        self.vpn("prefs", "max-connections", "2")
        r = self.vpn("all")
        self.assertEqual(len(self.state()["connections"]), 2)
        self.assertIn("max-connections (2)", r.stdout)

    def test_connect_error_surfaces_client_message(self):
        self.vpn("prefs", "max-connections", "1")
        self.vpn("staging")
        r = self.vpn("connect", "prod-vpn")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Maximum number of connections reached", r.stderr)
        self.assertIn("max-connections", r.stdout)  # hint

    def test_unknown_profile(self):
        r = self.vpn("nope")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Unknown profile", r.stderr)
        self.assertIn("prod-vpn", r.stdout)

    def test_import_file_and_delete(self):
        ovpn = Path(self.tmp.name) / "new-endpoint.ovpn"
        ovpn.write_text("client\n")
        r = self.vpn("import", str(ovpn))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("new-endpoint", self.vpn("ls", "--names").stdout)
        r = self.vpn("delete", "new-endpoint", "-y")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("new-endpoint", self.vpn("ls", "--names").stdout)

    def test_import_missing_file(self):
        r = self.vpn("import", "/does/not/exist.ovpn")
        self.assertEqual(r.returncode, 1)
        self.assertIn("No such file", r.stderr)

    def test_import_requires_file(self):
        r = self.vpn("import")
        self.assertEqual(r.returncode, 2)
        self.assertEqual([c[0] for c in self.state().get("calls", [])], [])

    def test_select_with_no_profiles_points_to_import(self):
        st = self.state(); st["profiles"] = []; self.state_file.write_text(json.dumps(st))
        r = self.vpn()
        self.assertEqual(r.returncode, 0)
        self.assertIn("vpn import <file.ovpn>", r.stdout)

    def test_version_and_help(self):
        self.assertIn("aws-vpn-client 6.2.1", self.vpn("--version").stdout)
        self.assertIn("Commands:", self.vpn("--help").stdout)

    def test_missing_client(self):
        self.env["AWS_VPN_CLIENT"] = "/nonexistent/aws-vpn-client"
        r = self.vpn("list")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Could not run aws-vpn-client", r.stderr)


if __name__ == "__main__":
    unittest.main()
