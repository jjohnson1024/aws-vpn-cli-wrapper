"""Exercise zsh completion without invoking the VPN client."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("zsh"), "requires zsh")
class ZshCompletionTest(unittest.TestCase):
    def test_cached_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "aws-vpn-cli-wrapper" / "profiles.json"
            cache.parent.mkdir()
            cache.write_text(json.dumps({
                "office": {"name": "Office VPN", "region": "west"},
                "demo": {"name": "Demo"},
            }))
            result = subprocess.run(
                ["zsh", "-f", "-c", """
                    _describe() { print -l -- "${profiles[@]}" }
                    words=(vpn logs "")
                    CURRENT=3
                    source ./completions/_vpn
                """],
                cwd=Path(__file__).resolve().parents[1],
                env=dict(os.environ, XDG_CONFIG_HOME=tmp),
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(result.stdout.splitlines(), [
                "office:Office VPN (west)", "demo:Demo",
            ])
