"""The free measure of a repository, and the free checks of its optimization."""
import tempfile
import unittest
from pathlib import Path

import common  # noqa: F401
import readiness
import rules

GOOD = "# Shop\nSells coffee. Test: python -m unittest.\n" + "- `cart.py`: the cart, its items and totals\n- src/: every page of the shop, one file for each\n" * 3


def tangled(name, decisions):
    return f"def {name}(x):\n" + "    if x:\n        x += 1\n" * decisions + "    return x\n"


class Readiness(unittest.TestCase):
    def problems(self, **files):
        return readiness.measure((n.replace("__", "/").replace("_dot_", "."), t) for n, t in files.items())

    def test_ready_and_not(self):
        code = "def a(): pass\n" * 1000
        self.assertEqual(self.problems(cart_dot_py="x = 1\n")["small"], True)  # nothing to gain
        self.assertEqual(self.problems(cart_dot_py=code)["problems"], ["guide"])
        r = self.problems(AGENTS_dot_md=GOOD, cart_dot_py=code, src__a_dot_js="let a;\n")
        self.assertEqual((r["ready"], r["covers"], r["guide"]), (True, 100, "AGENTS.md"))
        self.assertEqual(self.problems(AGENTS_dot_md=GOOD, other_dot_py=code)["problems"], ["index"])
        self.assertEqual(self.problems(AGENTS_dot_md=GOOD * 40, cart_dot_py=code)["problems"], ["guide_long"])
        r = self.problems(AGENTS_dot_md=GOOD, cart_dot_py=code * 3)
        self.assertEqual((r["problems"], r["big"]), (["big"], [("cart.py", 10500)]))
        r = self.problems(AGENTS_dot_md=GOOD, cart_dot_py="def b(): pass\n" + tangled("total", 700))
        self.assertEqual((r["problems"], r["complex"]), (["complex"], [("cart.py", "total", 700)]))
        self.assertTrue(self.problems(AGENTS_dot_md=GOOD, cart_dot_py=code, tests__test_x_dot_py=tangled("t", 900) * 2)["ready"])  # tests stay as they are

    def test_functions_in_several_languages(self):
        for text, expected in (
                ("def a(x):\n    '''if if if'''\n    if x and x: # if\n        return 'if'\n\nif x: pass\n", [("a", 2)]),
                ("export async function a(x) {\n  if (x || x) {\n  }\n}\nfor (;;) {}\n", [("a", 2)]),
                ("const a = (x) => {\n  return x ?? 1;\n};\n", [("a", 1)]),
                ("res.send = function send(body) {\n  if (body) {}\n};\n", [("send", 1)]),
                ("func (n *node) a(p string) int {\nwalk:\n\tfor {\n\t\tif p == \"\" {}\n\t}\n}\n", [("a", 2)]),
                ("class C {\n  public int a(int x) {\n    if (x > 1) { return 1; }\n    return 0;\n  }\n\n  void b() {\n  }\n}\n", [("a", 1), ("b", 0)])):
            self.assertEqual([(n, d) for n, _, d in readiness.functions(text)], expected, text)

    def test_rules(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "cart.py").write_text("def total(): pass\n")
            (d / "pay.py").write_text("def charge(): pass\n")
            (d / "AGENTS.md").write_text(GOOD)
            index = {"index": "AGENTS.md"}
            self.assertIn("pay.py", rules.broken_rules(index, ["AGENTS.md"], None, d))
            self.assertIn("Change only", rules.broken_rules(index, ["AGENTS.md", "cart.py"], None, d))
            (d / "AGENTS.md").write_text(GOOD + "- `pay.py`: charges\n")
            self.assertEqual(rules.broken_rules(index, ["AGENTS.md"], None, d), "")
            old = {"cart.py": "def total(): pass\ndef charge(): pass\n"}.get
            self.assertIn("charge", rules.broken_rules({"move": True}, ["cart.py"], old, d))
            self.assertEqual(rules.broken_rules({"move": True}, ["cart.py", "pay.py"], old, d), "")


if __name__ == "__main__":
    unittest.main()
