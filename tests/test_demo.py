"""The demo must run on the real code and never touch the real database."""
import os
import subprocess
import sys
import unittest

from common import ROOT


class Demo(unittest.TestCase):
    def test_starts_without_the_real_database(self):
        real = ROOT / "server" / "data"
        before = real.exists()
        env = dict(os.environ, SKYNET_DEMO_PORT="0", SKYNET_DEMO_PACE="0")
        env.pop("SKYNET_DB", None)
        p = subprocess.Popen([sys.executable, str(ROOT / "server" / "demo.py")], env=env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertIn("invented data", p.stdout.readline())
        self.assertEqual(real.exists(), before)


if __name__ == "__main__":
    unittest.main()
